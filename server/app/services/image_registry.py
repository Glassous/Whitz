"""Centralized image model registry, tier gating, ratio/size resolution, and endpoint probing."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import get_redis
from app.db.models import ImageModel, User
from app.services import membership
from app.services.model_registry import (
    TIER_LABELS,
    ModelAccessDeniedError,
    ModelRegistryError,
    _extract_error_detail,
    decrypt_secret,
    is_tier_allowed,
    normalize_icon,
    normalize_min_tier,
    normalize_slug,
    validate_base_url,
)

logger = logging.getLogger("whitz.image_registry")

DEFAULT_RATIOS: tuple[str, ...] = ("1:1", "3:4", "4:3", "9:16", "16:9")
DEFAULT_SIZE_MAP: dict[str, str] = {
    "1:1": "1024x1024",
    "3:4": "1024x1365",
    "4:3": "1365x1024",
    "9:16": "1024x1792",
    "16:9": "1792x1024",
}

_VERSION_REDIS_KEY = "image:models:version"
_CACHE_TTL_SECONDS = 15.0
_LOCAL_CACHE: tuple[float, str, list["RuntimeImageModel"]] | None = None


@dataclass(frozen=True)
class RuntimeImageModel:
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
    credits_per_image: float
    currency: str
    price_per_image: float
    supported_ratios: tuple[str, ...]
    size_map: dict[str, str]
    supports_edits: bool
    extra_params: dict[str, Any]
    is_default: bool
    is_user_selectable: bool
    is_enabled: bool
    sort_order: int


def invalidate_cache() -> None:
    global _LOCAL_CACHE
    _LOCAL_CACHE = None


async def bump_version() -> str:
    invalidate_cache()
    version = uuid.uuid4().hex[:12]
    try:
        await get_redis().set(_VERSION_REDIS_KEY, version)
    except Exception as exc:
        logger.debug("image model version bump redis failed: %s", exc)
    return version


async def current_version() -> str:
    try:
        val = await get_redis().get(_VERSION_REDIS_KEY)
        if val:
            return val.decode("utf-8") if isinstance(val, (bytes, bytearray)) else str(val)
    except Exception:
        pass
    return "local"


def normalize_currency(value: str | None) -> str:
    return "CNY" if (value or "").strip().upper() == "CNY" else "USD"


def normalize_ratios(ratios: list[str] | tuple[str, ...] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in ratios or []:
        val = str(raw or "").strip()
        if not val or val in seen:
            continue
        seen.add(val)
        out.append(val)
    return out or list(DEFAULT_RATIOS)


def normalize_size_map(raw: dict[str, Any] | None) -> dict[str, str]:
    merged = dict(DEFAULT_SIZE_MAP)
    if isinstance(raw, dict):
        for k, v in raw.items():
            rk = str(k or "").strip()
            rv = str(v or "").strip()
            if rk and rv:
                merged[rk] = rv
    return merged


def resolve_size_for_ratio(model: RuntimeImageModel, ratio: str | None) -> tuple[str, str]:
    cleaned = (ratio or "").strip()
    if cleaned not in model.supported_ratios:
        cleaned = model.supported_ratios[0] if model.supported_ratios else "1:1"
    size = model.size_map.get(cleaned) or DEFAULT_SIZE_MAP.get(cleaned) or "1024x1024"
    return cleaned, size


def _row_to_runtime(row: ImageModel) -> RuntimeImageModel:
    ratios = normalize_ratios(list(row.supported_ratios or []))
    smap = normalize_size_map(dict(row.size_map or {}))
    return RuntimeImageModel(
        id=row.id,
        slug=row.slug,
        display_name=row.display_name,
        description=row.description or "",
        provider_name=row.provider_name or "",
        icon=row.icon or "",
        base_url=row.base_url.rstrip("/"),
        upstream_model=row.upstream_model,
        api_key=decrypt_secret(row.encrypted_api_key),
        min_tier=normalize_min_tier(row.min_tier),
        credits_per_image=max(0.0, float(row.credits_per_image if row.credits_per_image is not None else 5.0)),
        currency=normalize_currency(row.currency),
        price_per_image=max(0.0, float(row.price_per_image or 0.0)),
        supported_ratios=tuple(ratios),
        size_map=smap,
        supports_edits=bool(row.supports_edits),
        extra_params=dict(row.extra_params or {}),
        is_default=bool(row.is_default),
        is_user_selectable=bool(row.is_user_selectable),
        is_enabled=bool(row.is_enabled),
        sort_order=int(row.sort_order or 100),
    )


async def list_runtime_image_models(
    db: AsyncSession,
    *,
    include_disabled: bool = False,
) -> list[RuntimeImageModel]:
    global _LOCAL_CACHE
    version = await current_version()
    now = time.monotonic()
    if (
        not include_disabled
        and _LOCAL_CACHE is not None
        and _LOCAL_CACHE[1] == version
        and (now - _LOCAL_CACHE[0]) < _CACHE_TTL_SECONDS
    ):
        return list(_LOCAL_CACHE[2])

    stmt = select(ImageModel).order_by(ImageModel.sort_order.asc(), ImageModel.created_at.asc())
    if not include_disabled:
        stmt = stmt.where(ImageModel.is_enabled.is_(True))
    rows = (await db.execute(stmt)).scalars().all()
    models = [_row_to_runtime(r) for r in rows]
    if not include_disabled:
        _LOCAL_CACHE = (now, version, models)
    return list(models)


async def get_runtime_image_model(
    db: AsyncSession,
    model_id_or_slug: uuid.UUID | str,
) -> RuntimeImageModel | None:
    models = await list_runtime_image_models(db, include_disabled=False)
    target = str(model_id_or_slug).strip()
    for m in models:
        if str(m.id) == target or m.slug == target:
            return m
    return None


async def resolve_user_image_model(
    db: AsyncSession,
    user: User,
    *,
    requested_model_id: uuid.UUID | str | None = None,
) -> RuntimeImageModel:
    user_tier = membership.effective_tier(user)
    enabled = await list_runtime_image_models(db, include_disabled=False)
    if not enabled:
        raise ModelRegistryError(503, "管理员尚未配置可用的生图模型")

    target_id = requested_model_id or getattr(user, "preferred_image_model_id", None)
    if target_id is not None:
        target_str = str(target_id).strip()
        chosen = next((m for m in enabled if str(m.id) == target_str or m.slug == target_str), None)
        if chosen is not None:
            if not is_tier_allowed(user_tier, chosen.min_tier):
                req_label = TIER_LABELS.get(chosen.min_tier, chosen.min_tier.title())
                if requested_model_id is not None:
                    raise ModelAccessDeniedError(
                        f"生图模型「{chosen.display_name}」仅限 {req_label} 及以上会员使用",
                        required_tier=chosen.min_tier,
                        user_tier=user_tier,
                        model_id=str(chosen.id),
                        model_slug=chosen.slug,
                    )
            else:
                return chosen
        elif requested_model_id is not None:
            raise ModelRegistryError(404, "指定的生图模型不存在或已停用")

    accessible = [m for m in enabled if is_tier_allowed(user_tier, m.min_tier)]
    if not accessible:
        raise ModelAccessDeniedError(
            "当前会员等级暂无可用的生图模型，请升级会员或联系管理员",
            required_tier=enabled[0].min_tier,
            user_tier=user_tier,
        )
    default_pick = next((m for m in accessible if m.is_default), None)
    return default_pick or accessible[0]


def serialize_public_image_model(m: RuntimeImageModel, user_tier: str) -> dict[str, Any]:
    accessible = is_tier_allowed(user_tier, m.min_tier)
    return {
        "id": str(m.id),
        "slug": m.slug,
        "display_name": m.display_name,
        "description": m.description,
        "provider_name": m.provider_name,
        "icon": m.icon,
        "min_tier": m.min_tier,
        "accessible": accessible,
        "credits_per_image": m.credits_per_image,
        "supported_ratios": list(m.supported_ratios),
        "supports_edits": m.supports_edits,
        "is_default": m.is_default,
        "sort_order": m.sort_order,
    }


def serialize_admin_image_model(row: ImageModel) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "slug": row.slug,
        "display_name": row.display_name,
        "description": row.description or "",
        "provider_name": row.provider_name or "",
        "icon": row.icon or "",
        "base_url": row.base_url,
        "upstream_model": row.upstream_model,
        "has_api_key": bool(row.encrypted_api_key),
        "api_key_hint": row.api_key_hint or "",
        "min_tier": normalize_min_tier(row.min_tier),
        "credits_per_image": float(row.credits_per_image if row.credits_per_image is not None else 5.0),
        "currency": normalize_currency(row.currency),
        "price_per_image": float(row.price_per_image or 0.0),
        "supported_ratios": normalize_ratios(list(row.supported_ratios or [])),
        "size_map": normalize_size_map(dict(row.size_map or {})),
        "supports_edits": bool(row.supports_edits),
        "extra_params": dict(row.extra_params or {}),
        "is_default": bool(row.is_default),
        "is_user_selectable": bool(row.is_user_selectable),
        "is_enabled": bool(row.is_enabled),
        "sort_order": int(row.sort_order or 100),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def build_openai_images_url(base_url: str, action: str = "generations") -> str:
    clean = (base_url or "").strip().rstrip("/")
    if clean.endswith(f"/images/{action}"):
        return clean
    if clean.endswith("/images"):
        return f"{clean}/{action}"
    return f"{clean}/images/{action}"


async def probe_image_model_endpoint(
    *,
    base_url: str,
    upstream_model: str,
    api_key: str,
    timeout_seconds: float = 30.0,
) -> dict[str, Any]:
    clean_url = validate_base_url(base_url)
    endpoint = build_openai_images_url(clean_url, "generations")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": upstream_model,
        "prompt": "A minimal white geometric cube on a clean studio background",
        "n": 1,
        "size": "1024x1024",
    }
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, trust_env=False) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
    except httpx.TimeoutException:
        return {
            "ok": False,
            "status_code": None,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "detail": f"生图接口测试超时（>{int(timeout_seconds)}s）",
        }
    except Exception as exc:
        return {
            "ok": False,
            "status_code": None,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "detail": f"无法连接生图接口：{exc}",
        }

    latency_ms = round((time.perf_counter() - started) * 1000)
    try:
        body = resp.json()
    except Exception:
        body = None

    if resp.status_code >= 400:
        detail = _extract_error_detail(body, resp.text)
        return {
            "ok": False,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "detail": f"上游返回 {resp.status_code}: {detail}",
        }

    data_items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data_items, list) or not data_items:
        return {
            "ok": False,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "detail": "上游返回 200，但未包含 OpenAI Images 标准 data 列表",
        }

    return {
        "ok": True,
        "status_code": resp.status_code,
        "latency_ms": latency_ms,
        "detail": f"连通正常（返回 {len(data_items)} 张图片数据）",
    }
