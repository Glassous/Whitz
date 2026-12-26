"""Shared send guard and a transactional, per-channel notification outbox."""
from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db.models import (
    InteractiveAction, Message, ProactiveEvent, ProactiveGlobalConfig, ProactiveJob,
    ProactiveUserState, User, UserNotificationChannel, UserProactiveSetting,
)
from app.services import mcp_notify, realtime_bus
from app.services.proactive_policy import active_topics, in_shadow, next_allowed

logger = logging.getLogger("whitz.proactive")


async def busy(db, conv):
    if conv.active_run_id or conv.pending_control:
        return True
    return bool(await db.scalar(select(InteractiveAction.id).where(
        InteractiveAction.conversation_id == conv.id, InteractiveAction.status.in_(["queued", "running"])
    ).limit(1)))


async def lock_send(db, user, cfg, conv, last_at, version=None):
    """Lock in chat → preferences → scheduler order. No network requests past this point."""
    await db.refresh(conv, with_for_update=True)
    if conv.last_message_at != last_at or await busy(db, conv):
        return "conversation_changed"
    await db.refresh(cfg, with_for_update=True)
    if version is not None:
        current = await db.scalar(select(ProactiveUserState.version).where(
            ProactiveUserState.user_id == user.id).with_for_update())
        if current != version:
            return "stale_review"
    await db.refresh(user)
    if not user.is_active or not await db.scalar(select(ProactiveGlobalConfig.enabled).where(
            ProactiveGlobalConfig.id == 1)):
        return "disabled"
    return None


async def enqueue(db, cfg, event, now):
    await db.flush()
    if event.is_test:
        return
    stmt = select(UserNotificationChannel.id).where(
        UserNotificationChannel.user_id == event.user_id, UserNotificationChannel.enabled.is_(True))
    if cfg.push_channel_ids:
        ids = []
        for value in cfg.push_channel_ids:
            try:
                ids.append(uuid.UUID(str(value)))
            except ValueError:
                continue
        stmt = stmt.where(UserNotificationChannel.id.in_(ids))
    for channel_id in await db.scalars(stmt.order_by(UserNotificationChannel.id).limit(5)):
        db.add(ProactiveJob(
            user_id=event.user_id, kind="push", job_key=f"push:{event.id}:{channel_id}",
            event_id=event.id, channel_id=channel_id, source_id=event.message_id, due_at=now,
            expires_at=now + timedelta(hours=2),
        ))


async def publish(db, event, extra=None):
    from app.services.proactive_service import publish_unread_update

    try:
        await realtime_bus.publish_user_event(event.user_id, "proactive.message", {
            "event_id": str(event.id), "conversation_id": str(event.conversation_id),
            "message_id": str(event.message_id), "topic": event.topic, "summary": event.summary[:140],
            **(extra or {}),
        })
        return await publish_unread_update(db, event.user_id)
    except Exception:
        logger.warning("proactive realtime sync failed for %s", event.id)
        return None


async def flush_push(db, now, *, event_id=None, limit=50):
    from app.services.proactive_service import _safe_tz

    results = []
    for _ in range(limit):
        stmt = select(ProactiveJob).where(
            ProactiveJob.kind == "push", ProactiveJob.status == "pending",
            ProactiveJob.due_at <= now, ProactiveJob.expires_at > now)
        if event_id:
            stmt = stmt.where(ProactiveJob.event_id == event_id)
        job = await db.scalar(stmt.order_by(ProactiveJob.due_at).limit(1).with_for_update(skip_locked=True)
                              .execution_options(populate_existing=True))
        if not job:
            break
        cfg = await db.get(UserProactiveSetting, job.user_id, populate_existing=True)
        user = await db.get(User, job.user_id, populate_existing=True)
        channel = await db.get(UserNotificationChannel, job.channel_id, populate_existing=True)
        event = await db.get(ProactiveEvent, job.event_id, populate_existing=True)
        msg = await db.get(Message, job.source_id, populate_existing=True)
        enabled = await db.scalar(select(ProactiveGlobalConfig.enabled).where(ProactiveGlobalConfig.id == 1))
        if (not enabled or in_shadow(job.user_id) or not cfg or not cfg.enabled or not user or not user.is_active or not channel
                or channel.user_id != user.id or not channel.enabled or not event or not msg
                or event.user_id != user.id or event.message_id != msg.id or event.opted_out_at
                or event.is_test or event.status != "sent" or event.opened_at or event.replied_at
                or (cfg.push_channel_ids and str(channel.id) not in cfg.push_channel_ids)
                or (event.trigger_id and not cfg.categories.get(event.topic, True))
                or (not event.trigger_id and event.topic not in active_topics(cfg))
                or next_allowed(now, _safe_tz(cfg.timezone), cfg.quiet_hours_start, cfg.quiet_hours_end) > now):
            job.status = "cancelled"
            await db.commit()
            continue
        # These transports have no idempotency contract. If interrupted after a request
        # starts, leave an unknown receipt instead of blindly issuing a second request.
        job.status = "unconfirmed"
        job.attempts += 1
        await db.commit()
        card = (msg.tool_payload or {}).get("proactive_card") or {}
        title = card.get("title") or f"{user.assistant_name or 'Whitz'} 主动消息"
        try:
            ok, detail = await mcp_notify.deliver_to_channel(channel, user=user, title=title, body=msg.content)
        except Exception:
            ok, detail = False, "unknown"
        if ok:
            job.status = "done"
        elif detail.startswith("HTTP 429:") and job.attempts < 3:
            job.status = "pending"
            job.due_at = now + timedelta(minutes=2 ** job.attempts)
        elif detail.startswith("HTTP 4"):
            job.status = "rejected"
        await db.commit()
        results.append({"provider": "channel", "channel": channel.name, "ok": ok, "detail": job.status})
    return results
