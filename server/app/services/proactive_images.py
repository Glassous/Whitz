"""Proactive holiday image pipeline with avatar fusion, budget caps, and 3-tier fallback."""

from __future__ import annotations

import io
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    ProactiveEvent,
    ProactiveGlobalConfig,
    ProactiveTrigger,
    User,
    UserProactiveSetting,
)
from app.services import image_gateway, image_registry

logger = logging.getLogger("whitz.proactive.images")


@dataclass(frozen=True)
class ProactiveImageResult:
    image_item: dict[str, Any] | None = None
    file_id: uuid.UUID | None = None
    avatar_blended: bool = False
    degraded_reason: str | None = None
    cost_currency: str | None = None
    cost_amount: float = 0.0


def prepare_avatar_png(raw_bytes: bytes, *, max_side: int = 1024) -> tuple[bytes, str, str]:
    """Normalize uploaded user avatar (webp/png/jpg) into a crisp <=1024px PNG for /images/edits."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        mode = "RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB"
        converted = img.convert(mode)
        w, h = converted.size
        if max(w, h) > max_side:
            converted.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        converted.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "user_avatar.png", "image/png"


async def pick_proactive_image_model(
    db: AsyncSession,
    global_cfg: ProactiveGlobalConfig,
    *,
    prefer_edits: bool = True,
) -> image_registry.RuntimeImageModel | None:
    enabled = await image_registry.list_runtime_image_models(db, include_disabled=False)
    if not enabled:
        return None
    if global_cfg.image_model_id is not None:
        chosen = next((m for m in enabled if m.id == global_cfg.image_model_id), None)
        if chosen is not None:
            return chosen
    if prefer_edits:
        edit_default = next((m for m in enabled if m.supports_edits and m.is_default), None)
        if edit_default is not None:
            return edit_default
        edit_any = next((m for m in enabled if m.supports_edits), None)
        if edit_any is not None:
            return edit_any
    return next((m for m in enabled if m.is_default), enabled[0])


def _month_start_utc(now_utc: datetime) -> datetime:
    dt = now_utc.astimezone(timezone.utc)
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def get_monthly_spend(
    db: AsyncSession,
    *,
    now_utc: datetime,
    user_id: uuid.UUID | None = None,
) -> dict[str, float]:
    start = _month_start_utc(now_utc)
    stmt = (
        select(
            ProactiveEvent.cost_currency,
            func.coalesce(func.sum(ProactiveEvent.cost_amount), 0.0),
        )
        .where(
            ProactiveEvent.created_at >= start,
            ProactiveEvent.cost_amount > 0,
        )
        .group_by(ProactiveEvent.cost_currency)
    )
    if user_id is not None:
        stmt = stmt.where(ProactiveEvent.user_id == user_id)
    rows = (await db.execute(stmt)).all()
    totals = {"USD": 0.0, "CNY": 0.0}
    for cur, amt in rows:
        key = "CNY" if str(cur or "").upper() == "CNY" else "USD"
        totals[key] += float(amt or 0.0)
    return totals


async def check_image_budget(
    db: AsyncSession,
    global_cfg: ProactiveGlobalConfig,
    user: User,
    model: image_registry.RuntimeImageModel,
    *,
    now_utc: datetime,
) -> tuple[bool, str | None]:
    est = max(0.0, float(model.price_per_image or 0.0))
    if est <= 0:
        return True, None
    cur = "CNY" if model.currency == "CNY" else "USD"
    global_spend = (await get_monthly_spend(db, now_utc=now_utc)).get(cur, 0.0)
    global_cap = float(
        global_cfg.monthly_global_budget_cny if cur == "CNY" else global_cfg.monthly_global_budget_usd
    )
    if global_cap >= 0 and (global_spend + est) > global_cap:
        return False, "global_budget_exceeded"

    user_spend = (await get_monthly_spend(db, now_utc=now_utc, user_id=user.id)).get(cur, 0.0)
    user_cap = float(
        global_cfg.monthly_user_budget_cny if cur == "CNY" else global_cfg.monthly_user_budget_usd
    )
    if user_cap >= 0 and (user_spend + est) > user_cap:
        return False, "user_budget_exceeded"
    return True, None


def build_prompt_pair(trigger: ProactiveTrigger, *, user_name: str, has_avatar: bool) -> tuple[str, str]:
    base = (trigger.image_prompt_template or "").strip()
    if not base:
        base = (
            f"Warm refined modern editorial illustration celebrating {trigger.name}. "
            "Cozy atmospheric lighting, artistic keepsake greeting card aesthetic, "
            "strictly NO text, NO letters, NO watermark."
        )
    avatar_prompt = base.replace("{user_name}", user_name or "friend")
    if has_avatar and "reference avatar" not in avatar_prompt.lower():
        avatar_prompt = (
            "Preserve the recognizable face, features, and character style from the provided reference avatar "
            f"and seamlessly integrate them into this scene: {avatar_prompt}"
        )
    fallback_prompt = (
        f"Minimalist warm editorial holiday illustration celebrating {trigger.name}, "
        "atmospheric seasonal lighting, refined modern art style, strictly NO text, NO letters, NO watermark."
    )
    return avatar_prompt, fallback_prompt


def _to_generated_image_item(
    res: dict[str, Any],
    *,
    call_id: str,
    prompt: str,
    avatar_blended: bool,
) -> dict[str, Any]:
    return {
        "call_id": call_id,
        "prompt": prompt[:240],
        "aspect_ratio": res.get("aspect_ratio") or "1:1",
        "mode": res.get("mode") or ("edit" if avatar_blended else "generate"),
        "model_name": res.get("model_name") or "",
        "status": "completed",
        "file_id": res.get("file_id"),
        "filename": res.get("filename"),
        "ext": res.get("ext") or ".png",
        "mime_type": res.get("mime_type") or "image/png",
        "category": "image",
        "size_bytes": res.get("size_bytes") or 0,
        "preview_url": res.get("preview_url"),
        "thumb_url": res.get("thumb_url"),
        "preview_expires_at": res.get("preview_expires_at"),
        "avatar_blended": avatar_blended,
    }


async def generate_proactive_card_image(
    db: AsyncSession,
    *,
    user: User,
    conversation_id: uuid.UUID,
    trigger: ProactiveTrigger,
    global_cfg: ProactiveGlobalConfig,
    user_cfg: UserProactiveSetting,
    avatar_reader: Any | None = None,
    now_utc: datetime | None = None,
    call_id: str | None = None,
) -> ProactiveImageResult:
    """3-tier graceful fallback: avatar-blended edits -> pure generations -> text-only."""
    now = now_utc or datetime.now(timezone.utc)
    if not global_cfg.enabled:
        return ProactiveImageResult(degraded_reason="kill_switch_global")
    if not global_cfg.image_enabled:
        return ProactiveImageResult(degraded_reason="kill_switch_image")
    if not trigger.allow_image:
        return ProactiveImageResult(degraded_reason="trigger_image_disabled")
    settings = get_settings()
    if not settings.cos_configured:
        return ProactiveImageResult(degraded_reason="no_cos")

    want_avatar = bool(trigger.avatar_blend_enabled and getattr(user_cfg, "avatar_blend_consent", True))
    avatar_bytes: tuple[bytes, str, str] | None = None
    avatar_missing_reason: str | None = None
    if want_avatar:
        if avatar_reader is None:
            from app.api.routes.users import read_user_avatar_bytes

            avatar_reader = read_user_avatar_bytes
        try:
            raw_tuple = avatar_reader(user.id)
            if raw_tuple is not None:
                avatar_bytes = prepare_avatar_png(raw_tuple[0])
            else:
                avatar_missing_reason = "no_avatar"
        except Exception as exc:
            logger.debug("Avatar read/normalize failed for %s: %s", user.id, exc)
            avatar_missing_reason = "avatar_invalid"

    model = await pick_proactive_image_model(db, global_cfg, prefer_edits=avatar_bytes is not None)
    if model is None:
        return ProactiveImageResult(degraded_reason="no_image_model")

    budget_ok, budget_reason = await check_image_budget(db, global_cfg, user, model, now_utc=now)
    if not budget_ok:
        return ProactiveImageResult(degraded_reason=budget_reason)

    cid = call_id or f"proactive-{uuid.uuid4().hex[:12]}"
    avatar_prompt, gen_prompt = build_prompt_pair(
        trigger, user_name=user.display_name or "", has_avatar=avatar_bytes is not None
    )
    degraded_reason: str | None = avatar_missing_reason

    # L1: Avatar-blended /images/edits
    if avatar_bytes is not None and model.supports_edits:
        try:
            res = await image_gateway.generate_and_persist_image(
                db,
                user=user,
                conversation_id=conversation_id,
                prompt=avatar_prompt,
                aspect_ratio="1:1",
                source_image_bytes=avatar_bytes,
                requested_model_id=str(model.id),
                call_id=cid,
                bill_credits=False,
                skip_user_credit_check=True,
                filename_prefix=f"gift_{trigger.slug}",
                timeout_seconds=90.0,
            )
            fid = uuid.UUID(res["file_id"]) if res.get("file_id") else None
            return ProactiveImageResult(
                image_item=_to_generated_image_item(res, call_id=cid, prompt=avatar_prompt, avatar_blended=True),
                file_id=fid,
                avatar_blended=True,
                degraded_reason=None,
                cost_currency=model.currency,
                cost_amount=float(model.price_per_image or 0.0),
            )
        except Exception as exc:
            logger.warning("Proactive avatar-blend image failed for user=%s trigger=%s: %s", user.id, trigger.slug, exc)
            degraded_reason = "avatar_edit_failed_fallback"
    elif avatar_bytes is not None and not model.supports_edits:
        degraded_reason = "model_no_edits_fallback"

    # L2: Pure creative /images/generations fallback
    try:
        res = await image_gateway.generate_and_persist_image(
            db,
            user=user,
            conversation_id=conversation_id,
            prompt=gen_prompt,
            aspect_ratio="1:1",
            requested_model_id=str(model.id),
            call_id=cid,
            bill_credits=False,
            skip_user_credit_check=True,
            filename_prefix=f"gift_{trigger.slug}",
            timeout_seconds=90.0,
        )
        fid = uuid.UUID(res["file_id"]) if res.get("file_id") else None
        return ProactiveImageResult(
            image_item=_to_generated_image_item(res, call_id=cid, prompt=gen_prompt, avatar_blended=False),
            file_id=fid,
            avatar_blended=False,
            degraded_reason=degraded_reason,
            cost_currency=model.currency,
            cost_amount=float(model.price_per_image or 0.0),
        )
    except Exception as exc:
        logger.warning("Proactive fallback image gen failed for user=%s trigger=%s: %s", user.id, trigger.slug, exc)
        return ProactiveImageResult(
            image_item=None,
            file_id=None,
            avatar_blended=False,
            degraded_reason="upstream_image_error",
            cost_currency=model.currency,
            cost_amount=0.0,
        )
