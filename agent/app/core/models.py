from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import time
from dataclasses import dataclass
from typing import Any, Sequence

import httpx
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.core.config import AgentSettings, get_settings
from app.core.model_catalog import CatalogEntry, aclose_catalog_client
from whitz_rag.embeddings import (
    EmbeddingClient as _SharedEmbeddingClient,
    RerankClient as _SharedRerankClient,
    aclose_shared_rag_clients,
    fit_embedding,
)

logger = logging.getLogger("whitz.agent.models")


class WhitzChatOpenAI(ChatOpenAI):
    """ChatOpenAI subclass preserving vendor reasoning_content / reasoning across stream, invoke, and tool loops."""

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class: type,
        base_generation_info: dict | None,
    ):
        gen_chunk = super()._convert_chunk_to_generation_chunk(chunk, default_chunk_class, base_generation_info)
        if gen_chunk is not None:
            choices = chunk.get("choices") or chunk.get("chunk", {}).get("choices") or []
            if choices and isinstance(choices[0], dict):
                delta = choices[0].get("delta") or {}
                if isinstance(delta, dict):
                    rc = delta.get("reasoning_content") or delta.get("reasoning")
                    if isinstance(rc, str) and rc:
                        gen_chunk.message.additional_kwargs["reasoning_content"] = rc
        return gen_chunk

    def _create_chat_result(self, response: Any, generation_info: dict | None = None):
        result = super()._create_chat_result(response, generation_info)
        try:
            response_dict = (
                response
                if isinstance(response, dict)
                else response.model_dump(
                    exclude={"choices": {"__all__": {"message": {"parsed"}}}},
                    warnings=False,
                )
            )
            choices = response_dict.get("choices") or []
            for gen, choice in zip(result.generations, choices):
                if not isinstance(choice, dict):
                    continue
                msg_dict = choice.get("message") or {}
                if isinstance(msg_dict, dict):
                    rc = msg_dict.get("reasoning_content") or msg_dict.get("reasoning")
                    if isinstance(rc, str) and rc:
                        gen.message.additional_kwargs["reasoning_content"] = rc
        except Exception:
            pass
        return result

    def _get_request_payload(
        self,
        input_: Any,
        *,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> dict:
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        payload_msgs = payload.get("messages")
        if not isinstance(payload_msgs, list) or not payload_msgs:
            return payload

        try:
            messages = self._convert_input(input_).to_messages()
        except Exception:
            return payload
        if len(messages) != len(payload_msgs):
            return payload

        extra = payload.get("extra_body") if isinstance(payload.get("extra_body"), dict) else {}
        if not extra and isinstance(self.extra_body, dict):
            extra = self.extra_body
        thinking_cfg = payload.get("thinking") or extra.get("thinking")
        enable_thinking_cfg = (
            payload.get("enable_thinking") if "enable_thinking" in payload else extra.get("enable_thinking")
        )
        reasoning_cfg = payload.get("reasoning") or extra.get("reasoning")
        google_thinking_cfg = (extra.get("google") or {}).get("thinking_config") if isinstance(extra.get("google"), dict) else None
        thinking_active = (
            (isinstance(thinking_cfg, dict) and str(thinking_cfg.get("type") or "").lower() == "enabled")
            or (enable_thinking_cfg is True)
            or (isinstance(reasoning_cfg, dict) and reasoning_cfg.get("enabled") is True)
            or (isinstance(google_thinking_cfg, dict) and int(google_thinking_cfg.get("thinking_budget") or 0) > 0)
        )

        # Find the last genuine user turn (ignoring ephemeral multimodal tool observations).
        # DeepSeek / OpenAI-compatible thinking models require `reasoning_content` on assistant
        # messages within the active turn's tool-call loop, while historical turns should omit it.
        last_user_idx = -1
        for idx in range(len(messages) - 1, -1, -1):
            m = messages[idx]
            if isinstance(m, HumanMessage) and not (getattr(m, "additional_kwargs", None) or {}).get(
                "whitz_ephemeral_media"
            ):
                last_user_idx = idx
                break

        for idx in range(last_user_idx + 1, len(messages)):
            m = messages[idx]
            p_msg = payload_msgs[idx]
            if not isinstance(m, AIMessage) or not isinstance(p_msg, dict) or p_msg.get("role") != "assistant":
                continue
            add_kw = getattr(m, "additional_kwargs", None) or {}
            rc = add_kw.get("reasoning_content") or add_kw.get("reasoning")
            if isinstance(rc, str) and rc:
                p_msg["reasoning_content"] = rc
            elif thinking_active:
                # Required by DeepSeek thinking mode even when escalated mid-turn via request_deep_thinking
                p_msg.setdefault("reasoning_content", "")

        return payload


VALID_ROUTES = ("auto", "default", "fast", "reasoning", "vision")
_TRIVIAL_GREETINGS = frozenset(
    {"hi", "hello", "hey", "你好", "您好", "在吗", "谢谢", "感谢", "ok", "好的", "嗯", "早", "早安", "晚安", "拜拜", "再见", "收到", "明白"}
)
_CAPABILITY_CACHE_TTL_SECONDS = 1200.0
# Process-local TTL caches: (base_url, model) -> expires_monotonic
_UNSUPPORTED_THINKING_MODELS: dict[tuple[str, str], float] = {}
_URL_UNSUPPORTED_VISION_MODELS: dict[tuple[str, str], float] = {}
_UNSUPPORTED_NATIVE_PDF_MODELS: dict[tuple[str, str], float] = {}


def _cap_cache_has(cache: dict[tuple[str, str], float], key: tuple[str, str]) -> bool:
    exp = cache.get(key)
    if exp is None:
        return False
    if time.monotonic() >= exp:
        cache.pop(key, None)
        return False
    return True


def _cap_cache_mark(cache: dict[tuple[str, str], float], key: tuple[str, str], ttl: float = _CAPABILITY_CACHE_TTL_SECONDS) -> None:
    if key[0] or key[1]:
        cache[key] = time.monotonic() + max(30.0, ttl)


_COMPLEX_REASONING_RE = re.compile(
    r"(架构|设计方案|深入分析|对比分析|对比|分析|源码|排障|排查|调试|为什么|推导|证明|算法|复杂度|"
    r"重构|性能优化|优化|数据库设计|sql|系统设计|权衡|方案|规划|计划|总结|调研|研究|评估|代码|脚本|函数|实现|修复|"
    r"trade[- ]?off|benchmark|debug|refactor|architecture|step[- ]by[- ]step|数学|方程|微积分|概率)",
    re.IGNORECASE,
)
_SIMPLE_FACTUAL_RE = re.compile(
    r"(哪天发布|什么时候发布|发布日期|首都是哪|面积是多少|人口是多少|星期几|礼拜几|现在几点|几号|是谁|英文怎么说|怎么拼|"
    r"\b(?:when was .* released|capital of|what day is|what time is)\b)",
    re.IGNORECASE,
)

# Shared process-level async HTTP clients (reused across LLM / Embedding / Rerank calls)
_SHARED_API_CLIENT: httpx.AsyncClient | None = None
_SHARED_LLM_CLIENT: httpx.AsyncClient | None = None


def _get_shared_api_client() -> httpx.AsyncClient:
    global _SHARED_API_CLIENT
    if _SHARED_API_CLIENT is None or _SHARED_API_CLIENT.is_closed:
        _SHARED_API_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=20, keepalive_expiry=30.0),
            trust_env=False,
        )
    return _SHARED_API_CLIENT


