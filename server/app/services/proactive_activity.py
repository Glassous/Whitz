"""Real interaction evidence and durable wakeups for the proactive scheduler."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Conversation, Message, ProactiveEvent, ProactiveFollowup, ProactiveJob,
    ProactiveGlobalConfig, ProactiveUserState, UserProactiveSetting,
)
from app.services.proactive_policy import Rhythm, Signal, active_topics, in_shadow, replay


async def wake(db: AsyncSession, user_id: uuid.UUID, at: datetime, *, review: bool = False, calendar: bool = False) -> None:
    """Invalidate in-flight work in the caller's transaction. Never commit a chat here."""
    state = ProactiveUserState
    values = dict(due_at=func.least(state.due_at, at), lease_until=None, version=state.version + 1)
    if calendar or review:
        values["calendar_at"] = at
    if review:
        values["review_at"] = at
        values["skipped"] = 0
    await db.execute(insert(state).values(user_id=user_id, due_at=at, review_at=at if review else None)
                     .on_conflict_do_update(index_elements=[state.user_id], set_=values))


async def invalidate_calendar(db: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    state = ProactiveUserState
    await db.execute(update(state).values(calendar_at=now, due_at=func.least(state.due_at, now),
                                         lease_until=None, version=state.version + 1))


async def clear_topics(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(update(ProactiveFollowup).where(
        ProactiveFollowup.user_id == user_id, ProactiveFollowup.status == "pending"
    ).values(reason="", status="cancelled", version=ProactiveFollowup.version + 1))
    await db.execute(update(ProactiveJob).where(
        ProactiveJob.user_id == user_id, ProactiveJob.kind == "extract", ProactiveJob.status == "pending"
    ).values(status="cancelled"))


async def on_turn(db: AsyncSession, conv: Conversation, msg: Message, assistant: Message) -> None:
    if (msg.tool_payload or {}).get("scheduled_task") is not None:
        return
    now = msg.created_at
    await wake(db, conv.user_id, now + timedelta(minutes=2), review=True)
    if conv.kind != "main":
        return
    cfg = await db.get(UserProactiveSetting, conv.user_id)
    if cfg and not active_topics(cfg):
        return

    # A new topic counts towards general activity, not evidence of a reply.
    references = set()
    for item in (msg.tool_payload or {}).get("quotes", []):
        try:
            references.add(uuid.UUID(str(item["message_id"])))
        except (KeyError, TypeError, ValueError):
            continue
    if references:
        await db.execute(update(ProactiveEvent).where(
            ProactiveEvent.user_id == conv.user_id, ProactiveEvent.conversation_id == conv.id,
            ProactiveEvent.message_id.in_(references), ProactiveEvent.is_test.is_(False),
            ProactiveEvent.replied_at.is_(None),
        ).values(feedback="positive", feedback_at=now, replied_at=now,
                 opened_at=func.coalesce(ProactiveEvent.opened_at, now)))
    if conv.memory_excluded or in_shadow(conv.user_id) or (cfg and "care_followup" not in (cfg.topics or [])):
        return
    if await db.scalar(select(ProactiveGlobalConfig.enabled).where(ProactiveGlobalConfig.id == 1)) is False:
        return
    await db.execute(insert(ProactiveJob).values(
        user_id=conv.user_id, kind="extract", job_key=f"turn:{msg.id}",
        source_id=msg.id, assistant_id=assistant.id,
        due_at=now + timedelta(minutes=2), expires_at=now + timedelta(days=2),
    ).on_conflict_do_nothing())


async def turn_finished(db, conv, assistant):
    """Wake only jobs from real turns. Completed turns still coalesce for up to two minutes."""
    if conv.kind != "main":
        return
    due = await db.scalar(select(ProactiveJob.due_at).where(
        ProactiveJob.kind == "extract",
        ProactiveJob.assistant_id == assistant.id, ProactiveJob.user_id == conv.user_id,
        ProactiveJob.status == "pending").limit(1))
    if due:
        await wake(db, conv.user_id, max(due, datetime.now(timezone.utc)))


async def on_reaction(db, user_id, message_id, reaction: str | None) -> None:
    now = datetime.now(timezone.utc)
    feedback = ("negative" if reaction == "dislike" else "positive") if reaction else None
    event = await db.scalar(select(ProactiveEvent).where(
        ProactiveEvent.user_id == user_id, ProactiveEvent.message_id == message_id,
        ProactiveEvent.is_test.is_(False)))
    if event is None:
        return
    if event.replied_at and not reaction:
        feedback = "positive"
    if event.feedback != feedback:
        await wake(db, user_id, now, review=True)
        event.feedback = feedback
        event.feedback_at = now if feedback else None


def human_filter(user_id):
    # Forked histories preserve original timestamps. New turns inside a fork count normally.
    return and_(
        Conversation.user_id == user_id, Message.role == "user", Message.status == "completed",
        Message.tool_payload["scheduled_task"].astext.is_(None),
        or_(and_(Conversation.forked_from_message_id.is_(None), Conversation.forked_from_conversation_id.is_(None)),
            Message.created_at >= Conversation.created_at),
    )


async def rhythm_for(db: AsyncSession, user_id: uuid.UUID, now: datetime, tz) -> Rhythm:
    # Anchor the training window at the last main interaction. Moving it forward
    # every midnight would silently forget a penalty or change T during absence.
    latest = await db.scalar(select(func.max(Message.created_at))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(human_filter(user_id), Conversation.kind == "main", Message.created_at <= now))
    since = (latest or now) - timedelta(weeks=8)
    rows = await db.execute(select(Message.created_at, Conversation.kind, Conversation.id)
                            .join(Conversation, Conversation.id == Message.conversation_id)
                            .where(human_filter(user_id), Message.created_at >= since,
                                   Message.created_at <= now,
                                   or_(Conversation.kind == "main", Message.created_at >= now - timedelta(weeks=8)))
                            .order_by(Message.created_at))
    signals = [Signal(at, kind, str(chat)) for at, kind, chat in rows]
    main_times = [s.at for s in signals if s.kind == "main"]
    events = await db.scalars(select(ProactiveEvent).join(Message, Message.id == ProactiveEvent.message_id)
                              .where(ProactiveEvent.user_id == user_id, ProactiveEvent.is_test.is_(False),
                                     ProactiveEvent.created_at >= since,
                                     ProactiveEvent.status == "sent").execution_options(populate_existing=True))
    for event in events:
        if event.feedback_at and event.feedback in {"positive", "negative"}:
            signals.append(Signal(event.feedback_at, "positive" if event.feedback == "positive" else "missed"))
        elif event.observe_until and event.observe_until <= now and not event.replied_at:
            # Ambiguous topic changes are not a negative signal.
            if not any(event.created_at < t <= event.observe_until for t in main_times):
                signals.append(Signal(event.observe_until, "missed"))
    return replay(signals, now, tz)
