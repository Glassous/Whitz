"""Admin control-plane API for proactive moments, campaigns, budgets, calendar overrides, and funnel metrics."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db.models import (
    ImageModel,
    ProactiveEvent,
    ProactiveTrigger,
    User,
    UserProactiveSetting,
)
from app.db.session import get_db
from app.services import (
    audit,
    festival_calendar,
    membership,
    proactive_activity,
    proactive_images,
    proactive_service,
)

router = APIRouter(
    prefix="/api/admin/proactive",
    tags=["admin-proactive"],
    dependencies=[Depends(require_admin)],
)

_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _rate_pct(num: int, den: int) -> float:
    return round((num / den) * 100.0, 1) if den > 0 else 0.0


def _normalize_slug(raw: str) -> str:
    slug = _SLUG_RE.sub("_", (raw or "").strip().lower()).strip("_-")
    if not slug:
        slug = f"campaign_{uuid.uuid4().hex[:8]}"
    return slug[:64]


class GlobalConfigUpdateIn(BaseModel):
    enabled: bool | None = None
    image_enabled: bool | None = None
    default_weekly_limit: int | None = Field(default=None, ge=0, le=14)
    monthly_global_budget_usd: float | None = Field(default=None, ge=0.0, le=100000.0)
    monthly_global_budget_cny: float | None = Field(default=None, ge=0.0, le=1000000.0)
    monthly_user_budget_usd: float | None = Field(default=None, ge=0.0, le=1000.0)
    monthly_user_budget_cny: float | None = Field(default=None, ge=0.0, le=10000.0)
    image_model_id: uuid.UUID | None = None
    clear_image_model: bool = False
    max_images_per_tick: int | None = Field(default=None, ge=1, le=8)


class TemplateVariantIn(BaseModel):
    key: str = Field(min_length=1, max_length=32)
    title: str = Field(default="", max_length=120)
    body: str = Field(min_length=1, max_length=800)


class TriggerCreateIn(BaseModel):
    slug: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    category: Literal["festival", "milestone", "reactivation", "campaign"] = "campaign"
    trigger_type: Literal["solar", "lunar", "birthday", "anniversary", "reactivation", "manual"] = "manual"
    calendar_rule: dict[str, Any] = Field(default_factory=dict)
    date_overrides: dict[str, str] = Field(default_factory=dict)
    schedule_date: date | None = None
    theme: str = Field(default="campaign_brand", max_length=32)
    emoji: str = Field(default="✨", max_length=16)
    badge_text: str = Field(default="专属彩蛋", max_length=32)
    send_window_start: str = Field(default="09:00", max_length=8)
    send_window_end: str = Field(default="21:00", max_length=8)
    priority: int = Field(default=50, ge=0, le=1000)
    enabled: bool = True
    allow_image: bool = True
    image_min_tier: Literal["free", "plus", "pro"] = "pro"
    llm_min_tier: Literal["free", "plus", "pro"] = "plus"
    avatar_blend_enabled: bool = True
    templates: list[TemplateVariantIn] = Field(default_factory=list, max_length=10)
    llm_prompt_hint: str = Field(default="", max_length=2000)
    image_prompt_template: str = Field(default="", max_length=2000)
    target_tiers: list[Literal["free", "plus", "pro"]] = Field(default_factory=lambda: ["free", "plus", "pro"])
    target_user_ids: list[str] | None = None


class TriggerUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: Literal["festival", "milestone", "reactivation", "campaign"] | None = None
    trigger_type: Literal["solar", "lunar", "birthday", "anniversary", "reactivation", "manual"] | None = None
    calendar_rule: dict[str, Any] | None = None
    date_overrides: dict[str, str] | None = None
    schedule_date: date | None = None
    clear_schedule_date: bool = False
    theme: str | None = Field(default=None, max_length=32)
    emoji: str | None = Field(default=None, max_length=16)
    badge_text: str | None = Field(default=None, max_length=32)
    send_window_start: str | None = Field(default=None, max_length=8)
    send_window_end: str | None = Field(default=None, max_length=8)
    priority: int | None = Field(default=None, ge=0, le=1000)
    enabled: bool | None = None
    allow_image: bool | None = None
    image_min_tier: Literal["free", "plus", "pro"] | None = None
    llm_min_tier: Literal["free", "plus", "pro"] | None = None
    avatar_blend_enabled: bool | None = None
    templates: list[TemplateVariantIn] | None = Field(default=None, max_length=10)
    llm_prompt_hint: str | None = Field(default=None, max_length=2000)
    image_prompt_template: str | None = Field(default=None, max_length=2000)
    target_tiers: list[Literal["free", "plus", "pro"]] | None = None
    target_user_ids: list[str] | None = None
    clear_target_users: bool = False


class TriggerPreviewIn(BaseModel):
    tier: Literal["free", "plus", "pro"] = "pro"
    user_id: uuid.UUID | None = None
    variant_key: str | None = None
    allow_llm: bool = True


class TriggerSendTestIn(BaseModel):
    target_email: str | None = Field(default=None, max_length=320)
    tier_override: Literal["free", "plus", "pro"] | None = None
    include_image: bool = True
    allow_llm: bool = True
    variant_key: str | None = None


class TriggerDispatchIn(BaseModel):
    dry_run: bool = True
    period: str | None = Field(default=None, max_length=64)
    include_image: bool = True
    limit: int = Field(default=100, ge=1, le=500)


@router.get("/config")
async def get_config(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    cfg = await proactive_service.get_global_config(db, use_cache=False)
    now = datetime.now(timezone.utc)
    spend = await proactive_images.get_monthly_spend(db, now_utc=now)
    img_models = (
        await db.execute(select(ImageModel).order_by(ImageModel.sort_order.asc(), ImageModel.created_at.asc()))
    ).scalars().all()
    return {
        "config": proactive_service.serialize_global_config(cfg),
        "monthly_spend": spend,
        "image_models": [
            {
                "id": str(m.id),
                "display_name": m.display_name,
                "supports_edits": bool(m.supports_edits),
                "is_enabled": bool(m.is_enabled),
                "is_default": bool(m.is_default),
                "currency": m.currency,
                "price_per_image": float(m.price_per_image or 0.0),
            }
            for m in img_models
        ],
    }


@router.patch("/config")
async def update_config(
    body: GlobalConfigUpdateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cfg = await proactive_service.get_global_config(db, use_cache=False)
    if body.enabled is not None:
        cfg.enabled = body.enabled
    if body.image_enabled is not None:
        cfg.image_enabled = body.image_enabled
    if body.default_weekly_limit is not None:
        cfg.default_weekly_limit = body.default_weekly_limit
    if body.monthly_global_budget_usd is not None:
        cfg.monthly_global_budget_usd = body.monthly_global_budget_usd
    if body.monthly_global_budget_cny is not None:
        cfg.monthly_global_budget_cny = body.monthly_global_budget_cny
    if body.monthly_user_budget_usd is not None:
        cfg.monthly_user_budget_usd = body.monthly_user_budget_usd
    if body.monthly_user_budget_cny is not None:
        cfg.monthly_user_budget_cny = body.monthly_user_budget_cny
    if body.clear_image_model:
        cfg.image_model_id = None
    elif body.image_model_id is not None:
        m = await db.get(ImageModel, body.image_model_id)
        if m is None:
            raise HTTPException(404, "指定的生图模型不存在")
        cfg.image_model_id = m.id
    if body.max_images_per_tick is not None:
        cfg.max_images_per_tick = body.max_images_per_tick
    cfg.updated_by = admin.id
    await db.commit()
    await db.refresh(cfg)
    proactive_service.invalidate_global_config_cache()
    await audit.record(
        "proactive.config_update",
        actor=admin,
        target_type="proactive_config",
        target_id="1",
        request=request,
        metadata={
            "enabled": cfg.enabled,
            "image_enabled": cfg.image_enabled,
            "default_weekly_limit": cfg.default_weekly_limit,
        },
    )
    return proactive_service.serialize_global_config(cfg)


@router.get("/overview")
async def get_overview(
    days: int = Query(default=30, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    cfg = await proactive_service.get_global_config(db, use_cache=False)
    spend = await proactive_images.get_monthly_spend(db, now_utc=now)

    row = (
        await db.execute(
            select(
                func.count(ProactiveEvent.id),
                func.sum(case((ProactiveEvent.opened_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.replied_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.opted_out_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.image_file_id.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.avatar_blended.is_(True), 1), else_=0)),
                func.sum(case((ProactiveEvent.degraded_reason.is_not(None), 1), else_=0)),
            ).where(
                ProactiveEvent.status == "sent", ProactiveEvent.is_test.is_(False),
                ProactiveEvent.created_at >= cutoff,
            )
        )
    ).one()
    sent = int(row[0] or 0)
    opened = int(row[1] or 0)
    replied = int(row[2] or 0)
    opted_out = int(row[3] or 0)
    images_ok = int(row[4] or 0)
    avatar_blended = int(row[5] or 0)
    degraded = int(row[6] or 0)
    return {
        "days": days,
        "sent": sent,
        "opened": opened,
        "replied": replied,
        "opted_out": opted_out,
        "open_rate_pct": _rate_pct(opened, sent),
        "reply_rate_pct": _rate_pct(replied, sent),
        "opt_out_rate_pct": _rate_pct(opted_out, sent),
        "images_generated": images_ok,
        "avatar_blended": avatar_blended,
        "degraded_count": degraded,
        "monthly_spend": spend,
        "config": proactive_service.serialize_global_config(cfg),
    }


@router.get("/triggers")
async def list_triggers(
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    triggers = list(
        (
            await db.execute(
                select(ProactiveTrigger).order_by(ProactiveTrigger.priority.desc(), ProactiveTrigger.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    stats_rows = (
        await db.execute(
            select(
                ProactiveEvent.trigger_id,
                func.count(ProactiveEvent.id),
                func.sum(case((ProactiveEvent.opened_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.replied_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.opted_out_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.image_file_id.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.avatar_blended.is_(True), 1), else_=0)),
                func.sum(case((ProactiveEvent.degraded_reason.is_not(None), 1), else_=0)),
            )
            .where(
                ProactiveEvent.trigger_id.is_not(None),
                ProactiveEvent.status == "sent", ProactiveEvent.is_test.is_(False),
                ProactiveEvent.created_at >= cutoff,
            )
            .group_by(ProactiveEvent.trigger_id)
        )
    ).all()
    stats_map: dict[uuid.UUID, dict[str, Any]] = {}
    for tid, sent, opened, replied, opt_out, img_ok, avatar_ok, deg in stats_rows:
        s = int(sent or 0)
        o = int(opened or 0)
        r = int(replied or 0)
        x = int(opt_out or 0)
        stats_map[tid] = {
            "sent": s,
            "opened": o,
            "replied": r,
            "opted_out": x,
            "images_generated": int(img_ok or 0),
            "avatar_blended": int(avatar_ok or 0),
            "degraded_count": int(deg or 0),
            "open_rate_pct": _rate_pct(o, s),
            "reply_rate_pct": _rate_pct(r, s),
            "opt_out_rate_pct": _rate_pct(x, s),
        }

    out = []
    for tr in triggers:
        item = proactive_service.serialize_trigger(tr)
        item["stats"] = stats_map.get(
            tr.id,
            {
                "sent": 0,
                "opened": 0,
                "replied": 0,
                "opted_out": 0,
                "images_generated": 0,
                "avatar_blended": 0,
                "degraded_count": 0,
                "open_rate_pct": 0.0,
                "reply_rate_pct": 0.0,
                "opt_out_rate_pct": 0.0,
            },
        )
        out.append(item)
    return out


@router.post("/triggers", status_code=status.HTTP_201_CREATED)
async def create_trigger(
    body: TriggerCreateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    slug = _normalize_slug(body.slug or body.name)
    exists = (
        await db.execute(select(ProactiveTrigger.id).where(ProactiveTrigger.slug == slug))
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(409, f"触发器标识「{slug}」已存在")
    theme = body.theme if body.theme in proactive_service.VALID_THEMES else "campaign_brand"
    row = ProactiveTrigger(
        id=uuid.uuid4(),
        slug=slug,
        name=body.name.strip(),
        category=body.category,
        trigger_type=body.trigger_type,
        calendar_rule=dict(body.calendar_rule or {}),
        date_overrides=dict(body.date_overrides or {}),
        schedule_date=body.schedule_date,
        theme=theme,
        emoji=body.emoji.strip()[:16] or "✨",
        badge_text=body.badge_text.strip()[:32] or "专属彩蛋",
        send_window_start=body.send_window_start.strip()[:8] or "09:00",
        send_window_end=body.send_window_end.strip()[:8] or "21:00",
        priority=body.priority,
        enabled=body.enabled,
        allow_image=body.allow_image,
        image_min_tier=body.image_min_tier,
        llm_min_tier=body.llm_min_tier,
        avatar_blend_enabled=body.avatar_blend_enabled,
        templates=[t.model_dump() for t in body.templates],
        llm_prompt_hint=body.llm_prompt_hint.strip(),
        image_prompt_template=body.image_prompt_template.strip(),
        target_tiers=list(body.target_tiers or ["free", "plus", "pro"]),
        target_user_ids=body.target_user_ids or None,
    )
    db.add(row)
    await proactive_activity.invalidate_calendar(db)
    await db.commit()
    await db.refresh(row)
    await audit.record(
        "proactive.trigger_create",
        actor=admin,
        target_type="proactive_trigger",
        target_id=str(row.id),
        request=request,
        metadata={"slug": row.slug, "category": row.category},
    )
    return proactive_service.serialize_trigger(row)


@router.patch("/triggers/{trigger_id}")
async def update_trigger(
    trigger_id: uuid.UUID,
    body: TriggerUpdateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(ProactiveTrigger, trigger_id)
    if row is None:
        raise HTTPException(404, "触发器不存在")
    for field in (
        "name",
        "category",
        "trigger_type",
        "calendar_rule",
        "date_overrides",
        "emoji",
        "badge_text",
        "send_window_start",
        "send_window_end",
        "priority",
        "enabled",
        "allow_image",
        "image_min_tier",
        "llm_min_tier",
        "avatar_blend_enabled",
        "llm_prompt_hint",
        "image_prompt_template",
        "target_tiers",
    ):
        val = getattr(body, field)
        if val is not None:
            setattr(row, field, val)
    if body.theme is not None:
        row.theme = body.theme if body.theme in proactive_service.VALID_THEMES else "campaign_brand"
    if body.clear_schedule_date:
        row.schedule_date = None
    elif body.schedule_date is not None:
        row.schedule_date = body.schedule_date
    if body.templates is not None:
        row.templates = [t.model_dump() for t in body.templates]
    if body.clear_target_users:
        row.target_user_ids = None
    elif body.target_user_ids is not None:
        row.target_user_ids = body.target_user_ids or None
    await proactive_activity.invalidate_calendar(db)
    await db.commit()
    await db.refresh(row)
    await audit.record(
        "proactive.trigger_update",
        actor=admin,
        target_type="proactive_trigger",
        target_id=str(row.id),
        request=request,
        metadata={"slug": row.slug, "enabled": row.enabled},
    )
    return proactive_service.serialize_trigger(row)


@router.delete("/triggers/{trigger_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_trigger(
    trigger_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    row = await db.get(ProactiveTrigger, trigger_id)
    if row is None:
        raise HTTPException(404, "触发器不存在")
    await db.delete(row)
    await db.commit()
    await audit.record(
        "proactive.trigger_delete",
        actor=admin,
        target_type="proactive_trigger",
        target_id=str(trigger_id),
        request=request,
        metadata={"slug": row.slug},
    )


@router.get("/triggers/{trigger_id}/variants")
async def get_trigger_variants(
    trigger_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    tr = await db.get(ProactiveTrigger, trigger_id)
    if tr is None:
        raise HTTPException(404, "触发器不存在")
    rows = (
        await db.execute(
            select(
                ProactiveEvent.variant_key,
                func.count(ProactiveEvent.id),
                func.sum(case((ProactiveEvent.opened_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.replied_at.is_not(None), 1), else_=0)),
                func.sum(case((ProactiveEvent.opted_out_at.is_not(None), 1), else_=0)),
            )
            .where(ProactiveEvent.trigger_id == trigger_id, ProactiveEvent.status == "sent", ProactiveEvent.is_test.is_(False))
            .group_by(ProactiveEvent.variant_key)
        )
    ).all()
    by_key = {str(vk or "default"): (int(s or 0), int(o or 0), int(r or 0), int(x or 0)) for vk, s, o, r, x in rows}
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for tpl in tr.templates or []:
        k = str(tpl.get("key") or "v1")
        seen.add(k)
        s, o, r, x = by_key.get(k, (0, 0, 0, 0))
        out.append(
            {
                "variant_key": k,
                "title": tpl.get("title") or "",
                "body": tpl.get("body") or "",
                "sent": s,
                "opened": o,
                "replied": r,
                "opted_out": x,
                "open_rate_pct": _rate_pct(o, s),
                "reply_rate_pct": _rate_pct(r, s),
                "opt_out_rate_pct": _rate_pct(x, s),
            }
        )
    for k, (s, o, r, x) in by_key.items():
        if k not in seen:
            out.append(
                {
                    "variant_key": k,
                    "title": "",
                    "body": "",
                    "sent": s,
                    "opened": o,
                    "replied": r,
                    "opted_out": x,
                    "open_rate_pct": _rate_pct(o, s),
                    "reply_rate_pct": _rate_pct(r, s),
                    "opt_out_rate_pct": _rate_pct(x, s),
                }
            )
    return out


@router.get("/calendar-preview")
async def calendar_preview(
    days: int = Query(default=90, ge=1, le=370),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    triggers = list((await db.execute(select(ProactiveTrigger))).scalars().all())
    today_bjt = datetime.now(timezone(timedelta(hours=8))).date()
    return festival_calendar.preview_upcoming_triggers(triggers, start_date=today_bjt, days=days)


@router.post("/triggers/{trigger_id}/preview")
async def preview_trigger_endpoint(
    trigger_id: uuid.UUID,
    body: TriggerPreviewIn,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tr = await db.get(ProactiveTrigger, trigger_id)
    if tr is None:
        raise HTTPException(404, "触发器不存在")
    target = await db.get(User, body.user_id) if body.user_id else admin
    return await proactive_service.preview_trigger(
        db,
        tr,
        tier=body.tier,
        user=target,
        preferred_variant=body.variant_key,
        allow_llm=body.allow_llm,
    )


@router.post("/triggers/{trigger_id}/send-test")
async def send_test_trigger(
    trigger_id: uuid.UUID,
    body: TriggerSendTestIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tr = await db.get(ProactiveTrigger, trigger_id)
    if tr is None:
        raise HTTPException(404, "触发器不存在")
    target = admin
    if body.target_email and body.target_email.strip():
        found = (
            await db.execute(select(User).where(func.lower(User.email) == body.target_email.strip().lower()))
        ).scalar_one_or_none()
        if found is None:
            raise HTTPException(404, f"未找到邮箱为 {body.target_email} 的用户")
        target = found
    if target.id != admin.id:
        cfg = await proactive_service.get_or_create_settings(db, target)
        reason = await proactive_service.trigger_block(db, target, cfg, tr, datetime.now(timezone.utc))
        if reason:
            return {"sent": False, "reason": reason}
    res = await proactive_service.deliver_trigger_to_user(
        db,
        target,
        tr,
        period="test",
        years=1 if tr.trigger_type == "anniversary" else None,
        force=True,
        include_image=body.include_image,
        allow_llm=body.allow_llm,
        tier_override=body.tier_override,
        preferred_variant=body.variant_key,
    )
    await audit.record(
        "proactive.send_test",
        actor=admin,
        target_type="proactive_trigger",
        target_id=str(tr.id),
        request=request,
        metadata={
            "target_user_id": str(target.id),
            "include_image": body.include_image,
            "avatar_blended": res.get("avatar_blended"),
            "degraded_reason": res.get("degraded_reason"),
        },
    )
    return res


@router.post("/triggers/{trigger_id}/dispatch-now")
async def dispatch_trigger_now(
    trigger_id: uuid.UUID,
    body: TriggerDispatchIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tr = await db.get(ProactiveTrigger, trigger_id)
    if tr is None:
        raise HTTPException(404, "触发器不存在")
    now = datetime.now(timezone.utc)
    period = (body.period or "").strip() or f"manual:{now.strftime('%Y-%m-%d')}"
    users = list((await db.execute(select(User).where(User.is_active.is_(True)).limit(body.limit))).scalars().all())
    matched: list[User] = []
    for u in users:
        tier = membership.effective_tier(u, now)
        if not await proactive_service._user_matches_trigger_audience(u, tr, tier):
            continue
        cfg = await db.get(UserProactiveSetting, u.id)
        if cfg is None:
            cfg = UserProactiveSetting(user_id=u.id, enabled=True, timezone=u.timezone or "Asia/Shanghai",
                quiet_hours_start="22:30", quiet_hours_end="08:00", categories={}, weekly_campaign_limit=2)
        if await proactive_service.trigger_block(db, u, cfg, tr, now, check_duplicate=period):
            continue
        matched.append(u)

    if body.dry_run:
        return {"dry_run": True, "period": period, "matched_count": len(matched)}

    sent_count = 0
    skipped_count = 0
    degraded_count = 0
    for u in matched:
        res = await proactive_service.deliver_trigger_to_user(
            db,
            u,
            tr,
            period=period,
            force=False,
            include_image=body.include_image,
        )
        if res.get("sent"):
            sent_count += 1
            if res.get("degraded_reason"):
                degraded_count += 1
        else:
            skipped_count += 1

    await audit.record(
        "proactive.dispatch_now",
        actor=admin,
        target_type="proactive_trigger",
        target_id=str(tr.id),
        request=request,
        metadata={
            "period": period,
            "matched": len(matched),
            "sent": sent_count,
            "skipped": skipped_count,
            "degraded": degraded_count,
        },
    )
    return {
        "dry_run": False,
        "period": period,
        "matched_count": len(matched),
        "sent_count": sent_count,
        "skipped_count": skipped_count,
        "degraded_count": degraded_count,
    }


@router.get("/events")
async def list_admin_events(
    trigger_id: uuid.UUID | None = Query(default=None),
    tier: str | None = Query(default=None),
    degraded_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(ProactiveEvent, User.email, User.display_name).outerjoin(User, ProactiveEvent.user_id == User.id)
    count_stmt = select(func.count(ProactiveEvent.id))
    if trigger_id is not None:
        stmt = stmt.where(ProactiveEvent.trigger_id == trigger_id)
        count_stmt = count_stmt.where(ProactiveEvent.trigger_id == trigger_id)
    if tier:
        stmt = stmt.where(ProactiveEvent.tier == tier)
        count_stmt = count_stmt.where(ProactiveEvent.tier == tier)
    if degraded_only:
        stmt = stmt.where(ProactiveEvent.degraded_reason.is_not(None))
        count_stmt = count_stmt.where(ProactiveEvent.degraded_reason.is_not(None))
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.order_by(desc(ProactiveEvent.created_at)).offset(offset).limit(limit))).all()
    items = []
    for ev, email, display_name in rows:
        data = proactive_service.serialize_event(ev)
        data["user_email"] = email
        data["user_display_name"] = display_name
        items.append(data)
    return {"total": total, "items": items}