def _get_shared_llm_client(timeout_seconds: float = 120.0) -> httpx.AsyncClient:
    global _SHARED_LLM_CLIENT
    if _SHARED_LLM_CLIENT is None or _SHARED_LLM_CLIENT.is_closed:
        _SHARED_LLM_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=15.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=24, keepalive_expiry=45.0),
            trust_env=False,
        )
    return _SHARED_LLM_CLIENT


async def aclose_shared_http_clients() -> None:
    global _SHARED_API_CLIENT, _SHARED_LLM_CLIENT
    for client in (_SHARED_API_CLIENT, _SHARED_LLM_CLIENT):
        if client is not None and not client.is_closed:
            try:
                await client.aclose()
            except Exception:
                pass
    _SHARED_API_CLIENT = None
    _SHARED_LLM_CLIENT = None
    await aclose_catalog_client()
    await aclose_shared_rag_clients()


TIER_ORDER: dict[str, int] = {"free": 0, "plus": 1, "pro": 2}


@dataclass(frozen=True)
class ModelEndpoint:
    route: str
    base_url: str
    api_key: str
    model: str
    supports_vision: bool = False
    model_id: str | None = None
    slug: str = ""
    min_tier: str = "free"
    credit_multiplier: float = 1.0
    supports_thinking: bool = True
    thinking_param_style: str = "auto"
    supports_native_pdf: bool = False


def deterministic_embedding(text: str, dim: int = 1536) -> list[float]:
    """Produce a deterministic L2-normalized embedding when no remote embedding API is configured."""
    vec = [0.0] * dim
    cleaned = (text or "").strip().lower()
    if not cleaned:
        vec[0] = 1.0
        return vec
    tokens = re.findall(r"[\w\u4e00-\u9fff]+", cleaned)
    features: list[str] = list(tokens)
    for tok in tokens:
        if len(tok) >= 3:
            for i in range(len(tok) - 2):
                features.append(tok[i : i + 3])
    if not features:
        features = [cleaned]
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=16).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.0 + (digest[5] / 255.0) * 0.5
        vec[idx] += sign * weight
    return fit_embedding(vec, dim=dim)


