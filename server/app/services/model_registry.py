"""Centralized LLM model registry, Fernet key encryption, tier gating, and role resolution."""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.models import LlmModel, User
from app.services import membership

logger = logging.getLogger("whitz.model_registry")

TIER_ORDER: dict[str, int] = {
    membership.FREE: 0,
    membership.PLUS: 1,
    membership.PRO: 2,
}
TIER_LABELS: dict[str, str] = {
    membership.FREE: "Free",
    membership.PLUS: "Plus",
    membership.PRO: "Pro",
}
VALID_SYSTEM_ROLES: tuple[str, ...] = ("default", "fast", "reasoning", "vision", "desktop")
VALID_THINKING_STYLES: tuple[str, ...] = (
    "auto",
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
)

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")
_VERSION_REDIS_KEY = "llm:models:version"
_CACHE_TTL_SECONDS = 15.0
_LOCAL_CACHE: tuple[float, str, list["RuntimeModel"]] | None = None


class ModelRegistryError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class ModelAccessDeniedError(ModelRegistryError):
    def __init__(
        self,
        detail: str,
        *,
        required_tier: str | None = None,
        user_tier: str | None = None,
        model_id: str | None = None,
        model_slug: str | None = None,
    ) -> None:
        super().__init__(403, detail)
        self.required_tier = required_tier
        self.user_tier = user_tier
        self.model_id = model_id
        self.model_slug = model_slug


@dataclass(frozen=True)
class RuntimeModel:
    id: uuid.UUID
    slug: str
    display_name: str
    description: str
    provider_name: str
    icon: str
    base_url: str
    upstream_model: str
    api_key: str
    min_tier: str
    credit_multiplier: float
    currency: str
    input_usd_per_1m: float
    cached_input_usd_per_1m: float
    output_usd_per_1m: float
    pricing_mode: str
    offpeak_discount_ratio: float
    supports_vision: bool
    supports_thinking: bool
    thinking_param_style: str
    supports_native_pdf: bool
    supports_tools: bool
    context_window: int
    max_output_tokens: int
    system_roles: tuple[str, ...]
    is_user_selectable: bool
    desktop_enabled: bool
    is_enabled: bool
    sort_order: int


