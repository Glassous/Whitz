"""Dynamic LLM model catalog loader for the Agent service (synced from Server + Redis)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import AgentSettings, get_settings

logger = logging.getLogger("whitz.agent.catalog")

_VERSION_REDIS_KEY = "llm:models:version"
_CACHE_TTL_SECONDS = 15.0
_CATALOG_CACHE: tuple[float, str, list["CatalogEntry"]] | None = None
_SHARED_CATALOG_CLIENT: httpx.AsyncClient | None = None


@dataclass(frozen=True)
class CatalogEntry:
    id: str
    slug: str
    display_name: str
    base_url: str
    upstream_model: str
    api_key: str
    min_tier: str = "free"
    credit_multiplier: float = 1.0
    supports_vision: bool = False
    supports_thinking: bool = True
    thinking_param_style: str = "auto"
    supports_native_pdf: bool = False
    supports_tools: bool = True
    context_window: int = 128000
    max_output_tokens: int = 8192
    system_roles: tuple[str, ...] = ()
    is_user_selectable: bool = True
    is_enabled: bool = True
    sort_order: int = 100


def _get_catalog_client() -> httpx.AsyncClient:
    global _SHARED_CATALOG_CLIENT
    if _SHARED_CATALOG_CLIENT is None or _SHARED_CATALOG_CLIENT.is_closed:
        _SHARED_CATALOG_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(6.0, connect=3.0),
            trust_env=False,
        )
    return _SHARED_CATALOG_CLIENT


async def aclose_catalog_client() -> None:
    global _SHARED_CATALOG_CLIENT
    if _SHARED_CATALOG_CLIENT is not None and not _SHARED_CATALOG_CLIENT.is_closed:
        try:
            await _SHARED_CATALOG_CLIENT.aclose()
        except Exception:
            pass
    _SHARED_CATALOG_CLIENT = None


def invalidate_catalog_cache() -> None:
    global _CATALOG_CACHE
    _CATALOG_CACHE = None


def build_from_settings(settings: AgentSettings) -> list[CatalogEntry]:
    """Build fallback catalog from legacy env vars (used only when server catalog is unavailable or in unit tests)."""
    base = (settings.llm_base_url or "").strip().rstrip("/")
    model = (settings.llm_model or "").strip()
    if not base and not model:
        return []
    key = (settings.llm_api_key or "").strip()
    roles = ["default"]
    if not (settings.llm_fast_model or "").strip():
        roles.append("fast")
    if not (settings.llm_reasoning_model or "").strip():
        roles.append("reasoning")
    if settings.llm_supports_vision and not (settings.llm_vision_model or "").strip():
        roles.append("vision")

    entries: list[CatalogEntry] = [
        CatalogEntry(
            id="env-default",
            slug=model or "default",
            display_name=model or "default",
            base_url=base,
            upstream_model=model,
            api_key=key,
            min_tier="free",
            credit_multiplier=1.0,
            supports_vision=bool(settings.llm_supports_vision),
            supports_thinking=True,
            thinking_param_style=settings.llm_thinking_param_style,
            system_roles=tuple(roles),
            sort_order=10,
        )
    ]
    for role_name, r_base, r_key, r_model, r_vis, r_think, sort_idx in (
        ("fast", settings.llm_fast_base_url, settings.llm_fast_api_key, settings.llm_fast_model, False, False, 20),
        ("reasoning", settings.llm_reasoning_base_url, settings.llm_reasoning_api_key, settings.llm_reasoning_model, False, True, 30),
        ("vision", settings.llm_vision_base_url, settings.llm_vision_api_key, settings.llm_vision_model, True, False, 40),
    ):
        rm = (r_model or "").strip()
        if not rm:
            continue
        entries.append(
            CatalogEntry(
                id=f"env-{role_name}",
                slug=rm,
                display_name=rm,
                base_url=(r_base or base).strip().rstrip("/"),
                upstream_model=rm,
                api_key=(r_key or key).strip(),
                min_tier="free",
                credit_multiplier=1.0,
                supports_vision=r_vis,
                supports_thinking=r_think,
                thinking_param_style=settings.llm_thinking_param_style,
                system_roles=(role_name,),
                sort_order=sort_idx,
            )
        )
    return entries


def _parse_entry(item: dict[str, Any]) -> CatalogEntry | None:
    if not isinstance(item, dict):
        return None
    mid = str(item.get("id") or "").strip()
    upstream = str(item.get("upstream_model") or "").strip()
    base = str(item.get("base_url") or "").strip().rstrip("/")
    if not mid or not upstream or not base:
        return None
    roles = tuple(str(r).strip().lower() for r in (item.get("system_roles") or []) if str(r).strip())
    return CatalogEntry(
        id=mid,
        slug=str(item.get("slug") or upstream),
        display_name=str(item.get("display_name") or upstream),
        base_url=base,
        upstream_model=upstream,
        api_key=str(item.get("api_key") or ""),
        min_tier=str(item.get("min_tier") or "free").strip().lower(),
        credit_multiplier=max(0.01, float(item.get("credit_multiplier") or 1.0)),
        supports_vision=bool(item.get("supports_vision")),
        supports_thinking=bool(item.get("supports_thinking", True)),
        thinking_param_style=str(item.get("thinking_param_style") or "auto").strip().lower(),
        supports_native_pdf=bool(item.get("supports_native_pdf")),
        supports_tools=bool(item.get("supports_tools", True)),
        context_window=max(1024, int(item.get("context_window") or 128000)),
        max_output_tokens=max(256, int(item.get("max_output_tokens") or 8192)),
        system_roles=roles,
        is_user_selectable=bool(item.get("is_user_selectable", True)),
        is_enabled=bool(item.get("is_enabled", True)),
        sort_order=int(item.get("sort_order") or 100),
    )


async def fetch_catalog(
    settings: AgentSettings | None = None,
    redis_client: Any = None,
) -> list[CatalogEntry]:
    global _CATALOG_CACHE
    s = settings or get_settings()
    ver = "0"
    if redis_client is not None:
        try:
            raw_v = await redis_client.get(_VERSION_REDIS_KEY)
            if isinstance(raw_v, bytes):
                ver = raw_v.decode("utf-8", "ignore") or "0"
            elif isinstance(raw_v, str) and raw_v:
                ver = raw_v
        except Exception:
            pass

    now = time.monotonic()
    if (
        _CATALOG_CACHE is not None
        and _CATALOG_CACHE[1] == ver
        and (now - _CATALOG_CACHE[0]) < _CACHE_TTL_SECONDS
    ):
        return list(_CATALOG_CACHE[2])

    base_url = (s.internal_mcp_base_url or "").strip().rstrip("/")
    if base_url:
        headers: dict[str, str] = {}
        tok = (s.agent_internal_token or "").strip()
        if tok:
            headers["X-Agent-Token"] = tok
        try:
            resp = await _get_catalog_client().get(f"{base_url}/api/internal/models/runtime", headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                raw_models = data.get("models") if isinstance(data, dict) else []
                parsed = [e for item in (raw_models or []) if (e := _parse_entry(item)) is not None]
                resp_ver = str((data or {}).get("version") or ver)
                if parsed:
                    _CATALOG_CACHE = (now, resp_ver, parsed)
                    return list(parsed)
                # Server explicitly returned 0 DB models: cache empty so we don't hammer server,
                # unless legacy env vars exist.
                env_entries = build_from_settings(s)
                if not env_entries:
                    _CATALOG_CACHE = (now, resp_ver, [])
                    return []
        except Exception as exc:
            logger.debug("Catalog fetch from server failed, using fallback if any: %s", exc)

    if _CATALOG_CACHE is not None and _CATALOG_CACHE[2]:
        return list(_CATALOG_CACHE[2])
    return build_from_settings(s)