class EmbeddingClient(_SharedEmbeddingClient):
    """Agent settings adapter around the shared ``whitz_rag.EmbeddingClient``."""

    def __init__(self, settings: AgentSettings | None = None, redis_client: Any = None) -> None:
        self.settings = settings or get_settings()
        super().__init__(
            base_url=self.settings.embedding_base_url,
            api_key=self.settings.embedding_api_key,
            model=self.settings.embedding_model,
            dimensions=self.settings.embedding_dimensions,
            batch_size=self.settings.embedding_batch_size,
            cache_ttl_seconds=self.settings.embedding_cache_ttl_seconds,
            timeout_seconds=self.settings.embedding_timeout_seconds,
            redis_client=redis_client,
        )

    def _get_http_client(self) -> httpx.AsyncClient:
        return _get_shared_api_client()


class RerankClient(_SharedRerankClient):
    """Agent settings adapter around the shared ``whitz_rag.RerankClient``."""

    def __init__(self, settings: AgentSettings | None = None, redis_client: Any = None) -> None:
        self.settings = settings or get_settings()
        super().__init__(
            base_url=self.settings.rerank_base_url,
            api_key=self.settings.rerank_api_key,
            model=self.settings.rerank_model,
            top_n=self.settings.rerank_top_n,
            timeout_seconds=self.settings.rerank_timeout_seconds,
            redis_client=redis_client,
        )

    def _get_http_client(self) -> httpx.AsyncClient:
        return _get_shared_api_client()