def _fernet() -> Fernet:
    settings = get_settings()
    secret = (
        (settings.llm_encryption_key or "").strip()
        or (settings.mcp_encryption_key or "").strip()
        or settings.jwt_secret
    )
    digest = hashlib.sha256(f"whitz-llm-v1:{secret}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plain: str | None) -> tuple[str | None, str | None]:
    cleaned = (plain or "").strip()
    if not cleaned:
        return None, None
    tail = cleaned[-4:] if len(cleaned) >= 4 else "****"
    prefix = cleaned[:3] if len(cleaned) >= 7 and "-" in cleaned[:6] else ""
    hint = f"{prefix}••••{tail}" if prefix else f"••••{tail}"
    encrypted = _fernet().encrypt(cleaned.encode("utf-8")).decode("ascii")
    return encrypted, hint[:32]


def decrypt_secret(encrypted: str | None) -> str:
    if not encrypted:
        return ""
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        logger.warning("Failed to decrypt stored LLM secret")
        return ""


def normalize_slug(raw_slug: str | None, fallback_name: str = "") -> str:
    candidate = (raw_slug or "").strip().lower()
    if not candidate:
        candidate = re.sub(r"[^a-z0-9._-]+", "-", (fallback_name or "").strip().lower()).strip("-._")
    if not candidate:
        candidate = f"model-{uuid.uuid4().hex[:6]}"
    candidate = candidate[:64]
    if not _SLUG_RE.match(candidate):
        raise ModelRegistryError(
            400,
            "模型标识 slug 仅支持小写字母、数字、点、短横线与下划线，且需以字母或数字开头（1-64 位）",
        )
    return candidate


def validate_base_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned or len(cleaned) > 512:
        raise ModelRegistryError(400, "模型 Base URL 无效或长度超限")
    try:
        parsed = urlsplit(cleaned)
    except ValueError as exc:
        raise ModelRegistryError(400, "模型 Base URL 格式非法") from exc
    if (parsed.scheme or "").lower() not in ("http", "https") or not parsed.hostname:
        raise ModelRegistryError(400, "仅支持 http:// 或 https:// 协议的 OpenAI 兼容端点")
    if parsed.username or parsed.password:
        raise ModelRegistryError(400, "URL 中不允许携带明文账号密码")
    return cleaned


def normalize_min_tier(raw: str | None) -> str:
    val = (raw or membership.FREE).strip().lower()
    if val not in TIER_ORDER:
        raise ModelRegistryError(400, f"无效会员等级要求: {raw}")
    return val


def normalize_roles(roles: list[str] | tuple[str, ...] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for r in roles or ():
        cleaned = str(r or "").strip().lower()
        if not cleaned:
            continue
        if cleaned not in VALID_SYSTEM_ROLES:
            raise ModelRegistryError(400, f"无效系统用途角色: {cleaned}")
        if cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def normalize_icon(icon: str | None) -> str:
    raw = (icon or "").strip().lower()
    if not raw:
        return ""
    cleaned = re.sub(r"[^a-z0-9_-]", "", raw)[:64]
    return cleaned


def normalize_thinking_style(style: str | None) -> str:
    val = (style or "auto").strip().lower()
    if val not in VALID_THINKING_STYLES:
        raise ModelRegistryError(400, f"无效思考参数协议: {style}")
    return val


def is_tier_allowed(user_tier: str | None, min_tier: str | None) -> bool:
    u_rank = TIER_ORDER.get((user_tier or membership.FREE).strip().lower(), 0)
    m_rank = TIER_ORDER.get((min_tier or membership.FREE).strip().lower(), 0)
    return u_rank >= m_rank


def invalidate_cache() -> None:
    global _LOCAL_CACHE
    _LOCAL_CACHE = None


async def bump_version() -> str:
    invalidate_cache()
    ver = uuid.uuid4().hex[:12]
    try:
        await get_redis().set(_VERSION_REDIS_KEY, ver)
    except Exception:
        pass
    return ver


async def current_version() -> str:
    try:
        val = await get_redis().get(_VERSION_REDIS_KEY)
        if isinstance(val, bytes):
            return val.decode("utf-8", "ignore")
        if isinstance(val, str) and val:
            return val
    except Exception:
        pass
    return "0"


def _row_to_runtime(row: LlmModel) -> RuntimeModel:
    roles = tuple(str(r).strip().lower() for r in (row.system_roles or []) if str(r).strip())
    return RuntimeModel(
        id=row.id,
        slug=row.slug,
        display_name=row.display_name,
        description=row.description or "",
        provider_name=row.provider_name or "",
        icon=normalize_icon(getattr(row, "icon", "")),
        base_url=(row.base_url or "").strip().rstrip("/"),
        upstream_model=(row.upstream_model or "").strip(),
        api_key=decrypt_secret(row.encrypted_api_key),
        min_tier=(row.min_tier or membership.FREE).strip().lower(),
        credit_multiplier=max(0.01, float(row.credit_multiplier or 1.0)),
        currency=("CNY" if (getattr(row, "currency", None) or "").strip().upper() == "CNY" else "USD"),
        input_usd_per_1m=max(0.0, float(row.input_usd_per_1m or 0.0)),
        cached_input_usd_per_1m=max(0.0, float(getattr(row, "cached_input_usd_per_1m", 0.0) or 0.0)),
        output_usd_per_1m=max(0.0, float(row.output_usd_per_1m or 0.0)),
        pricing_mode=(
            pm if (pm := (getattr(row, "pricing_mode", None) or "").strip().lower()) in ("auto_offpeak", "offpeak") else "standard"
        ),
        offpeak_discount_ratio=max(0.01, min(1.0, float(getattr(row, "offpeak_discount_ratio", 1.0) or 1.0))),
        supports_vision=bool(row.supports_vision),
        supports_thinking=bool(row.supports_thinking),
        thinking_param_style=(row.thinking_param_style or "auto").strip().lower(),
        supports_native_pdf=bool(row.supports_native_pdf),
        supports_tools=bool(row.supports_tools),
        context_window=max(1024, int(row.context_window or 128000)),
        max_output_tokens=max(256, int(row.max_output_tokens or 8192)),
        system_roles=roles,
        is_user_selectable=bool(row.is_user_selectable),
        desktop_enabled=bool(row.desktop_enabled),
        is_enabled=bool(row.is_enabled),
        sort_order=int(row.sort_order or 100),
    )


def _env_fallback_models() -> list[RuntimeModel]:
    """Fallback virtual model list when DB is empty and legacy env LLM_* vars are set (tests/initial boot)."""
    s = get_settings()
    base = (s.llm_base_url or "").strip().rstrip("/")
    model = (s.llm_model or "").strip()
    if not base or not model:
        return []
    key = (s.llm_api_key or "").strip()
    roles = ["default", "desktop"]
    if not (s.llm_fast_model or "").strip():
        roles.append("fast")
    if not (s.llm_reasoning_model or "").strip():
        roles.append("reasoning")
    if s.llm_supports_vision and not (s.llm_vision_model or "").strip():
        roles.append("vision")

    items: list[RuntimeModel] = [
        RuntimeModel(
            id=uuid.uuid5(uuid.NAMESPACE_DNS, f"whitz-env-default:{model}"),
            slug=normalize_slug(None, model),
            display_name=model,
            description="环境变量默认模型",
            provider_name="Env",
            icon="",
            base_url=base,
            upstream_model=model,
            api_key=key,
            min_tier=membership.FREE,
            credit_multiplier=1.0,
            currency="USD",
            input_usd_per_1m=0.0,
            cached_input_usd_per_1m=0.0,
            output_usd_per_1m=0.0,
            pricing_mode="standard",
            offpeak_discount_ratio=1.0,
            supports_vision=bool(s.llm_supports_vision),
            supports_thinking=True,
            thinking_param_style="auto",
            supports_native_pdf=False,
            supports_tools=True,
            context_window=128000,
            max_output_tokens=max(256, int(s.desktop_llm_max_tokens or 8192)),
            system_roles=tuple(roles),
            is_user_selectable=True,
            desktop_enabled=True,
            is_enabled=True,
            sort_order=10,
        )
    ]

    for role_name, r_base, r_key, r_model, r_vis, r_think, sort_idx in (
        ("fast", s.llm_fast_base_url, s.llm_fast_api_key, s.llm_fast_model, False, False, 20),
        ("reasoning", s.llm_reasoning_base_url, s.llm_reasoning_api_key, s.llm_reasoning_model, False, True, 30),
        ("vision", s.llm_vision_base_url, s.llm_vision_api_key, s.llm_vision_model, True, False, 40),
    ):
        rm = (r_model or "").strip()
        if not rm:
            continue
        rb = (r_base or base).strip().rstrip("/")
        rk = (r_key or key).strip()
        items.append(
            RuntimeModel(
                id=uuid.uuid5(uuid.NAMESPACE_DNS, f"whitz-env-{role_name}:{rm}"),
                slug=normalize_slug(None, f"{rm}-{role_name}" if rm == model else rm),
                display_name=rm,
                description=f"环境变量 {role_name} 路由模型",
                provider_name="Env",
                icon="",
                base_url=rb,
                upstream_model=rm,
                api_key=rk,
                min_tier=membership.FREE,
                credit_multiplier=1.0,
                currency="USD",
                input_usd_per_1m=0.0,
                cached_input_usd_per_1m=0.0,
                output_usd_per_1m=0.0,
                pricing_mode="standard",
                offpeak_discount_ratio=1.0,
                supports_vision=r_vis,
                supports_thinking=r_think,
                thinking_param_style="auto",
                supports_native_pdf=False,
                supports_tools=True,
                context_window=128000,
                max_output_tokens=8192,
                system_roles=(role_name,),
                is_user_selectable=True,
                desktop_enabled=True,
                is_enabled=True,
                sort_order=sort_idx,
            )
        )
    return items


async def seed_from_env_if_empty(db: AsyncSession) -> int:
    """Import legacy .env LLM_* models into DB once when llm_models table is empty."""
    count = int(await db.scalar(select(func.count(LlmModel.id))) or 0)
    if count > 0:
        return 0
    env_models = _env_fallback_models()
    if not env_models:
        return 0
    for item in env_models:
        enc_key, hint = encrypt_secret(item.api_key)
        db.add(
            LlmModel(
                id=item.id,
                slug=item.slug,
                display_name=item.display_name,
                description=item.description,
                provider_name=item.provider_name,
                base_url=item.base_url,
                upstream_model=item.upstream_model,
                encrypted_api_key=enc_key,
                api_key_hint=hint,
                min_tier=item.min_tier,
                credit_multiplier=item.credit_multiplier,
                supports_vision=item.supports_vision,
                supports_thinking=item.supports_thinking,
                thinking_param_style=item.thinking_param_style,
                supports_native_pdf=item.supports_native_pdf,
                supports_tools=item.supports_tools,
                context_window=item.context_window,
                max_output_tokens=item.max_output_tokens,
                system_roles=list(item.system_roles),
                is_user_selectable=item.is_user_selectable,
                desktop_enabled=item.desktop_enabled,
                is_enabled=True,
                sort_order=item.sort_order,
            )
        )
    await db.commit()
    await bump_version()
    logger.info("Imported %d initial LLM model(s) from environment variables", len(env_models))
    return len(env_models)


async def list_runtime_models(
    db: AsyncSession,
    *,
    include_disabled: bool = False,
    use_cache: bool = True,
) -> list[RuntimeModel]:
    global _LOCAL_CACHE
    now = time.monotonic()
    ver = await current_version()
    if (
        use_cache
        and not include_disabled
        and _LOCAL_CACHE is not None
        and _LOCAL_CACHE[1] == ver
        and (now - _LOCAL_CACHE[0]) < _CACHE_TTL_SECONDS
    ):
        return list(_LOCAL_CACHE[2])

    stmt = select(LlmModel).order_by(LlmModel.sort_order.asc(), LlmModel.created_at.asc())
    rows = list((await db.execute(stmt)).scalars().all())
    if not rows:
        fallback = _env_fallback_models()
        if not include_disabled:
            return [m for m in fallback if m.is_enabled]
        return fallback

    items = [_row_to_runtime(r) for r in rows]
    enabled = [m for m in items if m.is_enabled]
    if not include_disabled:
        _LOCAL_CACHE = (now, ver, enabled)
        return list(enabled)
    return items


async def resolve_role_endpoint(db: AsyncSession, role: str = "default") -> RuntimeModel | None:
    models = await list_runtime_models(db, include_disabled=False)
    if not models:
        return None
    target_role = (role or "default").strip().lower()
    for m in models:
        if target_role in m.system_roles:
            if target_role == "vision" and not m.supports_vision:
                continue
            return m
    if target_role != "default":
        for m in models:
            if "default" in m.system_roles:
                if target_role == "vision" and not m.supports_vision:
                    continue
                return m
    if target_role == "vision":
        for m in models:
            if m.supports_vision:
                return m
        return None
    return models[0]


async def get_runtime_model(db: AsyncSession, model_id_or_slug: uuid.UUID | str) -> RuntimeModel | None:
    models = await list_runtime_models(db, include_disabled=True, use_cache=False)
    raw = str(model_id_or_slug).strip()
    if not raw:
        return None
    try:
        uid = uuid.UUID(raw)
        for m in models:
            if m.id == uid:
                return m
    except ValueError:
        pass
    low = raw.lower()
    for m in models:
        if m.slug.lower() == low:
            return m
    return None


async def resolve_user_model(
    db: AsyncSession,
    user: User,
    model_id: uuid.UUID | str | None = None,
    *,
    channel: str = "web",
) -> tuple[RuntimeModel | None, str, list[RuntimeModel]]:
    """Validate user membership access to a requested model and return ``(selected_model, user_tier, accessible_pool)``."""
    user_tier = membership.effective_tier(user)
    all_enabled = await list_runtime_models(db, include_disabled=False)

    def _channel_ok(m: RuntimeModel) -> bool:
        return m.desktop_enabled if channel == "desktop" else m.is_user_selectable

    accessible = [m for m in all_enabled if _channel_ok(m) and is_tier_allowed(user_tier, m.min_tier)]

    if model_id is None or str(model_id).strip() in ("", "auto"):
        if not all_enabled:
            raise ModelRegistryError(503, "平台暂未配置可用模型，请联系管理员在后台添加")
        if not accessible:
            raise ModelAccessDeniedError(
                "当前会员等级暂无可用模型，请升级会员或联系管理员",
                user_tier=user_tier,
            )
        return None, user_tier, accessible

    raw = str(model_id).strip()
    target: RuntimeModel | None = None
    if channel == "desktop":
        desktop_alias = (get_settings().desktop_llm_model_alias or "whitz-default").strip().lower()
        if raw.lower() in (desktop_alias, "whitz-default"):
            target = await resolve_role_endpoint(db, "desktop")

    if target is None:
        try:
            uid = uuid.UUID(raw)
            target = next((m for m in all_enabled if m.id == uid), None)
        except ValueError:
            low = raw.lower()
            target = next((m for m in all_enabled if m.slug.lower() == low), None)

    if target is None:
        raise ModelRegistryError(404, "所选模型不存在或已被停用")
    if not _channel_ok(target):
        raise ModelAccessDeniedError(
            "该模型未对当前端开放调用",
            required_tier=target.min_tier,
            user_tier=user_tier,
            model_id=str(target.id),
            model_slug=target.slug,
        )
    if not is_tier_allowed(user_tier, target.min_tier):
        label = TIER_LABELS.get(target.min_tier, target.min_tier.upper())
        raise ModelAccessDeniedError(
            f"「{target.display_name}」为 {label} 专属模型，当前会员等级无权调用",
            required_tier=target.min_tier,
            user_tier=user_tier,
            model_id=str(target.id),
            model_slug=target.slug,
        )
    return target, user_tier, accessible


def select_cheapest_model(pool: list[RuntimeModel]) -> RuntimeModel | None:
    """Pick the cheapest accessible model from ``pool`` (preferring tool-capable models)."""
    if not pool:
        return None
    return min(
        pool,
        key=lambda m: (
            not m.supports_tools,
            float(m.credit_multiplier or 1.0),
            float(m.input_usd_per_1m or 0.0) + float(m.output_usd_per_1m or 0.0),
            int(m.sort_order or 0),
        ),
    )


def serialize_public_model(m: RuntimeModel, user_tier: str) -> dict[str, Any]:
    accessible = is_tier_allowed(user_tier, m.min_tier)
    label = TIER_LABELS.get(m.min_tier, m.min_tier.upper())
    return {
        "id": str(m.id),
        "slug": m.slug,
        "display_name": m.display_name,
        "description": m.description,
        "provider_name": m.provider_name,
        "icon": m.icon,
        "min_tier": m.min_tier,
        "credit_multiplier": m.credit_multiplier,
        "supports_vision": m.supports_vision,
        "supports_thinking": m.supports_thinking,
        "supports_tools": m.supports_tools,
        "context_window": m.context_window,
        "max_output_tokens": m.max_output_tokens,
        "is_default": "default" in m.system_roles,
        "accessible": accessible,
        "locked_reason": None if accessible else f"需要 {label} 会员",
    }


def serialize_admin_model(row: LlmModel) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "slug": row.slug,
        "display_name": row.display_name,
        "description": row.description or "",
        "provider_name": row.provider_name or "",
        "icon": normalize_icon(getattr(row, "icon", "")),
        "base_url": row.base_url,
        "upstream_model": row.upstream_model,
        "has_api_key": bool(row.encrypted_api_key),
        "api_key_hint": row.api_key_hint,
        "min_tier": row.min_tier,
        "credit_multiplier": float(row.credit_multiplier or 1.0),
        "currency": ("CNY" if (getattr(row, "currency", None) or "").strip().upper() == "CNY" else "USD"),
        "input_usd_per_1m": float(row.input_usd_per_1m or 0.0),
        "cached_input_usd_per_1m": float(getattr(row, "cached_input_usd_per_1m", 0.0) or 0.0),
        "output_usd_per_1m": float(row.output_usd_per_1m or 0.0),
        "pricing_mode": (
            pm if (pm := (getattr(row, "pricing_mode", None) or "").strip().lower()) in ("auto_offpeak", "offpeak") else "standard"
        ),
        "offpeak_discount_ratio": float(getattr(row, "offpeak_discount_ratio", 1.0) or 1.0),
        "supports_vision": bool(row.supports_vision),
        "supports_thinking": bool(row.supports_thinking),
        "thinking_param_style": row.thinking_param_style or "auto",
        "supports_native_pdf": bool(row.supports_native_pdf),
        "supports_tools": bool(row.supports_tools),
        "context_window": int(row.context_window or 128000),
        "max_output_tokens": int(row.max_output_tokens or 8192),
        "system_roles": list(row.system_roles or []),
        "is_user_selectable": bool(row.is_user_selectable),
        "desktop_enabled": bool(row.desktop_enabled),
        "is_enabled": bool(row.is_enabled),
        "sort_order": int(row.sort_order or 100),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def serialize_internal_runtime(m: RuntimeModel) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "slug": m.slug,
        "display_name": m.display_name,
        "base_url": m.base_url,
        "upstream_model": m.upstream_model,
        "api_key": m.api_key,
        "min_tier": m.min_tier,
        "credit_multiplier": m.credit_multiplier,
        "supports_vision": m.supports_vision,
        "supports_thinking": m.supports_thinking,
        "thinking_param_style": m.thinking_param_style,
        "supports_native_pdf": m.supports_native_pdf,
        "supports_tools": m.supports_tools,
        "context_window": m.context_window,
        "max_output_tokens": m.max_output_tokens,
        "system_roles": list(m.system_roles),
        "is_user_selectable": m.is_user_selectable,
        "is_enabled": m.is_enabled,
        "sort_order": m.sort_order,
    }


async def clear_roles_from_others(
    db: AsyncSession,
    roles: list[str],
    *,
    exclude_id: uuid.UUID | None = None,
) -> None:
    if not roles:
        return
    role_set = set(roles)
    rows = list((await db.execute(select(LlmModel))).scalars().all())
    for row in rows:
        if exclude_id is not None and row.id == exclude_id:
            continue
        existing = [str(r).strip().lower() for r in (row.system_roles or []) if str(r).strip()]
        filtered = [r for r in existing if r not in role_set]
        if len(filtered) != len(existing):
            row.system_roles = filtered


PROBE_PROMPT = "你好，请用一句话回复我。"


def _collect_text(value: Any, out: list[str]) -> None:
    """递归收集响应中的文本片段，兼容 OpenAI / Anthropic / Gemini 结构。"""
    if isinstance(value, str):
        if value.strip():
            out.append(value.strip())
    elif isinstance(value, list):
        for item in value:
            _collect_text(item, out)
    elif isinstance(value, dict):
        for key in ("text", "content", "output_text"):
            if key in value:
                _collect_text(value[key], out)


def _extract_reply_text(payload: Any) -> str:
    """从上游响应体中提取模型回复正文；取不到正文时返回空字符串。"""
    if not isinstance(payload, dict):
        return ""
    out: list[str] = []
    choices = payload.get("choices")
    if isinstance(choices, list):
        for choice in choices:
            if not isinstance(choice, dict):
                continue
            message = choice.get("message")
            if isinstance(message, dict):
                _collect_text(message.get("content"), out)
            _collect_text(choice.get("text"), out)
    if not out:
        # Anthropic /v1/messages 原生结构
        _collect_text(payload.get("content"), out)
    if not out:
        # Gemini 原生结构
        candidates = payload.get("candidates")
        if isinstance(candidates, list):
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                content = candidate.get("content")
                if isinstance(content, dict):
                    _collect_text(content.get("parts"), out)
                _collect_text(candidate.get("text"), out)
    return " ".join(part for part in out if part).strip()


def _extract_error_detail(payload: Any, raw_text: str) -> str:
    """从上游错误响应里提取尽量具体的原因。"""
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or error.get("msg") or "").strip()
            code = error.get("code") or error.get("type")
            if message:
                return f"{message}（{code}）" if code else message
        elif isinstance(error, str) and error.strip():
            return error.strip()
        for key in ("message", "msg", "detail", "error_msg", "error_description"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    text = (raw_text or "").strip()
    return text[:400] if text else "上游返回了空响应体"


async def probe_model_endpoint(
    *,
    base_url: str,
    api_key: str,
    upstream_model: str,
    timeout_seconds: float = 30.0,
) -> dict[str, Any]:
    """真实发送一次对话请求，只有拿到非空回复才算连通成功。"""
    safe_base = validate_base_url(base_url)
    url = safe_base if safe_base.endswith("/chat/completions") else f"{safe_base}/chat/completions"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    payload = {
        "model": upstream_model.strip(),
        "messages": [{"role": "user", "content": PROBE_PROMPT}],
        "max_tokens": 64,
        "temperature": 0.0,
        "stream": False,
    }
    started = time.monotonic()

    def elapsed_ms() -> int:
        return max(1, int((time.monotonic() - started) * 1000))

    def failure(detail: str, *, status_code: int | None = None) -> dict[str, Any]:
        return {
            "ok": False,
            "status_code": status_code,
            "latency_ms": elapsed_ms(),
            "model": upstream_model.strip(),
            "reply": "",
            "preview": "",
            "detail": detail,
        }

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(8.0, timeout_seconds)),
            trust_env=False,
        ) as client:
            resp = await client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException:
        return failure(
            f"请求超时：{timeout_seconds:.0f} 秒内没有返回任何回复，请检查 Base URL 是否可达、模型是否过慢。"
        )
    except httpx.HTTPError as exc:
        return failure(f"网络请求失败：{exc}")
    except Exception as exc:  # noqa: BLE001 - 探测接口需要把异常原文回显给管理员
        return failure(f"请求异常：{exc}")

    latency_ms = elapsed_ms()
    raw_text = resp.text or ""
    try:
        parsed: Any = resp.json()
    except ValueError:
        parsed = None

    if resp.status_code >= 400:
        reason = _extract_error_detail(parsed, raw_text)
        return failure(f"上游返回 HTTP {resp.status_code}：{reason}", status_code=resp.status_code)

    if parsed is None:
        snippet = raw_text.strip()[:300] or "（空响应体）"
        return failure(
            f"上游返回了非 JSON 响应（HTTP {resp.status_code}）：{snippet}",
            status_code=resp.status_code,
        )

    if isinstance(parsed, dict) and parsed.get("error"):
        return failure(
            f"上游返回错误：{_extract_error_detail(parsed, raw_text)}",
            status_code=resp.status_code,
        )

    reply = _extract_reply_text(parsed)
    if not reply:
        finish_reason = ""
        reasoning_only = False
        choices = parsed.get("choices") if isinstance(parsed, dict) else None
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            finish_reason = str(choices[0].get("finish_reason") or "")
            message = choices[0].get("message")
            if isinstance(message, dict):
                reasoning = message.get("reasoning_content") or message.get("reasoning")
                reasoning_only = bool(str(reasoning or "").strip())
        reason_hint = f"（finish_reason={finish_reason}）" if finish_reason else ""
        if reasoning_only:
            hint = "模型只返回了思考内容、正文为空，可尝试调大 max_tokens 或检查思考参数配置"
        else:
            hint = "没有回复正文"
        snippet = raw_text.strip()[:300] or "（空响应体）"
        return failure(
            f"上游返回 HTTP {resp.status_code} 但{hint}{reason_hint}，原始响应：{snippet}",
            status_code=resp.status_code,
        )

    model_name = upstream_model.strip()
    if isinstance(parsed, dict) and isinstance(parsed.get("model"), str) and parsed["model"].strip():
        model_name = parsed["model"].strip()
    return {
        "ok": True,
        "status_code": resp.status_code,
        "latency_ms": latency_ms,
        "model": model_name,
        "reply": reply,
        "preview": reply[:160],
        "detail": f"已收到模型真实回复（{len(reply)} 字符）",
    }
