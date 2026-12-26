"""Database-backed reviews. Only a committed delivery changes the contact cooldown."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.metrics import PROACTIVE_REVIEWS
from app.db.models import (
    Conversation, Message, ProactiveEvent, ProactiveFollowup, ProactiveJob, ProactiveTrigger,
    ProactiveUserState, User,
)
from app.services import cross_chat_memory, festival_calendar
from app.services import proactive_activity as activity
from app.services import proactive_delivery as delivery
from app.services import proactive_policy as policy
from app.services import proactive_service as service
from app.services import proactive_topics as topics

logger = logging.getLogger("whitz.proactive")
UTC = timezone.utc


def allowed_at(cfg, now):
    return policy.next_allowed(now, service._safe_tz(cfg.timezone), cfg.quiet_hours_start, cfg.quiet_hours_end)


def ordinary_review_at(cfg, target):
    """Do not bunch ordinary check-ins at the end of a quiet window."""
    allowed = allowed_at(cfg, target)
    if allowed == target:
        return target
    delayed = allowed + timedelta(minutes=random.randint(1, 60))
    # A user can opt into a very short window. Never jitter into quiet hours.
    return delayed if allowed_at(cfg, delayed) == delayed else allowed


def next_calendar_check(user, cfg, triggers, now, silent):
    """Check at local day boundaries and window openings, even for a dormant account."""
    tz = service._safe_tz(cfg.timezone)
    local = now.astimezone(tz)
    tomorrow = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    candidates = [tomorrow.astimezone(UTC)]
    if allowed_at(cfg, now) > now:
        candidates.append(allowed_at(cfg, now))
    cats = service.normalize_categories(cfg.categories)
    for trigger in triggers:
        if not cats.get(trigger.category) or (silent and not service.personal_moment(trigger)):
            continue
        if service.personal_moment(trigger) and not service.personal_hit(user, cfg, trigger, now):
            continue
        hour, minute = festival_calendar.parse_hhmm(trigger.send_window_start, (9, 0))
        start = local.replace(hour=hour, minute=minute, second=0, microsecond=0).astimezone(UTC)
        if start > now:
            candidates.append(start)
    return allowed_at(cfg, min(candidates))


def digest(data):
    return hashlib.sha256(json.dumps(data, default=str, sort_keys=True).encode()).hexdigest()


async def daily_guard(db, cfg, rhythm, now):
    if not policy.active_topics(cfg):
        return "disabled"
    if rhythm.silent:
        return "silent"
    if allowed_at(cfg, now) > now:
        return "quiet_hours"
    if rhythm.last_human and rhythm.last_human + timedelta(minutes=10) > now:
        return "recent_turn"
    gap = policy.MIN_GAP
    if policy.legacy_limits(cfg):
        gap = max(gap, timedelta(hours=cfg.min_interval_hours))
    if cfg.last_proactive_at and cfg.last_proactive_at + gap > now:
        return "cooldown"
    local = now.astimezone(service._safe_tz(cfg.timezone))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    start = now - timedelta(hours=24)
    sent = (await db.scalars(select(ProactiveEvent.created_at).where(
        ProactiveEvent.user_id == cfg.user_id, ProactiveEvent.status == "sent",
        ProactiveEvent.trigger_id.is_(None), ProactiveEvent.is_test.is_(False),
        ProactiveEvent.created_at >= min(start, midnight)))).all()
    if sum(t > start for t in sent) >= policy.MAX_ROLLING:
        return "rolling_limit"
    if policy.legacy_limits(cfg) and sum(t >= midnight for t in sent) >= cfg.daily_limit:
        return "legacy_limit"
    return None


def skip(reason, **extra):
    return {"sent": False, "reason": reason, **extra}


async def pending(db, uid, now):
    return await db.scalar(select(ProactiveFollowup).where(
        ProactiveFollowup.user_id == uid, ProactiveFollowup.status == "pending",
        ProactiveFollowup.earliest_at <= now, ProactiveFollowup.review_at <= now,
        ProactiveFollowup.expires_at > now)
        .order_by(ProactiveFollowup.expires_at, ProactiveFollowup.id).limit(1))


async def daily(db, user, *, force=False, now_utc=None, version=None, rhythm=None, previous_digest=None):
    now = now_utc or datetime.now(UTC)
    cfg = await service.get_or_create_settings(db, user)
    tz = service._safe_tz(cfg.timezone)
    rhythm = rhythm or await activity.rhythm_for(db, user.id, now, tz)
    options = policy.active_topics(cfg)
    if not (await service.get_global_config(db, use_cache=False)).enabled:
        return skip("global_disabled")
    if not force:
        reason = await daily_guard(db, cfg, rhythm, now)
        if reason:
            return skip(reason)
        if policy.in_shadow(user.id):
            return skip("shadow")
    else:
        options = list(cfg.topics or ["checkin"])
    conv = await cross_chat_memory.ensure_main_conversation(db, user)
    if await delivery.busy(db, conv):
        return skip("conversation_busy")
    last_at, pref_at = conv.last_message_at, cfg.updated_at
    item = None
    if not force and "care_followup" in options and not conv.memory_excluded:
        item = await pending(db, user.id, now)
    level = rhythm.strength(cfg.frequency)
    if item:
        options = ["care_followup"]
    elif not force:
        options = [t for t in options if t != "care_followup"]
        if level < 0.35 or cfg.frequency == "low":
            options = [t for t in options if t != "checkin"]
    if not force:
        waiting = (await db.scalars(select(ProactiveEvent.topic).where(
            ProactiveEvent.user_id == user.id, ProactiveEvent.observe_until > now,
            ProactiveEvent.feedback.is_(None), ProactiveEvent.is_test.is_(False)))).all()
        if not item:
            options = [t for t in options if t not in waiting]
            if not options:
                return skip("awaiting_reply" if waiting else "no_topic")
        elif await topics.unresolved_turn(db, user.id, item, now):
            return skip("pending_extraction")
    info = await topics.context(db, user, conv, now, options)
    if item and topics.already_scheduled(info["scheduled"], item.reason, item.earliest_at):
        await db.execute(update(ProactiveFollowup).where(
            ProactiveFollowup.id == item.id, ProactiveFollowup.version == item.version,
            ProactiveFollowup.status == "pending").values(
                status="scheduled", reason="", version=ProactiveFollowup.version + 1))
        return skip("scheduled")
    if not info["todos"]:
        options = [t for t in options if t != "todo_reminder"]
    # Do not invite a model to invent subscription updates without a source.
    if not info.get("feeds"):
        options = [t for t in options if t != "feed_digest"]
    if not options and not force:
        return skip("no_topic")
    item_version = (item.id, item.version) if item else None
    fingerprint = digest([info, options, item_version, cfg.frequency, now.astimezone(tz).date()])
    if not force and not item and fingerprint == previous_digest:
        return skip("unchanged", fingerprint=fingerprint)
    # Release read transaction and pool slot while waiting for the model.
    await db.commit()
    decision = await topics.decide(info, now.astimezone(tz), options, cfg.frequency, level, item, force)
    if force and (not decision or decision.decision != "send" or not decision.message.strip()):
        decision = topics.Decision(decision="send", topic="checkin", message="嗨，今天有什么想一起聊聊的吗？")
    feed_snapshot = await topics.cached_headlines(db, user.id) if "feed_digest" in options else []
    now = now_utc or datetime.now(UTC)
    reason = await delivery.lock_send(db, user, cfg, conv, last_at, version)
    if reason or cfg.updated_at != pref_at:
        return skip(reason or "preferences_changed")
    if not force:
        rhythm = await activity.rhythm_for(db, user.id, now, tz)
        reason = await daily_guard(db, cfg, rhythm, now)
        if reason:
            return skip(reason)
        if "checkin" in options and rhythm.strength(cfg.frequency) < 0.35:
            return skip("activity_changed")
    if item:
        item = await db.get(ProactiveFollowup, item.id, with_for_update=True, populate_existing=True)
        if (not item or item.status != "pending" or item.expires_at <= now or
                (item.id, item.version) != item_version or conv.memory_excluded):
            return skip("stale_topic")
    if not force and (not decision or decision.topic_id != (item.id if item else None)
                      or (decision.decision == "send" and
                          (decision.topic not in options or not decision.message.strip()))):
        if item:
            item.failures += 1
            item.version += 1
            item.review_at = now + timedelta(minutes=15 * item.failures)
            if item.failures >= 3 or item.review_at >= item.expires_at:
                topics.close(item, "failed")
        return skip("invalid_decision", fingerprint=fingerprint)
    if decision.decision != "send":
        later = now + timedelta(minutes=decision.recheck_after_minutes)
        if item:
            if decision.decision == "drop" or later >= item.expires_at:
                topics.close(item, "dropped")
            else:
                item.failures = 0
                item.review_at = later
                item.version += 1
        return skip(decision.decision, fingerprint=fingerprint if decision.decision == "drop" else None,
                    later=later if decision.decision == "defer" else None)
    body, topic = decision.message.strip(), decision.topic
    if force:
        topic = "checkin"
    if not force and any(s.strip() == body[:240] for _, _, s in info["previous"]):
        if item:
            topics.close(item, "duplicate")
        return skip("duplicate", fingerprint=fingerprint)
    # Only repeat the source queries used for this decision. Cached feed titles
    # are rechecked against the user's currently enabled subscriptions.
    if info != await topics.context(db, user, conv, now, options, feed_snapshot=feed_snapshot):
        return skip("source_changed")
    message_id, event_id = uuid.uuid4(), uuid.uuid4()
    key = f"follow:{item.id}" if item else f"daily:{fingerprint}"
    event = ProactiveEvent(
        id=event_id, user_id=user.id, conversation_id=conv.id, message_id=message_id,
        delivery_key=None if force else key, is_test=force, topic=topic, created_at=now,
        tier=service.membership.effective_tier(user, now), status="sent", summary=body[:280],
        observe_until=now + rhythm.observation() if decision.expects_reply and not force else None,
    )
    db.add(Message(id=message_id, conversation_id=conv.id, role="assistant", content=body,
                   status="completed", created_at=now, tool_payload={
                       "proactive": True, "proactive_topic": topic, "is_test": force, "event_id": str(event_id)}))
    db.add(event)
    conv.last_message_at = now
    if not force:
        cfg.last_proactive_at = now
    if item:
        topics.close(item, "sent")
    try:
        await delivery.enqueue(db, cfg, event, now)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if getattr(exc.orig, "sqlstate", None) != "23505":
            raise
        await db.refresh(cfg)
        return skip("duplicate")
    await delivery.publish(db, event)
    pushed = await delivery.flush_push(db, now, event_id=event_id)
    return dict(sent=True, event_id=str(event_id), message_id=str(message_id), conversation_id=str(conv.id),
                topic=topic, message=body, push_results=pushed)


async def claim(db, now, limit=50):
    state = ProactiveUserState
    rows = (await db.scalars(select(state).join(User, User.id == state.user_id).where(
        User.is_active.is_(True), state.due_at <= now,
        or_(state.lease_until.is_(None), state.lease_until <= now))
        .order_by(state.due_at, state.user_id).limit(limit).with_for_update(of=state, skip_locked=True)
        .execution_options(populate_existing=True))).all()
    claims = []
    for row in rows:
        row.version += 1
        row.lease_until = now + timedelta(minutes=5)
        claims.append((row.user_id, row.version))
    await db.commit()
    return claims


async def finish(db, uid, version, due, **values):
    changed = await db.execute(update(ProactiveUserState).where(
        ProactiveUserState.user_id == uid, ProactiveUserState.version == version
    ).values(due_at=due, lease_until=None, **values))
    if changed.rowcount:
        await db.commit()
    else:
        await db.rollback()


async def review(db, uid, version, clock):
    now = clock or datetime.now(UTC)
    state = await db.get(ProactiveUserState, uid)
    if not state or state.version != version:
        return "stale"
    user = await db.get(User, uid)
    cfg = await service.get_or_create_settings(db, user)
    if not user.is_active or not cfg.enabled:
        await finish(db, uid, version, now + timedelta(days=1))
        return "disabled"
    tz = service._safe_tz(cfg.timezone)
    review_at, calendar_at = state.review_at, state.calendar_at
    old, skips = state.rhythm, state.skipped
    conv = await db.scalar(select(Conversation).where(Conversation.user_id == uid, Conversation.kind == "main"))
    if conv and await delivery.busy(db, conv):
        await finish(db, uid, version, now + timedelta(minutes=5))
        return "busy"
    if policy.in_shadow(uid):
        rhythm = await activity.rhythm_for(db, uid, now, tz)
        reason = await daily_guard(db, cfg, rhythm, now)
        PROACTIVE_REVIEWS.labels(cfg.frequency, "shadow", reason or "eligible").inc()
        logger.info("proactive shadow reason=%s", reason or "eligible")
        await finish(db, uid, version, now + timedelta(hours=3))
        return "shadow"
    enabled = policy.active_topics(cfg)
    if conv and "care_followup" in enabled:
        if not (await service.get_global_config(db, use_cache=False)).enabled:
            await finish(db, uid, version, now + timedelta(minutes=15))
            return "global_disabled"
        await topics.extract(db, uid, conv, now, tz)
        # Do not commit any extraction result if a new turn changed the lease.
        with db.no_autoflush:
            live = await db.scalar(select(ProactiveUserState.version).where(
                ProactiveUserState.user_id == uid).with_for_update())
        if live != version:
            await db.rollback()
            return "stale"
        await db.commit()
    rhythm = await activity.rhythm_for(db, uid, now, tz)
    summary = {"main": rhythm.main, "side": rhythm.side, "response": rhythm.response,
               "period": rhythm.period, "silent": rhythm.silent, "at": now.isoformat(),
               "hours": dict(rhythm.hours), "digest": old.get("digest")}
    result = skip("idle")
    if calendar_at is None or calendar_at <= now:
        triggers = (await db.scalars(select(ProactiveTrigger).where(ProactiveTrigger.enabled.is_(True)))).all()
        calendar_at = next_calendar_check(user, cfg, triggers, now, rhythm.silent)
        global_cfg = await service.get_global_config(db, use_cache=False)
        picked = await service.select_trigger_for_user_tick(
            db, user, cfg, global_cfg, triggers, silent=rhythm.silent, now_utc=now)
        if picked:
            trigger, hit = picked
            result = await service.deliver_trigger_to_user(
                db, user, trigger, period=hit.period, years=hit.years, now_utc=clock, review_version=version)
            if result["sent"]:
                result["category"] = "moment"
    follow_at = None
    if not enabled or rhythm.silent:
        review_at = None
    else:
        if "care_followup" in enabled:
            follow_at = await db.scalar(select(func.min(ProactiveFollowup.review_at)).where(
                ProactiveFollowup.user_id == uid, ProactiveFollowup.status == "pending",
                ProactiveFollowup.expires_at > now))
        if ((review_at is None or review_at <= now) or (follow_at and follow_at <= now)):
            if not result["sent"]:
                result = await daily(db, user, now_utc=clock, rhythm=rhythm, version=version,
                                     previous_digest=old.get("digest"))
            reason = result.get("reason")
            if reason in ("drop", "unchanged", "no_topic"):
                skips = min(3, skips + 1)
            elif result["sent"]:
                skips = 0
            summary["digest"] = result.get("fingerprint")
            review_at = result.get("later") or rhythm.review_at(
                now, cfg.frequency, tz, jitter=random.uniform(-12, 12), skips=skips)
            if reason in ("recent_turn", "conversation_busy", "conversation_changed"):
                review_at = now + timedelta(minutes=random.randint(12, 35))
            if reason == "quiet_hours":
                review_at = now
            if follow_at and follow_at <= now:
                follow_at = await db.scalar(select(func.min(ProactiveFollowup.review_at)).where(
                    ProactiveFollowup.user_id == uid, ProactiveFollowup.status == "pending",
                    ProactiveFollowup.expires_at > now))
                if follow_at and follow_at <= now:
                    follow_at = now + timedelta(minutes=30)
        if review_at:
            review_at = ordinary_review_at(cfg, review_at)
    due = [calendar_at]
    if review_at:
        due.append(review_at)
    if follow_at:
        due.append(allowed_at(cfg, follow_at))
    extraction_at = await db.scalar(select(func.min(ProactiveJob.due_at)).where(
        ProactiveJob.user_id == uid, ProactiveJob.kind == "extract", ProactiveJob.status == "pending",
        ProactiveJob.expires_at > now))
    if extraction_at and "care_followup" in enabled:
        due.append(max(now + timedelta(minutes=1), extraction_at))
    await finish(db, uid, version, max(now + timedelta(seconds=30), min(due)), review_at=review_at, calendar_at=calendar_at,
                 rhythm=summary, skipped=skips)
    outcome = result.get("category", "daily") if result["sent"] else result.get("reason", "skipped")
    if outcome == "idle" and rhythm.silent:
        outcome = "silent"
    PROACTIVE_REVIEWS.labels(cfg.frequency, "silent" if rhythm.silent else "active", outcome).inc()
    return outcome


async def tick(db, *, now_utc=None, backfill=True):
    now = now_utc or datetime.now(UTC)
    counts = {"triggers_sent": 0, "checkins_sent": 0, "reviewed": 0}
    await db.execute(delete(ProactiveFollowup).where(ProactiveFollowup.expires_at <= now))
    await db.execute(delete(ProactiveJob).where(ProactiveJob.expires_at <= now))
    await db.commit()
    if not (await service.get_global_config(db, use_cache=False)).enabled:
        return {**counts, "skipped_global": 1}
    await delivery.flush_push(db, now)
    await db.commit()
    if backfill:
        # Real turns create state immediately. The periodic backfill covers dormant
        # and imported users without scanning the entire user table every 30 seconds.
        missing = select(User.id, literal(now)).outerjoin(
            ProactiveUserState, ProactiveUserState.user_id == User.id
        ).where(User.is_active.is_(True), ProactiveUserState.user_id.is_(None)).order_by(User.id).limit(1000)
        while True:
            result = await db.execute(insert(ProactiveUserState).from_select(["user_id", "due_at"], missing,
                                      include_defaults=False).on_conflict_do_nothing())
            await db.commit()
            if result.rowcount < 1000:
                break
    factory = async_sessionmaker(db.bind, expire_on_commit=False)
    semaphore = asyncio.Semaphore(6)

    async def work(uid, version):
        async with semaphore, factory() as session:
            try:
                reason = await review(session, uid, version, now_utc)
                logger.debug("proactive review reason=%s", reason)
                return reason
            except Exception as exc:
                await session.rollback()
                PROACTIVE_REVIEWS.labels("unknown", "unknown", "error").inc()
                logger.warning("proactive review failed type=%s", type(exc).__name__)
                await finish(session, uid, version, now + timedelta(minutes=5))
                return "error"

    while batch := await claim(db, now):
        decisions = await asyncio.gather(*(work(*args) for args in batch))
        counts["reviewed"] += len(batch)
        counts["triggers_sent"] += decisions.count("moment")
        counts["checkins_sent"] += decisions.count("daily")
        counts["failed"] = counts.get("failed", 0) + decisions.count("error")
        if not (await service.get_global_config(db, use_cache=False)).enabled:
            break
    return counts
