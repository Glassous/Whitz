"""Proactivity & Festival Moments Engine for Whitz Personal Agent.

Architecture (4 layers):
1. Trigger layer: Solar & Chinese lunar festivals (via `festival_calendar`), user
   milestones (birthday, registration anniversary), reactivation, and Admin campaigns.
2. Decision layer (zero LLM cost): Global kill switch, user master & category toggles,
   quiet hours (defers cleanly), weekly frequency cap, same-day priority deduplication,
   and DB-enforced idempotency `(user_id, trigger_id, period)`.
3. Generation layer:
   - Free: template copy variants (zero LLM cost, lightweight A/B key tracking)
   - Plus: fast-LLM personalized rewrite with automatic template fallback
   - Pro: personalized copy + individual avatar-blended holiday artwork (platform
     subsidized, monthly global/per-user budget caps, 3-tier graceful fallback)
4. Delivery & funnel tracking: Main Conversation Message (`tool_payload.proactive_card`
   + `tool_payload.generated_images`), `realtime_bus.publish_user_event` (fixing latent
   bug), persistent unread count, external channels + pluggable push provider, and
   `sent -> opened -> replied -> opted_out` funnel attribution.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from sqlalchemy import desc, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    ConversationFile,
    MemoryEntry,
    Message,
    ProactiveEvent,
    ProactiveGlobalConfig,
    ProactiveTrigger,
    User,
    UserNote,
    UserProactiveSetting,
)
from app.db.session import SessionLocal
from app.services import (
    cross_chat_memory,
    festival_calendar,
    membership,
    proactive_images,
    push_provider,
    realtime_bus,
)
from app.services.model_registry import is_tier_allowed

logger = logging.getLogger("whitz.proactive")

FREQUENCY_PRESETS: dict[str, dict[str, int]] = {
    "off": {"daily_limit": 0, "min_interval_hours": 24},
    "low": {"daily_limit": 1, "min_interval_hours": 10},
    "medium": {"daily_limit": 2, "min_interval_hours": 4},
    "high": {"daily_limit": 4, "min_interval_hours": 2},
}
VALID_TOPICS = frozenset({"checkin", "todo_reminder", "feed_digest", "care_followup"})
VALID_CATEGORIES = ("festival", "milestone", "reactivation", "campaign", "checkin")
DEFAULT_CATEGORIES: dict[str, bool] = {
    "festival": True,
    "milestone": True,
    "reactivation": False,
    "campaign": True,
    "checkin": True,
}
VALID_THEMES = frozenset(
    {
        "spring_red",
        "lantern_gold",
        "mid_autumn_amber",
        "christmas_eve_pine",
        "birthday_rose",
        "anniversary_violet",
        "new_year_champagne",
        "campaign_brand",
    }
)

_PROACTIVE_TASK: asyncio.Task[Any] | None = None
_TICK_INTERVAL_SECONDS = 900  # 15 minutes
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)

_GLOBAL_CFG_CACHE: tuple[float, ProactiveGlobalConfig] | None = None
_GLOBAL_CFG_TTL = 15.0
_IMAGE_SEM_MAP: dict[int, asyncio.Semaphore] = {}


def _get_image_semaphore(limit: int) -> asyncio.Semaphore:
    n = max(1, min(int(limit or 4), 8))
    sem = _IMAGE_SEM_MAP.get(n)
    if sem is None:
        sem = asyncio.Semaphore(n)
        _IMAGE_SEM_MAP[n] = sem
    return sem


def invalidate_global_config_cache() -> None:
    global _GLOBAL_CFG_CACHE
    _GLOBAL_CFG_CACHE = None


def is_in_quiet_hours(now_local: datetime, start_str: str, end_str: str) -> bool:
    """Return True if `now_local` falls inside [start, end), supporting overnight spans like 23:00-08:00."""
    sh, sm = festival_calendar.parse_hhmm(start_str, (23, 0))
    eh, em = festival_calendar.parse_hhmm(end_str, (8, 0))
    cur_min = now_local.hour * 60 + now_local.minute
    start_min = sh * 60 + sm
    end_min = eh * 60 + em
    if start_min == end_min:
        return False
    if start_min < end_min:
        return start_min <= cur_min < end_min
    return cur_min >= start_min or cur_min < end_min


def _safe_tz(tz_name: str | None) -> Any:
    try:
        return ZoneInfo((tz_name or "Asia/Shanghai").strip())
    except (ZoneInfoNotFoundError, ValueError):
        return timezone(timedelta(hours=8))


def normalize_categories(raw: dict[str, Any] | None) -> dict[str, bool]:
    merged = dict(DEFAULT_CATEGORIES)
    if isinstance(raw, dict):
        for k in VALID_CATEGORIES:
            if k in raw:
                merged[k] = bool(raw[k])
    return merged


def serialize_global_config(cfg: ProactiveGlobalConfig) -> dict[str, Any]:
    return {
        "enabled": bool(cfg.enabled),
        "image_enabled": bool(cfg.image_enabled),
        "default_weekly_limit": int(cfg.default_weekly_limit if cfg.default_weekly_limit is not None else 2),
        "monthly_global_budget_usd": float(cfg.monthly_global_budget_usd or 0.0),
        "monthly_global_budget_cny": float(cfg.monthly_global_budget_cny or 0.0),
        "monthly_user_budget_usd": float(cfg.monthly_user_budget_usd or 0.0),
        "monthly_user_budget_cny": float(cfg.monthly_user_budget_cny or 0.0),
        "image_model_id": str(cfg.image_model_id) if cfg.image_model_id else None,
        "max_images_per_tick": int(cfg.max_images_per_tick or 4),
        "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
    }


def serialize_trigger(tr: ProactiveTrigger) -> dict[str, Any]:
    return {
        "id": str(tr.id),
        "slug": tr.slug,
        "name": tr.name,
        "category": tr.category,
        "trigger_type": tr.trigger_type,
        "calendar_rule": dict(tr.calendar_rule or {}),
        "date_overrides": dict(tr.date_overrides or {}),
        "schedule_date": tr.schedule_date.isoformat() if tr.schedule_date else None,
        "theme": tr.theme or "campaign_brand",
        "emoji": tr.emoji or "✨",
        "badge_text": tr.badge_text or "专属彩蛋",
        "send_window_start": tr.send_window_start or "09:00",
        "send_window_end": tr.send_window_end or "21:00",
        "priority": int(tr.priority or 50),
        "enabled": bool(tr.enabled),
        "allow_image": bool(tr.allow_image),
        "image_min_tier": tr.image_min_tier or "pro",
        "llm_min_tier": tr.llm_min_tier or "plus",
        "avatar_blend_enabled": bool(tr.avatar_blend_enabled),
        "templates": list(tr.templates or []),
        "llm_prompt_hint": tr.llm_prompt_hint or "",
        "image_prompt_template": tr.image_prompt_template or "",
        "target_tiers": list(tr.target_tiers or ["free", "plus", "pro"]),
        "target_user_ids": list(tr.target_user_ids) if tr.target_user_ids else None,
        "last_dispatched_at": tr.last_dispatched_at.isoformat() if tr.last_dispatched_at else None,
        "created_at": tr.created_at.isoformat() if tr.created_at else None,
        "updated_at": tr.updated_at.isoformat() if tr.updated_at else None,
    }


def serialize_settings(row: UserProactiveSetting) -> dict[str, Any]:
    return {
        "enabled": bool(row.enabled),
        "frequency": row.frequency,
        "quiet_hours_start": row.quiet_hours_start,
        "quiet_hours_end": row.quiet_hours_end,
        "timezone": row.timezone,
        "daily_limit": int(row.daily_limit if row.daily_limit is not None else 2),
        "min_interval_hours": int(row.min_interval_hours or 4),
        "weekly_campaign_limit": int(row.weekly_campaign_limit if row.weekly_campaign_limit is not None else 2),
        "avatar_blend_consent": bool(
            True if getattr(row, "avatar_blend_consent", None) is None else row.avatar_blend_consent
        ),
        "categories": normalize_categories(getattr(row, "categories", None)),
        "topics": list(row.topics or []),
        "push_channel_ids": list(row.push_channel_ids or []),
        "last_proactive_at": row.last_proactive_at.isoformat() if row.last_proactive_at else None,
    }


def serialize_event(ev: ProactiveEvent) -> dict[str, Any]:
    return {
        "id": str(ev.id),
        "user_id": str(ev.user_id),
        "trigger_id": str(ev.trigger_id) if ev.trigger_id else None,
        "conversation_id": str(ev.conversation_id) if ev.conversation_id else None,
        "message_id": str(ev.message_id) if ev.message_id else None,
        "image_file_id": str(ev.image_file_id) if ev.image_file_id else None,
        "period": ev.period,
        "topic": ev.topic,
        "tier": ev.tier,
        "variant_key": ev.variant_key,
        "status": ev.status,
        "summary": ev.summary,
        "avatar_blended": bool(ev.avatar_blended),
        "degraded_reason": ev.degraded_reason,
        "cost_currency": ev.cost_currency,
        "cost_amount": float(ev.cost_amount or 0.0),
        "opened_at": ev.opened_at.isoformat() if ev.opened_at else None,
        "replied_at": ev.replied_at.isoformat() if ev.replied_at else None,
        "opted_out_at": ev.opted_out_at.isoformat() if ev.opted_out_at else None,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
    }


async def get_global_config(db: AsyncSession, *, use_cache: bool = True) -> ProactiveGlobalConfig:
    global _GLOBAL_CFG_CACHE
    now_m = time.monotonic()
    if use_cache and _GLOBAL_CFG_CACHE is not None and (now_m - _GLOBAL_CFG_CACHE[0]) < _GLOBAL_CFG_TTL:
        return _GLOBAL_CFG_CACHE[1]
    row = await db.get(ProactiveGlobalConfig, 1)
    if row is None:
        row = ProactiveGlobalConfig(id=1)
        db.add(row)
        try:
            await db.commit()
            await db.refresh(row)
        except IntegrityError:
            await db.rollback()
            row = await db.get(ProactiveGlobalConfig, 1)
            assert row is not None
    if use_cache:
        snapshot = ProactiveGlobalConfig(
            id=row.id,
            enabled=bool(row.enabled),
            image_enabled=bool(row.image_enabled),
            default_weekly_limit=int(row.default_weekly_limit if row.default_weekly_limit is not None else 2),
            monthly_global_budget_usd=float(row.monthly_global_budget_usd or 0.0),
            monthly_global_budget_cny=float(row.monthly_global_budget_cny or 0.0),
            monthly_user_budget_usd=float(row.monthly_user_budget_usd or 0.0),
            monthly_user_budget_cny=float(row.monthly_user_budget_cny or 0.0),
            image_model_id=row.image_model_id,
            max_images_per_tick=int(row.max_images_per_tick or 4),
            updated_by=row.updated_by,
            updated_at=row.updated_at,
        )
        _GLOBAL_CFG_CACHE = (now_m, snapshot)
        return snapshot
    return row


async def get_or_create_settings(db: AsyncSession, user: User) -> UserProactiveSetting:
    row = (
        await db.execute(select(UserProactiveSetting).where(UserProactiveSetting.user_id == user.id))
    ).scalar_one_or_none()
    if row is None:
        row = UserProactiveSetting(
            user_id=user.id,
            enabled=True,
            frequency="medium",
            quiet_hours_start="22:30",
            quiet_hours_end="08:00",
            timezone=(getattr(user, "timezone", None) or "Asia/Shanghai").strip() or "Asia/Shanghai",
            daily_limit=2,
            min_interval_hours=4,
            weekly_campaign_limit=2,
            avatar_blend_consent=True,
            categories=dict(DEFAULT_CATEGORIES),
            topics=["checkin", "todo_reminder", "feed_digest", "care_followup"],
            push_channel_ids=[],
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    return row


def _safe_replace(template: str, variables: dict[str, str]) -> str:
    text = template or ""
    for k, v in variables.items():
        text = text.replace("{" + k + "}", v)
    return text.strip()


def render_template_variant(
    trigger: ProactiveTrigger,
    *,
    user_name: str,
    assistant_name: str,
    years: int | None = None,
    preferred_key: str | None = None,
    rng: random.Random | None = None,
) -> dict[str, str]:
    variants = [v for v in (trigger.templates or []) if isinstance(v, dict) and str(v.get("body") or "").strip()]
    if not variants:
        variants = [
            {
                "key": "default",
                "title": f"{trigger.name}快乐",
                "body": f"{{user_name}}，{trigger.name}安康！{{assistant_name}} 在这里给你送上一份小彩蛋。",
            }
        ]
    picked: dict[str, Any] | None = None
    if preferred_key:
        picked = next((v for v in variants if str(v.get("key") or "") == preferred_key), None)
    if picked is None:
        chooser = rng or random
        picked = chooser.choice(variants)

    vars_map = {
        "user_name": (user_name or "朋友").strip() or "朋友",
        "assistant_name": (assistant_name or "Whitz").strip() or "Whitz",
        "years": str(years) if years is not None else "1",
    }
    return {
        "variant_key": str(picked.get("key") or "v1")[:32],
        "title": _safe_replace(str(picked.get("title") or trigger.name), vars_map)[:120],
        "body": _safe_replace(str(picked.get("body") or ""), vars_map)[:800],
    }


async def _rewrite_copy_with_fast_llm(
    *,
    trigger: ProactiveTrigger,
    base_title: str,
    base_body: str,
    user_name: str,
    assistant_name: str,
    memories: list[str],
    years: int | None = None,
) -> tuple[str, str] | None:
    settings = get_settings()
    base_url = (settings.llm_fast_base_url or settings.llm_base_url or "").strip().rstrip("/")
    api_key = (settings.llm_fast_api_key or settings.llm_api_key or "").strip()
    model = (settings.llm_fast_model or settings.llm_model or "").strip()
    if not base_url or not api_key or not model:
        return None

    mem_block = "\n".join(f"- {m}" for m in memories[:4]) if memories else "(无)"
    hint = (trigger.llm_prompt_hint or "").replace("{years}", str(years or 1))
    prompt = (
        f"你是用户的私人助理 {assistant_name}。现在要给用户 {user_name or '朋友'} 发一条「{trigger.name}」站内彩蛋祝福。\n"
        f"参考模板标题：{base_title}\n"
        f"参考模板正文：{base_body}\n"
        f"写作要求：{hint or '自然真诚、克制有温度、不浮夸不堆砌成语，55~120字。'}\n"
        f"用户近期关注（仅作氛围参考，切勿生硬背诵）：\n{mem_block}\n\n"
        '仅返回 JSON：{"title": "短标题(2~12字)", "body": "祝福正文"}'
    )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(18.0, connect=5.0), trust_env=False) as hc:
            resp = await hc.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.7,
                    "max_tokens": 240,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"]
            m = _JSON_FENCE_RE.search(raw)
            parsed = json.loads(m.group(1) if m else raw)
            if isinstance(parsed, dict):
                t = str(parsed.get("title") or base_title).strip()[:120]
                b = str(parsed.get("body") or "").strip()[:800]
                if b:
                    return t, b
    except Exception as exc:
        logger.debug("Proactive LLM rewrite fallback (%s)", exc)
    return None


async def _gather_user_light_memories(db: AsyncSession, user_id: uuid.UUID, limit: int = 4) -> list[str]:
    mem_rows = (
        await db.execute(
            select(MemoryEntry)
            .where(MemoryEntry.user_id == user_id)
            .order_by(MemoryEntry.is_pinned.desc(), desc(MemoryEntry.updated_at))
            .limit(limit)
        )
    ).scalars().all()
    return [f"{r.title}: {r.content[:100]}" if r.title else r.content[:100] for r in mem_rows]


async def preview_trigger(
    db: AsyncSession,
    trigger: ProactiveTrigger,
    *,
    tier: str = "free",
    user: User | None = None,
    preferred_variant: str | None = None,
    allow_llm: bool = True,
) -> dict[str, Any]:
    """Dry-run preview of a trigger for a chosen tier without writing or sending anything."""
    eff_tier = (tier or "free").lower()
    user_name = (user.display_name if user else "朋友") or "朋友"
    assistant_name = (getattr(user, "assistant_name", None) if user else "Whitz") or "Whitz"
    rendered = render_template_variant(
        trigger,
        user_name=user_name,
        assistant_name=assistant_name,
        years=1 if trigger.trigger_type == "anniversary" else None,
        preferred_key=preferred_variant,
    )
    title, body = rendered["title"], rendered["body"]
    used_llm = False
    if allow_llm and is_tier_allowed(eff_tier, trigger.llm_min_tier or "plus"):
        memories = await _gather_user_light_memories(db, user.id) if user else []
        rewritten = await _rewrite_copy_with_fast_llm(
            trigger=trigger,
            base_title=title,
            base_body=body,
            user_name=user_name,
            assistant_name=assistant_name,
            memories=memories,
        )
        if rewritten is not None:
            title, body = rewritten
            used_llm = True

    will_image = bool(trigger.allow_image and is_tier_allowed(eff_tier, trigger.image_min_tier or "pro"))
    avatar_prompt, gen_prompt = proactive_images.build_prompt_pair(
        trigger, user_name=user_name, has_avatar=bool(trigger.avatar_blend_enabled)
    )
    return {
        "trigger_id": str(trigger.id),
        "tier": eff_tier,
        "variant_key": rendered["variant_key"],
        "title": title,
        "body": body,
        "used_llm": used_llm,
        "will_generate_image": will_image,
        "avatar_blend_enabled": bool(trigger.avatar_blend_enabled and will_image),
        "image_prompt": avatar_prompt if trigger.avatar_blend_enabled else gen_prompt,
        "theme": trigger.theme,
        "emoji": trigger.emoji,
        "badge_text": trigger.badge_text,
    }


async def evaluate_prefilter(
    db: AsyncSession,
    user: User,
    cfg: UserProactiveSetting,
    *,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Stage 1 zero-LLM prefilter for regular proactive check-ins."""
    if not cfg.enabled or cfg.frequency == "off" or int(cfg.daily_limit or 0) <= 0:
        return False, "disabled"

    cats = normalize_categories(getattr(cfg, "categories", None))
    if not cats.get("checkin", True):
        return False, "category_disabled"

    now = now_utc or datetime.now(timezone.utc)
    now_local = now.astimezone(_safe_tz(cfg.timezone))
    if is_in_quiet_hours(now_local, cfg.quiet_hours_start, cfg.quiet_hours_end):
        return False, "quiet_hours"

    if cfg.last_proactive_at is not None:
        last_aware = (
            cfg.last_proactive_at
            if cfg.last_proactive_at.tzinfo
            else cfg.last_proactive_at.replace(tzinfo=timezone.utc)
        )
        min_gap = timedelta(hours=max(1, int(cfg.min_interval_hours or 4)))
        if (now - last_aware) < min_gap:
            return False, "cooldown"

    day_start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    day_start_utc = day_start_local.astimezone(timezone.utc)
    sent_today = (
        await db.execute(
            select(func.count(ProactiveEvent.id)).where(
                ProactiveEvent.user_id == user.id,
                ProactiveEvent.status == "sent",
                ProactiveEvent.trigger_id.is_(None),
                ProactiveEvent.created_at >= day_start_utc,
            )
        )
    ).scalar_one()
    if int(sent_today or 0) >= int(cfg.daily_limit or 2):
        return False, "daily_limit"

    recent_cutoff = now - timedelta(minutes=30)
    recent_msg = (
        await db.execute(
            select(Message.id)
            .where(
                Message.role == "user",
                Message.created_at >= recent_cutoff,
                Message.conversation_id.in_(
                    select(cross_chat_memory.Conversation.id).where(
                        cross_chat_memory.Conversation.user_id == user.id
                    )
                ),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if recent_msg is not None:
        return False, "user_active_recently"

    return True, "eligible"


async def count_weekly_trigger_events(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    now_utc: datetime,
) -> int:
    cutoff = now_utc - timedelta(days=7)
    cnt = (
        await db.execute(
            select(func.count(ProactiveEvent.id)).where(
                ProactiveEvent.user_id == user_id,
                ProactiveEvent.trigger_id.is_not(None),
                ProactiveEvent.status == "sent",
                ProactiveEvent.created_at >= cutoff,
            )
        )
    ).scalar_one()
    return int(cnt or 0)


async def get_unread_summary(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    count = int(
        (
            await db.execute(
                select(func.count(ProactiveEvent.id)).where(
                    ProactiveEvent.user_id == user_id,
                    ProactiveEvent.status == "sent",
                    ProactiveEvent.opened_at.is_(None),
                )
            )
        ).scalar_one()
        or 0
    )
    latest = None
    if count > 0:
        row = (
            await db.execute(
                select(ProactiveEvent)
                .where(
                    ProactiveEvent.user_id == user_id,
                    ProactiveEvent.status == "sent",
                    ProactiveEvent.opened_at.is_(None),
                )
                .order_by(desc(ProactiveEvent.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if row is not None:
            latest = serialize_event(row)
    return {"count": count, "latest": latest}


async def publish_unread_update(db: AsyncSession, user_id: uuid.UUID) -> int:
    summary = await get_unread_summary(db, user_id)
    await realtime_bus.publish_user_event(
        user_id,
        "proactive.unread_updated",
        {"count": summary["count"], "latest": summary["latest"]},
    )
    return summary["count"]


async def mark_event_opened(db: AsyncSession, user_id: uuid.UUID, event_id: uuid.UUID) -> dict[str, Any] | None:
    row = (
        await db.execute(
            select(ProactiveEvent).where(ProactiveEvent.id == event_id, ProactiveEvent.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    if row.opened_at is None:
        row.opened_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(row)
    unread = await publish_unread_update(db, user_id)
    return {"event": serialize_event(row), "unread_count": unread}


async def mark_all_events_read(db: AsyncSession, user_id: uuid.UUID) -> int:
    now = datetime.now(timezone.utc)
    res = await db.execute(
        update(ProactiveEvent)
        .where(
            ProactiveEvent.user_id == user_id,
            ProactiveEvent.status == "sent",
            ProactiveEvent.opened_at.is_(None),
        )
        .values(opened_at=now)
    )
    await db.commit()
    await realtime_bus.publish_user_event(user_id, "proactive.unread_updated", {"count": 0, "latest": None})
    return int(res.rowcount or 0)


async def opt_out_from_event(
    db: AsyncSession,
    user: User,
    event_id: uuid.UUID,
) -> dict[str, Any] | None:
    row = (
        await db.execute(
            select(ProactiveEvent).where(ProactiveEvent.id == event_id, ProactiveEvent.user_id == user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    now = datetime.now(timezone.utc)
    if row.opted_out_at is None:
        row.opted_out_at = now
    if row.opened_at is None:
        row.opened_at = now
    category = row.topic if row.topic in VALID_CATEGORIES else "festival"
    cfg = await get_or_create_settings(db, user)
    cats = normalize_categories(getattr(cfg, "categories", None))
    cats[category] = False
    cfg.categories = cats
    await db.commit()
    await db.refresh(cfg)
    await publish_unread_update(db, user.id)
    return {"category": category, "settings": serialize_settings(cfg)}


async def record_user_reply_attribution(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    *,
    now_utc: datetime | None = None,
) -> bool:
    """Attribute a user message in Main Chat to the latest unreplied proactive message within 24h."""
    now = now_utc or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)
    row = (
        await db.execute(
            select(ProactiveEvent)
            .where(
                ProactiveEvent.user_id == user_id,
                ProactiveEvent.conversation_id == conversation_id,
                ProactiveEvent.status == "sent",
                ProactiveEvent.replied_at.is_(None),
                ProactiveEvent.created_at >= cutoff,
            )
            .order_by(desc(ProactiveEvent.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    row.replied_at = now
    if row.opened_at is None:
        row.opened_at = now
    await db.commit()
    return True


async def _user_matches_trigger_audience(user: User, trigger: ProactiveTrigger, tier: str) -> bool:
    target_tiers = [str(t).lower() for t in (trigger.target_tiers or ["free", "plus", "pro"])]
    if tier not in target_tiers:
        return False
    if trigger.target_user_ids:
        allowed = {str(x) for x in trigger.target_user_ids}
        if str(user.id) not in allowed:
            return False
    return True


async def _latest_user_message_at(db: AsyncSession, user_id: uuid.UUID) -> datetime | None:
    return (
        await db.execute(
            select(func.max(Message.created_at)).where(
                Message.role == "user",
                Message.conversation_id.in_(
                    select(cross_chat_memory.Conversation.id).where(
                        cross_chat_memory.Conversation.user_id == user_id
                    )
                ),
            )
        )
    ).scalar_one_or_none()


async def select_trigger_for_user_tick(
    db: AsyncSession,
    user: User,
    user_cfg: UserProactiveSetting,
    global_cfg: ProactiveGlobalConfig,
    enabled_triggers: list[ProactiveTrigger],
    *,
    now_utc: datetime | None = None,
) -> tuple[ProactiveTrigger, festival_calendar.CalendarMatch] | None:
    """Zero-LLM decision stage: select the single highest-priority eligible trigger for this user now."""
    if not global_cfg.enabled or not user_cfg.enabled:
        return None
    now = now_utc or datetime.now(timezone.utc)
    now_local = now.astimezone(_safe_tz(user_cfg.timezone or getattr(user, "timezone", None)))
    if is_in_quiet_hours(now_local, user_cfg.quiet_hours_start, user_cfg.quiet_hours_end):
        return None

    weekly_cap = min(
        max(0, int(global_cfg.default_weekly_limit if global_cfg.default_weekly_limit is not None else 2)),
        max(0, int(user_cfg.weekly_campaign_limit if user_cfg.weekly_campaign_limit is not None else 2)),
    )
    if weekly_cap <= 0:
        return None
    if await count_weekly_trigger_events(db, user.id, now_utc=now) >= weekly_cap:
        return None

    tier = membership.effective_tier(user, now)
    cats = normalize_categories(getattr(user_cfg, "categories", None))
    created_utc = user.created_at or now
    created_local_date = (
        created_utc.astimezone(_safe_tz(user_cfg.timezone or getattr(user, "timezone", None))).date()
        if created_utc.tzinfo
        else created_utc.date()
    )

    last_user_msg_at: datetime | None = None
    last_msg_loaded = False
    candidates: list[tuple[ProactiveTrigger, festival_calendar.CalendarMatch]] = []
    for tr in enabled_triggers:
        if not tr.enabled:
            continue
        if not cats.get(tr.category, True):
            continue
        if not await _user_matches_trigger_audience(user, tr, tier):
            continue
        if not festival_calendar.is_in_time_window(now_local, tr.send_window_start, tr.send_window_end):
            continue
        if tr.trigger_type == "reactivation" and not last_msg_loaded:
            last_user_msg_at = await _latest_user_message_at(db, user.id)
            last_msg_loaded = True
        hit = festival_calendar.match_trigger_on_date(
            tr,
            now_local.date(),
            user_birthday=getattr(user, "birthday", None),
            user_created_date=created_local_date,
            last_user_message_at=last_user_msg_at,
            now_utc=now,
        )
        if hit is not None:
            candidates.append((tr, hit))

    if not candidates:
        return None

    # Exclude already-sent idempotent pairs before priority picking so lower-priority un-sent ones can proceed
    tr_ids = [tr.id for tr, _ in candidates]
    existing_pairs = set(
        (
            await db.execute(
                select(ProactiveEvent.trigger_id, ProactiveEvent.period).where(
                    ProactiveEvent.user_id == user.id,
                    ProactiveEvent.trigger_id.in_(tr_ids),
                    ProactiveEvent.period.is_not(None),
                )
            )
        ).all()
    )
    remaining = [(tr, hit) for tr, hit in candidates if (tr.id, hit.period) not in existing_pairs]
    picked = festival_calendar.pick_highest_priority(remaining)
    return picked  # type: ignore[return-value]


async def deliver_trigger_to_user(
    db: AsyncSession,
    user: User,
    trigger: ProactiveTrigger,
    *,
    period: str,
    years: int | None = None,
    force: bool = False,
    include_image: bool = True,
    allow_llm: bool = True,
    tier_override: str | None = None,
    preferred_variant: str | None = None,
    avatar_reader: Any | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Generate copy (+ optional avatar-fused image for Pro), persist atomically, and deliver."""
    now = now_utc or datetime.now(timezone.utc)
    global_cfg = await get_global_config(db, use_cache=not force)
    if not force and not global_cfg.enabled:
        return {"sent": False, "reason": "global_kill_switch"}

    user_cfg = await get_or_create_settings(db, user)
    if not force and not user_cfg.enabled:
        return {"sent": False, "reason": "user_disabled"}

    eff_period = f"test:{uuid.uuid4().hex[:10]}" if force else period
    if not force:
        dup = (
            await db.execute(
                select(ProactiveEvent.id).where(
                    ProactiveEvent.user_id == user.id,
                    ProactiveEvent.trigger_id == trigger.id,
                    ProactiveEvent.period == eff_period,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            return {"sent": False, "reason": "duplicate"}

    tier = (tier_override or membership.effective_tier(user, now)).lower()
    user_name = user.display_name or "朋友"
    assistant_name = getattr(user, "assistant_name", None) or "Whitz"
    rendered = render_template_variant(
        trigger,
        user_name=user_name,
        assistant_name=assistant_name,
        years=years,
        preferred_key=preferred_variant,
    )
    title, body = rendered["title"], rendered["body"]
    variant_key = rendered["variant_key"]

    if allow_llm and is_tier_allowed(tier, trigger.llm_min_tier or "plus"):
        memories = await _gather_user_light_memories(db, user.id)
        rewritten = await _rewrite_copy_with_fast_llm(
            trigger=trigger,
            base_title=title,
            base_body=body,
            user_name=user_name,
            assistant_name=assistant_name,
            memories=memories,
            years=years,
        )
        if rewritten is not None:
            title, body = rewritten

    main_conv = await cross_chat_memory.ensure_main_conversation(db, user)
    img_result = proactive_images.ProactiveImageResult()
    if include_image and trigger.allow_image and is_tier_allowed(tier, trigger.image_min_tier or "pro"):
        sem = _get_image_semaphore(global_cfg.max_images_per_tick)
        async with sem:
            img_result = await proactive_images.generate_proactive_card_image(
                db,
                user=user,
                conversation_id=main_conv.id,
                trigger=trigger,
                global_cfg=global_cfg,
                user_cfg=user_cfg,
                avatar_reader=avatar_reader,
                now_utc=now,
            )

    event_id = uuid.uuid4()
    msg_id = uuid.uuid4()
    theme = trigger.theme if trigger.theme in VALID_THEMES else "campaign_brand"
    card_meta: dict[str, Any] = {
        "event_id": str(event_id),
        "trigger_id": str(trigger.id),
        "slug": trigger.slug,
        "category": trigger.category,
        "theme": theme,
        "emoji": trigger.emoji or "✨",
        "badge_text": trigger.badge_text or "专属彩蛋",
        "title": title,
        "period": eff_period,
        "avatar_blended": bool(img_result.avatar_blended),
        "is_test": bool(force),
    }
    tool_payload: dict[str, Any] = {
        "proactive": True,
        "proactive_topic": trigger.category,
        "proactive_card": card_meta,
    }
    if img_result.image_item is not None:
        tool_payload["generated_images"] = [img_result.image_item]

    msg = Message(
        id=msg_id,
        conversation_id=main_conv.id,
        role="assistant",
        content=body,
        tool_payload=tool_payload,
        status="completed",
        created_at=now,
    )
    ev = ProactiveEvent(
        id=event_id,
        user_id=user.id,
        trigger_id=trigger.id,
        conversation_id=main_conv.id,
        message_id=msg_id,
        image_file_id=img_result.file_id,
        period=eff_period,
        topic=trigger.category,
        tier=tier,
        variant_key=variant_key,
        status="sent",
        summary=f"{title}：{body}"[:280],
        avatar_blended=bool(img_result.avatar_blended),
        degraded_reason=img_result.degraded_reason,
        cost_currency=img_result.cost_currency,
        cost_amount=float(img_result.cost_amount or 0.0),
    )
    db.add(msg)
    db.add(ev)
    if img_result.file_id is not None:
        await db.execute(
            update(ConversationFile)
            .where(ConversationFile.id == img_result.file_id)
            .values(message_id=msg_id)
        )
    user_cfg.last_proactive_at = now
    main_conv.last_message_at = now
    if not force:
        trigger.last_dispatched_at = now
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"sent": False, "reason": "duplicate"}

    # Real-time sync push (fixes previous `realtime_bus.publish` AttributeError)
    await realtime_bus.publish_user_event(
        user.id,
        "proactive.message",
        {
            "event_id": str(event_id),
            "conversation_id": str(main_conv.id),
            "message_id": str(msg_id),
            "topic": trigger.category,
            "theme": theme,
            "emoji": trigger.emoji or "✨",
            "title": title,
            "summary": f"{trigger.emoji or '✨'} {title}：{body}"[:140],
        },
    )
    unread_count = await publish_unread_update(db, user.id)

    selected_ids = set(str(x) for x in (user_cfg.push_channel_ids or []))
    push_results = await push_provider.dispatch_proactive_push(
        db,
        user,
        title=f"{trigger.emoji or '✨'} {title}",
        body=body,
        data={"event_id": str(event_id), "conversation_id": str(main_conv.id), "category": trigger.category},
        selected_channel_ids=selected_ids or None,
    )

    return {
        "sent": True,
        "event_id": str(event_id),
        "conversation_id": str(main_conv.id),
        "message_id": str(msg_id),
        "topic": trigger.category,
        "title": title,
        "message": body,
        "tier": tier,
        "variant_key": variant_key,
        "image_file_id": str(img_result.file_id) if img_result.file_id else None,
        "avatar_blended": bool(img_result.avatar_blended),
        "degraded_reason": img_result.degraded_reason,
        "cost_amount": float(img_result.cost_amount or 0.0),
        "cost_currency": img_result.cost_currency,
        "unread_count": unread_count,
        "push_results": push_results,
    }


async def _draft_proactive_with_llm(
    *,
    assistant_name: str,
    now_local_str: str,
    topics: list[str],
    todos: list[str],
    memories: list[str],
    force: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    base_url = (settings.llm_fast_base_url or settings.llm_base_url or "").strip().rstrip("/")
    api_key = (settings.llm_fast_api_key or settings.llm_api_key or "").strip()
    model = (settings.llm_fast_model or settings.llm_model or "").strip()

    fallback_msg = (
        f"嗨！现在是 {now_local_str}。"
        + (
            f"你目前还有待办「{todos[0]}」，需要我帮你拆解或推进一下吗？"
            if todos
            else "今天过得怎么样？有什么我可以提前帮你准备或整理的事情吗？"
        )
    )
    if not base_url or not api_key or not model:
        return {
            "should_send": True if force else False,
            "topic": "todo_reminder" if todos else "checkin",
            "message": fallback_msg,
        }

    prompt = (
        f"你是用户的私人助理 {assistant_name}。现在是 {now_local_str}。\n"
        f"允许的主动话题：{', '.join(topics or ['checkin'])}\n"
        f"用户未完成待办：\n{chr(10).join('- ' + t for t in todos[:5]) or '(无)'}\n"
        f"用户核心背景与近期关注：\n{chr(10).join('- ' + m for m in memories[:5]) or '(无)'}\n\n"
        "请判断此刻是否适合给用户发一条自然、克制、有温度且简短（50~140字）的主动消息。\n"
        + ("（本次为手动测试触发，请务必将 should_send 设为 true）\n" if force else "")
        + '仅返回 JSON：{"should_send": true|false, "topic": "checkin"|"todo_reminder"|"feed_digest"|"care_followup", "message": "消息正文"}'
    )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=5.0), trust_env=False) as hc:
            resp = await hc.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.6,
                    "max_tokens": 260,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"]
            m = _JSON_FENCE_RE.search(raw)
            parsed = json.loads(m.group(1) if m else raw)
            if isinstance(parsed, dict) and str(parsed.get("message") or "").strip():
                return {
                    "should_send": True if force else bool(parsed.get("should_send")),
                    "topic": str(parsed.get("topic") or "checkin"),
                    "message": str(parsed.get("message")).strip()[:600],
                }
    except Exception as exc:
        logger.debug("Proactive LLM draft fallback (%s)", exc)

    return {
        "should_send": True if force else False,
        "topic": "todo_reminder" if todos else "checkin",
        "message": fallback_msg,
    }


async def generate_and_deliver_proactive_message(
    db: AsyncSession,
    user: User,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Legacy everyday check-in generator (now fixed to use tool_payload & publish_user_event)."""
    global_cfg = await get_global_config(db, use_cache=not force)
    if not force and not global_cfg.enabled:
        return {"sent": False, "reason": "global_kill_switch"}

    cfg = await get_or_create_settings(db, user)
    if not force:
        ok, reason = await evaluate_prefilter(db, user, cfg)
        if not ok:
            return {"sent": False, "reason": reason}

    todos_rows = (
        await db.execute(
            select(UserNote)
            .where(UserNote.user_id == user.id, UserNote.kind == "todo", UserNote.status == "open")
            .order_by(UserNote.priority.asc(), desc(UserNote.updated_at))
            .limit(5)
        )
    ).scalars().all()
    todos = [
        f"{r.title}" + (f"（截止 {r.due_at.strftime('%m-%d %H:%M')}）" if r.due_at else "")
        for r in todos_rows
    ]
    memories = await _gather_user_light_memories(db, user.id, limit=5)

    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(_safe_tz(cfg.timezone))
    draft = await _draft_proactive_with_llm(
        assistant_name=getattr(user, "assistant_name", None) or "Whitz",
        now_local_str=now_local.strftime("%Y-%m-%d %H:%M"),
        topics=list(cfg.topics or ["checkin"]),
        todos=todos,
        memories=memories,
        force=force,
    )
    if not draft.get("should_send"):
        return {"sent": False, "reason": "llm_decided_skip"}

    main_conv = await cross_chat_memory.ensure_main_conversation(db, user)
    msg_content = str(draft["message"]).strip()
    topic = str(draft.get("topic") or "checkin")
    if topic not in VALID_TOPICS:
        topic = "checkin"

    msg_id = uuid.uuid4()
    ev_id = uuid.uuid4()
    msg = Message(
        id=msg_id,
        conversation_id=main_conv.id,
        role="assistant",
        content=msg_content,
        tool_payload={"proactive": True, "proactive_topic": topic},
        status="completed",
        created_at=now_utc,
    )
    ev = ProactiveEvent(
        id=ev_id,
        user_id=user.id,
        conversation_id=main_conv.id,
        message_id=msg_id,
        topic=topic,
        tier=membership.effective_tier(user, now_utc),
        status="sent",
        summary=msg_content[:280],
    )
    cfg.last_proactive_at = now_utc
    main_conv.last_message_at = now_utc
    db.add(msg)
    db.add(ev)
    await db.commit()

    await realtime_bus.publish_user_event(
        user.id,
        "proactive.message",
        {
            "event_id": str(ev_id),
            "conversation_id": str(main_conv.id),
            "message_id": str(msg_id),
            "topic": topic,
            "summary": msg_content[:140],
        },
    )
    await publish_unread_update(db, user.id)

    selected_ids = set(str(x) for x in (cfg.push_channel_ids or []))
    push_results = await push_provider.dispatch_proactive_push(
        db,
        user,
        title=f"{getattr(user, 'assistant_name', None) or 'Whitz'} 主动消息",
        body=msg_content,
        data={"event_id": str(ev_id), "conversation_id": str(main_conv.id), "category": "checkin"},
        selected_channel_ids=selected_ids or None,
    )

    return {
        "sent": True,
        "event_id": str(ev_id),
        "conversation_id": str(main_conv.id),
        "message_id": str(msg_id),
        "topic": topic,
        "message": msg_content,
        "push_results": push_results,
    }


async def run_proactive_tick(db: AsyncSession, *, now_utc: datetime | None = None) -> dict[str, int]:
    """Process one scheduler tick for all active users (festival/milestone triggers + check-ins)."""
    now = now_utc or datetime.now(timezone.utc)
    global_cfg = await get_global_config(db, use_cache=False)
    if not global_cfg.enabled:
        return {"triggers_sent": 0, "checkins_sent": 0, "skipped_global": 1}

    enabled_triggers = list(
        (
            await db.execute(
                select(ProactiveTrigger)
                .where(ProactiveTrigger.enabled.is_(True))
                .order_by(ProactiveTrigger.priority.desc())
            )
        )
        .scalars()
        .all()
    )

    users = list((await db.execute(select(User).where(User.is_active.is_(True)).limit(200))).scalars().all())
    triggers_sent = 0
    checkins_sent = 0
    for user in users:
        try:
            user_cfg = await get_or_create_settings(db, user)
            if not user_cfg.enabled:
                continue
            picked = await select_trigger_for_user_tick(
                db, user, user_cfg, global_cfg, enabled_triggers, now_utc=now
            )
            if picked is not None:
                tr, hit = picked
                res = await deliver_trigger_to_user(
                    db,
                    user,
                    tr,
                    period=hit.period,
                    years=hit.years,
                    now_utc=now,
                )
                if res.get("sent"):
                    triggers_sent += 1
                    continue

            if user_cfg.frequency != "off":
                res = await generate_and_deliver_proactive_message(db, user, force=False)
                if res.get("sent"):
                    checkins_sent += 1
        except Exception as exc:
            logger.debug("Proactive tick skipped for user %s: %s", user.id, exc)
    return {"triggers_sent": triggers_sent, "checkins_sent": checkins_sent, "skipped_global": 0}


async def _proactive_loop() -> None:
    await asyncio.sleep(30)
    while True:
        try:
            async with SessionLocal() as db:
                await run_proactive_tick(db)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.warning("Proactive scheduler loop error: %s", exc)
        await asyncio.sleep(_TICK_INTERVAL_SECONDS)


def start_proactive_scheduler() -> None:
    global _PROACTIVE_TASK
    if _PROACTIVE_TASK is None or _PROACTIVE_TASK.done():
        _PROACTIVE_TASK = asyncio.create_task(_proactive_loop(), name="whitz-proactive-scheduler")


async def stop_proactive_scheduler() -> None:
    global _PROACTIVE_TASK
    if _PROACTIVE_TASK is not None and not _PROACTIVE_TASK.done():
        _PROACTIVE_TASK.cancel()
        try:
            await _PROACTIVE_TASK
        except asyncio.CancelledError:
            pass
    _PROACTIVE_TASK = None