class ModelRouter:
    """Task-aware OpenAI-compatible model router with tier filtering, Redis circuit-breaker, and fallback chain."""

    def __init__(
        self,
        settings: AgentSettings | None = None,
        redis_client: Any = None,
        *,
        catalog: list[CatalogEntry] | None = None,
        user_tier: str = "free",
        requested_model_id: str | None = None,
        allowed_model_ids: set[str] | list[str] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.redis = redis_client
        self.user_tier = (user_tier or "free").strip().lower()
        self.requested_model_id = (requested_model_id or "").strip() or None
        self.allowed_model_ids: set[str] | None = (
            {str(x).strip() for x in allowed_model_ids if str(x).strip()}
            if allowed_model_ids is not None
            else None
        )
        self._catalog: list[CatalogEntry] | None = list(catalog) if catalog is not None else None

    def _effective_catalog(self) -> list[CatalogEntry]:
        if self._catalog is None:
            return []
        u_rank = TIER_ORDER.get(self.user_tier, 0)
        out: list[CatalogEntry] = []
        for entry in self._catalog:
            if not entry.is_enabled:
                continue
            m_rank = TIER_ORDER.get((entry.min_tier or "free").lower(), 0)
            if u_rank < m_rank:
                continue
            if self.allowed_model_ids is not None and entry.id not in self.allowed_model_ids:
                continue
            out.append(entry)
        return out

    def has_configured_model(self) -> bool:
        if self._catalog is not None:
            return len(self._effective_catalog()) > 0
        return bool((self.settings.llm_model or "").strip() and (self.settings.llm_base_url or "").strip())

    def _entry_to_endpoint(self, entry: CatalogEntry, route: str) -> ModelEndpoint:
        return ModelEndpoint(
            route=route,
            base_url=entry.base_url,
            api_key=entry.api_key,
            model=entry.upstream_model,
            supports_vision=entry.supports_vision,
            model_id=entry.id,
            slug=entry.slug,
            min_tier=entry.min_tier,
            credit_multiplier=entry.credit_multiplier,
            supports_thinking=entry.supports_thinking,
            thinking_param_style=entry.thinking_param_style,
            supports_native_pdf=entry.supports_native_pdf,
        )

    def _selected_entry(self) -> CatalogEntry | None:
        if not self.requested_model_id:
            return None
        for entry in self._effective_catalog():
            if entry.id == self.requested_model_id or entry.slug.lower() == self.requested_model_id.lower():
                return entry
        return None

    def endpoint_for(self, route: str) -> ModelEndpoint:
        if self._catalog is not None:
            pool = self._effective_catalog()
            if not pool:
                return ModelEndpoint(route=route or "default", base_url="", api_key="", model="", supports_vision=False)
            selected = self._selected_entry()
            if selected is not None and route in ("default", "auto", ""):
                return self._entry_to_endpoint(selected, "default")
            target_role = (route or "default").strip().lower()
            for entry in pool:
                if target_role in entry.system_roles:
                    if target_role == "vision" and not entry.supports_vision:
                        continue
                    return self._entry_to_endpoint(entry, target_role)
            if selected is not None:
                return self._entry_to_endpoint(selected, "default")
            if target_role != "default":
                for entry in pool:
                    if "default" in entry.system_roles:
                        if target_role == "vision" and not entry.supports_vision:
                            continue
                        return self._entry_to_endpoint(entry, target_role)
            if target_role == "vision":
                for entry in pool:
                    if entry.supports_vision:
                        return self._entry_to_endpoint(entry, "vision")
                return ModelEndpoint(route="vision", base_url="", api_key="", model="", supports_vision=False)
            return self._entry_to_endpoint(pool[0], target_role or "default")

        s = self.settings
        primary_base = (s.llm_base_url or "").strip()
        primary_key = (s.llm_api_key or "").strip()
        primary_model = (s.llm_model or "").strip()
        primary_vision = bool(s.llm_supports_vision)

        if route == "fast":
            return ModelEndpoint(
                route="fast",
                base_url=(s.llm_fast_base_url or primary_base).strip(),
                api_key=(s.llm_fast_api_key or primary_key).strip(),
                model=(s.llm_fast_model or primary_model).strip(),
                supports_vision=False,
            )
        if route == "reasoning":
            return ModelEndpoint(
                route="reasoning",
                base_url=(s.llm_reasoning_base_url or primary_base).strip(),
                api_key=(s.llm_reasoning_api_key or primary_key).strip(),
                model=(s.llm_reasoning_model or primary_model).strip(),
                supports_vision=False,
            )
        if route == "vision":
            return ModelEndpoint(
                route="vision",
                base_url=(s.llm_vision_base_url or primary_base).strip(),
                api_key=(s.llm_vision_api_key or primary_key).strip(),
                model=(s.llm_vision_model or primary_model).strip(),
                supports_vision=True if s.llm_vision_model.strip() else primary_vision,
            )
        return ModelEndpoint(
            route="default",
            base_url=primary_base,
            api_key=primary_key,
            model=primary_model,
            supports_vision=primary_vision,
        )

    @staticmethod
    def _has_image_content(messages: Sequence[BaseMessage | dict[str, Any]]) -> bool:
        for msg in messages:
            content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") in ("image", "image_url"):
                        return True
        return False

    @staticmethod
    def _has_native_file_content(messages: Sequence[BaseMessage | dict[str, Any]]) -> bool:
        for msg in messages:
            content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "file":
                        return True
        return False

    def _has_fast_endpoint(self) -> bool:
        if self._catalog is not None:
            return any("fast" in e.system_roles for e in self._effective_catalog())
        return bool(self.settings.llm_fast_model.strip())

    def _has_reasoning_endpoint(self) -> bool:
        if self._catalog is not None:
            return any("reasoning" in e.system_roles for e in self._effective_catalog())
        return bool(self.settings.llm_reasoning_model.strip())

    def _has_vision_endpoint(self) -> bool:
        if self._catalog is not None:
            return any("vision" in e.system_roles and e.supports_vision for e in self._effective_catalog())
        return bool(self.settings.llm_vision_model.strip())

    def infer_route(
        self,
        requested_route: str | None = "auto",
        messages: Sequence[BaseMessage | dict[str, Any]] | None = None,
        *,
        has_images: bool = False,
        task_hint: str | None = None,
    ) -> str:
        req = (requested_route or "auto").strip().lower()
        msgs = messages or []
        needs_vision = bool(has_images or self._has_image_content(msgs))
        has_native_files = self._has_native_file_content(msgs)

        # When the user explicitly chose a concrete model, honor it instead of auto-downgrading.
        if self.requested_model_id and self._selected_entry() is not None and not task_hint:
            sel_ep = self.endpoint_for("default")
            if needs_vision and not sel_ep.supports_vision:
                ep_vis = self.endpoint_for("vision")
                if ep_vis.model and ep_vis.supports_vision:
                    return "vision"
            return "default"

        if req in ("default", "fast", "reasoning", "vision"):
            if needs_vision:
                ep_req = self.endpoint_for(req)
                if not ep_req.supports_vision:
                    ep_vis = self.endpoint_for("vision")
                    if ep_vis.model and ep_vis.supports_vision:
                        return "vision"
                    if self.endpoint_for("default").supports_vision:
                        return "default"
            return req

        if needs_vision:
            ep = self.endpoint_for("vision")
            if ep.model and ep.supports_vision:
                return "vision"
            return "default"

        if has_native_files:
            return "default"

        hint = (task_hint or "").strip().lower()
        if hint in ("fast", "memory_extract", "summarize", "title", "classify"):
            return "fast"
        if hint in ("reasoning", "plan", "research", "code", "subagent_research", "subagent_code"):
            return "reasoning"

        last_text = ""
        for msg in reversed(msgs):
            content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
            if isinstance(content, str) and content.strip():
                last_text = content.strip()
                break

        low = last_text.lower().strip("!！。.~～ ")
        if low and self._has_fast_endpoint() and (low in _TRIVIAL_GREETINGS or (len(low) <= 6 and "?" not in low and "？" not in low)):
            return "fast"
        return "default"

    @staticmethod
    def _resolve_thinking_style(model_name: str, style: str) -> str:
        s = (style or "auto").strip().lower()
        if s in (
            "deepseek",
            "qwen",
            "openai",
            "anthropic",
            "gemini",
            "gemini_config",
            "openrouter",
            "doubao",
            "glm",
            "kimi",
            "minimax",
            "none",
        ):
            return s
        low = (model_name or "").strip().lower()
        if not low:
            return "none"
        if any(k in low for k in ("o1", "o3", "o4", "gpt-5", "grok")):
            return "openai"
        if "gemini" in low:
            return "gemini"
        if "claude" in low:
            return "anthropic"
        if "qwen" in low or "qwq" in low:
            return "qwen"
        if "doubao" in low or "seed-" in low:
            return "doubao"
        if "kimi" in low or "moonshot" in low:
            return "kimi"
        if "minimax" in low:
            return "minimax"
        if "deepseek" in low or "glm" in low:
            # Always-on reasoners like deepseek-r1 / deepseek-reasoner don't take toggle flags
            if "reasoner" in low or "-r1" in low or low.endswith("r1"):
                return "none"
            return "deepseek"
        return "none"

    @staticmethod
    def is_thinking_param_unsupported(ep: ModelEndpoint) -> bool:
        return _cap_cache_has(_UNSUPPORTED_THINKING_MODELS, (ep.base_url, ep.model))

    @staticmethod
    def mark_thinking_param_unsupported(ep: ModelEndpoint, *, ttl: float = _CAPABILITY_CACHE_TTL_SECONDS) -> None:
        _cap_cache_mark(_UNSUPPORTED_THINKING_MODELS, (ep.base_url, ep.model), ttl=ttl)

    @staticmethod
    def is_unsupported_thinking_param_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        # DeepSeek / OpenAI-compatible 400 about missing `reasoning_content` in assistant tool-call
        # messages is a message-format issue, NOT an unsupported thinking parameter — never blacklist!
        if "reasoning_content" in msg and "missing" in msg:
            return False
        param_hit = any(
            k in msg
            for k in (
                "thinking",
                "enable_thinking",
                "reasoning_effort",
                "extra_body",
                "reasoning",
                "thinking_config",
                "budget_tokens",
                "reasoning_split",
            )
        )
        reject_hit = any(k in msg for k in ("unknown", "unsupported", "invalid", "unrecognized", "extra_forbidden", "400", "422"))
        return param_hit and reject_hit

    @staticmethod
    def is_image_url_unsupported(ep: ModelEndpoint) -> bool:
        return _cap_cache_has(_URL_UNSUPPORTED_VISION_MODELS, (ep.base_url, ep.model))

    @staticmethod
    def mark_image_url_unsupported(ep: ModelEndpoint, *, ttl: float = _CAPABILITY_CACHE_TTL_SECONDS) -> None:
        _cap_cache_mark(_URL_UNSUPPORTED_VISION_MODELS, (ep.base_url, ep.model), ttl=ttl)

    @staticmethod
    def is_transient_url_expiry_error(exc: Exception) -> bool:
        """Detect signed-URL 403/404/expired errors that should trigger URL refresh, NOT endpoint blacklisting."""
        msg = str(exc).lower()
        return any(k in msg for k in ("403", "forbidden", "expired", "signature", "accessdenied", "access denied"))

    @staticmethod
    def is_image_url_fetch_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        url_hit = any(
            k in msg
            for k in (
                "invalid_image_url",
                "downloading",
                "failed to download",
                "could not fetch",
                "image_url",
                "fetch image",
                "unable to access",
                "timeout while downloading",
                "error while downloading",
            )
        )
        status_hit = any(k in msg for k in ("400", "403", "422", "timeout", "download", "fetch", "invalid", "failed"))
        return url_hit and status_hit

    @staticmethod
    def is_native_pdf_unsupported(ep: ModelEndpoint) -> bool:
        return _cap_cache_has(_UNSUPPORTED_NATIVE_PDF_MODELS, (ep.base_url, ep.model))

    @staticmethod
    def mark_native_pdf_unsupported(ep: ModelEndpoint, *, ttl: float = _CAPABILITY_CACHE_TTL_SECONDS) -> None:
        _cap_cache_mark(_UNSUPPORTED_NATIVE_PDF_MODELS, (ep.base_url, ep.model), ttl=ttl)

    @staticmethod
    def _cap_redis_key(kind: str, ep: ModelEndpoint) -> str:
        digest = hashlib.sha256(f"{ep.base_url}|{ep.model}".encode("utf-8")).hexdigest()[:24]
        return f"agent:cap:{kind}:{digest}"

    async def is_capability_unsupported(self, kind: str, ep: ModelEndpoint) -> bool:
        cache_map = {
            "thinking": _UNSUPPORTED_THINKING_MODELS,
            "image_url": _URL_UNSUPPORTED_VISION_MODELS,
            "native_pdf": _UNSUPPORTED_NATIVE_PDF_MODELS,
        }
        cache = cache_map.get(kind)
        if cache is not None and _cap_cache_has(cache, (ep.base_url, ep.model)):
            return True
        if self.redis is not None and (ep.base_url or ep.model):
            try:
                if await self.redis.exists(self._cap_redis_key(kind, ep)):
                    if cache is not None:
                        _cap_cache_mark(cache, (ep.base_url, ep.model), ttl=300.0)
                    return True
            except Exception:
                pass
        return False

    async def mark_capability_unsupported(
        self, kind: str, ep: ModelEndpoint, *, ttl: float = _CAPABILITY_CACHE_TTL_SECONDS
    ) -> None:
        cache_map = {
            "thinking": _UNSUPPORTED_THINKING_MODELS,
            "image_url": _URL_UNSUPPORTED_VISION_MODELS,
            "native_pdf": _UNSUPPORTED_NATIVE_PDF_MODELS,
        }
        cache = cache_map.get(kind)
        if cache is not None:
            _cap_cache_mark(cache, (ep.base_url, ep.model), ttl=ttl)
        if self.redis is not None and (ep.base_url or ep.model):
            try:
                await self.redis.set(self._cap_redis_key(kind, ep), "1", ex=max(60, int(ttl)))
            except Exception:
                pass

    @staticmethod
    def is_transient_provider_error(exc: Exception) -> bool:
        """Only 5xx / timeout / connection / rate-limit errors should trip the global circuit breaker."""
        status_code = getattr(exc, "status_code", None)
        if isinstance(status_code, int):
            return status_code >= 500 or status_code == 429
        msg = str(exc).lower()
        if any(code in msg for code in ("error code: 400", "status 400", "400 bad request", "422 ", "invalid_request_error", "context_length_exceeded")):
            return False
        return True

    @staticmethod
    def is_unsupported_native_pdf_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        file_hit = any(
            k in msg
            for k in (
                "file_data",
                "'file'",
                '"file"',
                "type: file",
                "content type",
                "unknown variant",
                "application/pdf",
                "input_file",
            )
        )
        reject_hit = any(k in msg for k in ("400", "422", "unsupported", "invalid", "unknown", "unrecognized", "not supported"))
        return file_hit and reject_hit

    @staticmethod
    def _last_user_text(messages: Sequence[BaseMessage | dict[str, Any]] | None) -> str:
        for msg in reversed(messages or ()):
            role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "type", "")
            if role in ("user", "human"):
                content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
                if isinstance(content, str):
                    return content.strip()
                if isinstance(content, list):
                    parts = [
                        str(b.get("text") or "")
                        for b in content
                        if isinstance(b, dict) and b.get("type") in ("text", None) and not str(b.get("text") or "").startswith("<attached_file ")
                    ]
                    joined = " ".join(p.strip() for p in parts if p.strip()).strip()
                    if joined:
                        return joined
        return ""

    async def resolve_thinking_decision(
        self,
        requested_route: str | None = "auto",
        messages: Sequence[BaseMessage | dict[str, Any]] | None = None,
        *,
        has_images: bool = False,
        locked_thinking: bool | None = None,
        locked_route: str | None = None,
    ) -> tuple[bool, str, str]:
        """Autonomously decide whether to enable thinking mode and which route to use.

        When ``locked_thinking`` is provided by the KV session state, it is preserved
        strictly across turns so the prompt prefix + thinking switch never flip mid-session.
        Returns ``(thinking_enabled, route, reason)``.
        """
        req = (requested_route or "auto").strip().lower()
        mode_cfg = (self.settings.llm_thinking_mode or "auto").strip().lower()

        if locked_thinking is not None and self.settings.kv_lock_thinking_per_session and req == "auto":
            msgs = messages or []
            if (has_images or self._has_image_content(msgs)) and self._has_vision_endpoint():
                return locked_thinking, "vision", "kv_session_locked_vision"
            resolved_r = locked_route or (
                ("reasoning" if self._has_reasoning_endpoint() else "default")
                if locked_thinking
                else ("fast" if self._has_fast_endpoint() else "default")
            )
            return locked_thinking, resolved_r, "kv_session_locked"

        if self.requested_model_id and self._selected_entry() is not None:
            ep = self.endpoint_for("default")
            if needs_vision := (has_images or self._has_image_content(messages or [])):
                if not ep.supports_vision and self._has_vision_endpoint():
                    return False, "vision", "explicit_model_vision_fallback"
            if not ep.supports_thinking or mode_cfg == "disabled":
                return False, "default", "explicit_model_direct"
            if mode_cfg == "enabled":
                return True, "default", "explicit_model_thinking"
            user_text = self._last_user_text(messages or [])
            if not user_text:
                return False, "default", "explicit_model_empty"
            low = user_text.lower().strip("!！。.~～ ")
            if low in _TRIVIAL_GREETINGS or (
                len(low) <= 8 and "?" not in low and "？" not in low and not _COMPLEX_REASONING_RE.search(user_text)
            ):
                return False, "default", "explicit_model_trivial"
            return True, "default", "explicit_model_thinking"

        if req == "reasoning":
            return True, "reasoning", "explicit_reasoning_route"
        if req == "fast":
            return False, "fast", "explicit_fast_route"
        if req == "vision":
            return False, "vision", "explicit_vision_route"
        if req == "default":
            return False, "default", "explicit_default_route"
        if mode_cfg == "enabled":
            return True, ("reasoning" if self._has_reasoning_endpoint() else "default"), "global_enabled"
        if mode_cfg == "disabled":
            return False, ("fast" if self._has_fast_endpoint() else "default"), "global_disabled"

        msgs = messages or []
        if has_images or self._has_image_content(msgs):
            if self._has_vision_endpoint():
                ep = self.endpoint_for("vision")
                return False, ("vision" if (ep.model and ep.supports_vision) else "default"), "multimodal_image"
            return True, "default", "multimodal_image_thinking"
        if self._has_native_file_content(msgs):
            return True, "default", "multimodal_native_file_thinking"

        user_text = self._last_user_text(msgs)
        if not user_text:
            return False, "default", "empty_input"

        low = user_text.lower().strip("!！。.~～ ")
        if low in _TRIVIAL_GREETINGS or (
            len(low) <= 8 and "?" not in low and "？" not in low and not _COMPLEX_REASONING_RE.search(user_text)
        ):
            return False, ("fast" if self._has_fast_endpoint() else "default"), "trivial_query"

        thinking_route = "reasoning" if self._has_reasoning_endpoint() else "default"
        if len(user_text) >= 180 or "```" in user_text or _COMPLEX_REASONING_RE.search(user_text):
            return True, thinking_route, "heuristic_complex_thinking"

        if len(user_text) <= 36 and "\n" not in user_text and _SIMPLE_FACTUAL_RE.search(user_text):
            return False, "default", "heuristic_direct"

        # Substantive user requests default to thinking enabled so the assistant reasons through
        # multi-step problems, tool choices, and answer structure instead of replying blindly.
        return True, thinking_route, "auto_thinking"

    def fallback_chain(self, route: str) -> list[ModelEndpoint]:
        # When user explicitly chose a concrete model, never silently jump to another tier's model;
        # only allow fallback to the same model or tier-safe default if needed.
        if self.requested_model_id and self._selected_entry() is not None and route == "default":
            ep = self.endpoint_for("default")
            return [ep] if (ep.model and ep.base_url) else [self.endpoint_for("default")]

        order_map = {
            "vision": ["vision", "default"],
            "reasoning": ["reasoning", "default", "fast"],
            "fast": ["fast", "default"],
            "default": ["default", "fast", "reasoning"],
        }
        order = order_map.get(route, ["default", "fast", "reasoning"])
        seen: set[tuple[str, str]] = set()
        chain: list[ModelEndpoint] = []
        for candidate_route in order:
            ep = self.endpoint_for(candidate_route)
            if not ep.model or not ep.base_url:
                continue
            dedup_key = (ep.base_url, ep.model)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            chain.append(ep)
        if not chain:
            # Always include primary endpoint even if unconfigured so callers see clear validation/runtime errors.
            chain.append(self.endpoint_for("default"))
        return chain

    @staticmethod
    def _cb_open_key(ep: ModelEndpoint) -> str:
        ident = ep.model_id or ep.model or "unset"
        return f"agent:cb:open:{ep.route}:{ident}"

    @staticmethod
    def _cb_fail_key(ep: ModelEndpoint) -> str:
        ident = ep.model_id or ep.model or "unset"
        return f"agent:cb:fails:{ep.route}:{ident}"

    async def is_circuit_open(self, ep: ModelEndpoint) -> bool:
        if self.redis is None:
            return False
        try:
            return bool(await self.redis.exists(self._cb_open_key(ep)))
        except Exception:
            return False

    async def record_success(self, ep: ModelEndpoint) -> None:
        if self.redis is None:
            return
        try:
            await self.redis.delete(self._cb_fail_key(ep), self._cb_open_key(ep))
        except Exception:
            pass

    async def record_failure(self, ep: ModelEndpoint, exc: Exception | None = None) -> None:
        if self.redis is None:
            return
        if exc is not None and not self.is_transient_provider_error(exc):
            return
        threshold = max(1, int(self.settings.model_cb_failure_threshold))
        cooldown = max(5, int(self.settings.model_cb_cooldown_seconds))
        fail_key = self._cb_fail_key(ep)
        try:
            fails = await self.redis.incr(fail_key)
            await self.redis.expire(fail_key, cooldown * 2)
            if int(fails) >= threshold:
                await self.redis.set(self._cb_open_key(ep), "1", ex=cooldown)
                logger.warning("Model circuit breaker opened route=%s model=%s", ep.route, ep.model)
        except Exception:
            pass

    def build_chat_model(
        self,
        ep: ModelEndpoint,
        *,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        streaming: bool = True,
        thinking_enabled: bool | None = None,
        include_thinking_params: bool = True,
    ) -> ChatOpenAI:
        kwargs: dict[str, Any] = {
            "model": ep.model or "gpt-4o-mini",
            "api_key": ep.api_key or "sk-placeholder",
            "base_url": ep.base_url or "https://api.openai.com/v1",
            "temperature": temperature,
            "streaming": streaming,
            "timeout": self.settings.llm_timeout_seconds,
            "max_retries": 1,
            "stream_usage": True,
            "http_async_client": _get_shared_llm_client(self.settings.llm_timeout_seconds),
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if (
            include_thinking_params
            and thinking_enabled is not None
            and ep.supports_thinking
            and not self.is_thinking_param_unsupported(ep)
        ):
            pref_style = (
                ep.thinking_param_style
                if ep.thinking_param_style and ep.thinking_param_style != "auto"
                else self.settings.llm_thinking_param_style
            )
            style = self._resolve_thinking_style(ep.model, pref_style)
            if style in ("deepseek", "doubao", "glm", "kimi"):
                kwargs["extra_body"] = {"thinking": {"type": "enabled" if thinking_enabled else "disabled"}}
            elif style == "minimax":
                kwargs["extra_body"] = {
                    "thinking": {"type": "enabled" if thinking_enabled else "disabled"},
                    "reasoning_split": True,
                }
            elif style == "anthropic":
                if thinking_enabled:
                    if max_tokens is not None and max_tokens > 1024:
                        budget = max(1024, min(8192, max_tokens - 1024))
                        kwargs["extra_body"] = {"thinking": {"type": "enabled", "budget_tokens": budget}}
                    else:
                        kwargs["extra_body"] = {"thinking": {"type": "enabled"}}
                else:
                    kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
            elif style == "qwen":
                kwargs["extra_body"] = {"enable_thinking": bool(thinking_enabled)}
            elif style in ("openai", "gemini"):
                kwargs["reasoning_effort"] = "medium" if thinking_enabled else "low"
            elif style == "gemini_config":
                kwargs["extra_body"] = {
                    "google": {
                        "thinking_config": {
                            "thinking_budget": 8192 if thinking_enabled else 0,
                            "include_thoughts": bool(thinking_enabled),
                        }
                    }
                }
            elif style == "openrouter":
                kwargs["extra_body"] = {
                    "reasoning": (
                        {"enabled": True, "effort": "medium"}
                        if thinking_enabled
                        else {"enabled": False}
                    )
                }
        return WhitzChatOpenAI(**kwargs)

    async def select_candidates(
        self,
        requested_route: str | None = "auto",
        messages: Sequence[BaseMessage | dict[str, Any]] | None = None,
        *,
        has_images: bool = False,
        task_hint: str | None = None,
    ) -> list[ModelEndpoint]:
        route = self.infer_route(
            requested_route,
            messages,
            has_images=has_images,
            task_hint=task_hint,
        )
        chain = self.fallback_chain(route)
        healthy: list[ModelEndpoint] = []
        tripped: list[ModelEndpoint] = []
        for ep in chain:
            if await self.is_circuit_open(ep):
                tripped.append(ep)
            else:
                healthy.append(ep)
        # Keep tripped endpoints at the very end as last-resort if all circuits are open.
        return healthy if healthy else tripped

    async def get_chat_model(
        self,
        requested_route: str | None = "auto",
        messages: Sequence[BaseMessage | dict[str, Any]] | None = None,
        *,
        has_images: bool = False,
        task_hint: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        streaming: bool = True,
    ) -> tuple[ChatOpenAI, ModelEndpoint]:
        candidates = await self.select_candidates(
            requested_route,
            messages,
            has_images=has_images,
            task_hint=task_hint,
        )
        ep = candidates[0]
        return self.build_chat_model(
            ep,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=streaming,
        ), ep
