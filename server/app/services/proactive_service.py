"""Lightweight 2C4G-safe Proactivity Engine for Whitz Personal Agent.

Architecture:
- Single asyncio background loop inside `server` waking every 15 minutes.
- Stage 1 (Zero-LLM Pre-filter): Pure SQL & clock check (enabled, frequency != off,
  quiet hours, daily quota, cooldown interval, recent chat activity). 99% of ticks
  short-circuit with 0 LLM tokens and <1ms CPU.
- Stage 2 (Lightweight Fast-LLM Decision): Collects upcoming open todos + core
  memories + quiet duration, asks fast LLM `{should_send, topic, message}`.
- Delivery: Writes an assistant message into the user's Main Conversation, pushes
  `proactive.message` over `realtime_bus`, and optionally forwards to enabled
  zero-OAuth external notification channels (Bark / Feishu / DingTalk / WeCom / Webhook / Email).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    MemoryEntry,
    Message,
    ProactiveEvent,
    User,
    UserNote,
    UserNotificationChannel,
    UserProactiveSetting,
)
from app.db.session import SessionLocal
from app.services import cross_chat_memory, mcp_notify, realtime_bus

logger = logging.getLogger("whitz.proactive")

FREQUENCY_PRESETS: dict[str, dict[str, int]] = {
    "off": {"daily_limit": 0, "min_interval_hours": 24},
    "low": {"daily_limit": 1, "min_interval_hours": 10},
    "medium": {"daily_limit": 2, "min_interval_hours": 4},
    "high": {"daily_limit": 4, "min_interval_hours": 2},
}
VALID_TOPICS = frozenset({"checkin", "todo_reminder", "feed_digest", "care_followup"})
_PROACTIVE_TASK: asyncio.Task[Any] | None = None
_TICK_INTERVAL_SECONDS = 900  # 15 minutes
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def _parse_hhmm(raw: str, fallback: tuple[int, int]) -> tuple[int, int]:
    try:
        parts = (raw or "").strip().split(":")
        h, m = int(parts[0]), int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except Exception:
        pass
    return fallback


def is_in_quiet_hours(now_local: datetime, start_str: str, end_str: str) -> bool:
    """Return True if `now_local` falls inside [start, end), supporting overnight spans like 23:00-08:00."""
    sh, sm = _parse_hhmm(start_str, (23, 0))
    eh, em = _parse_hhmm(end_str, (8, 0))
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


def serialize_settings(row: UserProactiveSetting) -> dict[str, Any]:
    return {
        "enabled": bool(row.enabled),
        "frequency": row.frequency,
        "quiet_hours_start": row.quiet_hours_start,
        "quiet_hours_end": row.quiet_hours_end,
        "timezone": row.timezone,
        "daily_limit": int(row.daily_limit or 2),
        "min_interval_hours": int(row.min_interval_hours or 4),
        "topics": list(row.topics or []),
        "push_channel_ids": list(row.push_channel_ids or []),
        "last_proactive_at": row.last_proactive_at.isoformat() if row.last_proactive_at else None,
    }


async def get_or_create_settings(db: AsyncSession, user: User) -> UserProactiveSetting:
    row = (
        await db.execute(select(UserProactiveSetting).where(UserProactiveSetting.user_id == user.id))
    ).scalar_one_or_none()
    if row is None:
        row = UserProactiveSetting(
            user_id=user.id,
            enabled=True,
            frequency="medium",
            quiet_hours_start="23:00",
            quiet_hours_end="08:00",
            timezone="Asia/Shanghai",
            daily_limit=2,
            min_interval_hours=4,
            topics=["checkin", "todo_reminder", "feed_digest", "care_followup"],
            push_channel_ids=[],
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    return row


async def evaluate_prefilter(
    db: AsyncSession,
    user: User,
    cfg: UserProactiveSetting,
    *,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Stage 1 zero-LLM prefilter to prevent spam and protect 2C4G resources."""
    if not cfg.enabled or cfg.frequency == "off" or int(cfg.daily_limit or 0) <= 0:
        return False, "disabled"

    now = now_utc or datetime.now(timezone.utc)
    now_local = now.astimezone(_safe_tz(cfg.timezone))
    if is_in_quiet_hours(now_local, cfg.quiet_hours_start, cfg.quiet_hours_end):
        return False, "quiet_hours"

    # Cooldown since last proactive message
    if cfg.last_proactive_at is not None:
        last_aware = (
            cfg.last_proactive_at
            if cfg.last_proactive_at.tzinfo
            else cfg.last_proactive_at.replace(tzinfo=timezone.utc)
        )
        min_gap = timedelta(hours=max(1, int(cfg.min_interval_hours or 4)))
        if (now - last_aware) < min_gap:
            return False, "cooldown"

    # Daily quota check (local day start)
    day_start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    day_start_utc = day_start_local.astimezone(timezone.utc)
    sent_today = (
        await db.execute(
            select(func.count(ProactiveEvent.id)).where(
                ProactiveEvent.user_id == user.id,
                ProactiveEvent.status == "sent",
                ProactiveEvent.created_at >= day_start_utc,
            )
        )
    ).scalar_one()
    if int(sent_today or 0) >= int(cfg.daily_limit or 2):
        return False, "daily_limit"

    # Don't interrupt if user was actively chatting in the last 30 minutes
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
        + (f"你目前还有待办「{todos[0]}」，需要我帮你拆解或推进一下吗？" if todos else "今天过得怎么样？有什么我可以提前帮你准备或整理的事情吗？")
    )
    if not base_url or not api_key or not model:
        return {"should_send": True if force else False, "topic": "todo_reminder" if todos else "checkin", "message": fallback_msg}

    prompt = (
        f"你是用户的私人助理 {assistant_name}。现在是 {now_local_str}。\n"
        f"允许的主动话题：{', '.join(topics or ['checkin'])}\n"
        f"用户未完成待办：\n{chr(10).join('- ' + t for t in todos[:5]) or '(无)'}\n"
        f"用户核心背景与近期关注：\n{chr(10).join('- ' + m for m in memories[:5]) or '(无)'}\n\n"
        "请判断此刻是否适合给用户发一条自然、克制、有温度且简短（50~140字）的主动消息。\n"
        + ("（本次为手动测试触发，请务必将 should_send 设为 true）\n" if force else "")
        + "仅返回 JSON：{\"should_send\": true|false, \"topic\": \"checkin\"|\"todo_reminder\"|\"feed_digest\"|\"care_followup\", \"message\": \"消息正文\"}"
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
    cfg = await get_or_create_settings(db, user)
    if not force:
        ok, reason = await evaluate_prefilter(db, user, cfg)
        if not ok:
            return {"sent": False, "reason": reason}

    # Gather lightweight personal context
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

    mem_rows = (
        await db.execute(
            select(MemoryEntry)
            .where(MemoryEntry.user_id == user.id)
            .order_by(MemoryEntry.is_pinned.desc(), desc(MemoryEntry.updated_at))
            .limit(5)
        )
    ).scalars().all()
    memories = [f"{r.title}: {r.content[:120]}" if r.title else r.content[:120] for r in mem_rows]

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

    msg = Message(
        id=uuid.uuid4(),
        conversation_id=main_conv.id,
        role="assistant",
        content=msg_content,
        meta={"proactive": True, "proactive_topic": topic},
    )
    ev = ProactiveEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        conversation_id=main_conv.id,
        message_id=msg.id,
        topic=topic,
        status="sent",
        summary=msg_content[:280],
    )
    cfg.last_proactive_at = now_utc
    main_conv.last_message_at = now_utc
    db.add(msg)
    db.add(ev)
    await db.commit()

    # 1. Real-time in-app push
    await realtime_bus.publish(
        user.id,
        "proactive.message",
        {
            "conversation_id": str(main_conv.id),
            "message_id": str(msg.id),
            "topic": topic,
            "summary": msg_content[:140],
        },
    )

    # 2. Optional zero-OAuth external channel push
    push_results: list[dict[str, Any]] = []
    ch_stmt = select(UserNotificationChannel).where(
        UserNotificationChannel.user_id == user.id,
        UserNotificationChannel.enabled.is_(True),
    )
    channels = (await db.execute(ch_stmt)).scalars().all()
    selected_ids = set(str(x) for x in (cfg.push_channel_ids or []))
    for ch in channels[:5]:
        if selected_ids and str(ch.id) not in selected_ids:
            continue
        ok, detail = await mcp_notify.deliver_to_channel(
            ch,
            user=user,
            title=f"{getattr(user, 'assistant_name', None) or 'Whitz'} 主动消息",
            body=msg_content,
        )
        push_results.append({"channel": ch.name, "ok": ok, "detail": detail})

    return {
        "sent": True,
        "conversation_id": str(main_conv.id),
        "message_id": str(msg.id),
        "topic": topic,
        "message": msg_content,
        "push_results": push_results,
    }


async def _proactive_loop() -> None:
    await asyncio.sleep(30)
    while True:
        try:
            async with SessionLocal() as db:
                rows = (
                    await db.execute(
                        select(UserProactiveSetting)
                        .where(UserProactiveSetting.enabled.is_(True), UserProactiveSetting.frequency != "off")
                        .limit(50)
                    )
                ).scalars().all()
                for cfg in rows:
                    user = await db.get(User, cfg.user_id)
                    if user is None or not user.is_active:
                        continue
                    try:
                        await generate_and_deliver_proactive_message(db, user, force=False)
                    except Exception as exc:
                        logger.debug("Proactive tick skipped for user %s: %s", cfg.user_id, exc)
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
