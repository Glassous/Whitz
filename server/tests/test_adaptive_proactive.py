from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.routes.proactive import ProactiveSettingsUpdate, update_proactive_settings
from app.core.config import get_settings
from app.db.models import (
    Conversation, MemoryCollection, MemoryEntry, Message, ProactiveEvent, ProactiveFollowup, ProactiveJob, ProactiveTrigger,
    ProactiveUserState, ScheduledTask, User, UserFeed, UserNote, UserNotificationChannel, UserProactiveSetting,
)
from app.services import proactive_activity as activity
from app.services import proactive_policy as policy
from app.services import proactive_runtime as runtime
from app.services import proactive_service as service
from app.services import proactive_topics as topics
from app.services import cross_chat_memory, mcp_feeds, mcp_notify, proactive_delivery, proactive_seed, realtime_bus

real_ask = topics.ask
UTC = timezone.utc
NOW = datetime(2026, 11, 15, 12, tzinfo=UTC)


def test_decay_recovery_and_cadence():
    for interval, expected in [(1, 0.282843), (7, 0.68958)]:
        r = policy.Rhythm(main=0.8, period=interval, silent=False, at=NOW)
        r.advance(NOW + timedelta(days=3))
        assert r.activity == pytest.approx(expected, abs=0.0001)
        assert r.strength("high") > r.strength("low")
        assert r.review_at(r.at, "high", UTC) < r.review_at(r.at, "low", UTC)
        r.advance(NOW + timedelta(days=6))
        assert r.silent == (interval == 1)
    side = [policy.Signal(NOW - timedelta(hours=i), "side") for i in range(25)]
    assert policy.replay(side, NOW, UTC).silent
    first = policy.Signal(NOW, "main")
    assert policy.replay(side + [first], NOW, UTC).silent
    second = policy.Signal(NOW + timedelta(minutes=1), "main")
    assert not policy.replay(side + [first, second], second.at, UTC).silent
    weeks = [policy.Signal(NOW - timedelta(weeks=n), "main") for n in range(5)]
    assert policy.replay(weeks, NOW, UTC).period == 7
    assert policy.replay(weeks, NOW + timedelta(days=44), UTC).silent


def test_quiet_across_clock_change():
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        tz = ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        pytest.skip("tzdata not installed")
    before = datetime(2026, 3, 8, 6, 50, tzinfo=UTC)
    assert policy.next_allowed(before, tz, "22:00", "02:30") == before + timedelta(minutes=10)
    assert policy.next_allowed(before, tz, "03:00", "03:00") == before


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(realtime_bus, "publish_user_event", AsyncMock())
    monkeypatch.setattr(mcp_notify, "deliver_to_channel", AsyncMock(return_value=(True, "ok")))
    monkeypatch.setattr(topics, "ask", AsyncMock(return_value=None))
    service.invalidate_global_config_cache()


async def account(db, *, active=True):
    user = User(agent_namespace=uuid.uuid4().hex, agent_api_key="test", email="case@example.test", display_name="Test", persona="简明自然", password_hash="x", timezone="UTC")
    db.add(user)
    await db.flush()
    cfg = UserProactiveSetting(user_id=user.id, timezone="UTC")
    conv = Conversation(user_id=user.id, kind="main", title="Main")
    db.add_all([cfg, conv])
    await db.flush()
    if active:
        for minutes in (240, 235, 120, 110):
            db.add(Message(conversation_id=conv.id, role="user", content="我准备去面试",
                           created_at=NOW - timedelta(minutes=minutes)))
    await db.commit()
    return user, cfg, conv


async def test_settings_off_and_numeric_compatibility(db):
    u, cfg, _ = await account(db)
    async def patch(**fields):
        return await update_proactive_settings(ProactiveSettingsUpdate(**fields), user=u, db=db)
    assert (await patch(daily_limit=0))["legacy_limits"]
    result = await patch(frequency="medium", daily_limit=0, min_interval_hours=4, quiet_hours_end="09:00")
    assert result["daily_limit"] == 0
    result = await patch(frequency="medium", policy_version=2)
    assert not result["legacy_limits"] and result["daily_limit"] > 0
    await patch(topics=[])
    assert not policy.active_topics(cfg)
    result = await patch(frequency="off", policy_version=2)
    assert result["frequency"] == "off" and result["daily_limit"] == 0


async def test_ignore_scheduled_and_fork_copies(db):
    u, cfg, conv = await account(db, active=False)
    fork = Conversation(user_id=u.id, forked_from_message_id=uuid.uuid4(), created_at=NOW)
    db.add(fork)
    await db.flush()
    for chat in (conv, fork):
        db.add(Message(conversation_id=chat.id, role="user", content="日报", created_at=NOW - timedelta(hours=1),
                       tool_payload={"scheduled_task": {"name": "daily"}} if chat == conv else {}))
    await db.commit()
    assert (await activity.rhythm_for(db, u.id, NOW, UTC)).last_human is None
    assert (await service.evaluate_prefilter(db, u, cfg, now_utc=NOW)) == (False, "silent")


async def test_adaptive_tick_with_outbox_and_decision(db, monkeypatch):
    u, cfg, conv = await account(db)
    db.add(UserNotificationChannel(user_id=u.id, channel_type="webhook", name="mock"))
    await db.commit()
    model = AsyncMock(return_value=topics.Decision(decision="send", topic="checkin", message="想聊一下摄影吗？",
                                                  expects_reply=True))
    monkeypatch.setattr(topics, "decide", model)
    result = await service.run_proactive_tick(db, now_utc=NOW)
    assert result["checkins_sent"] == 1 and not result["failed"]
    assert model.await_args.args[0]["persona"] == u.persona
    assert (await service.run_proactive_tick(db, now_utc=NOW))["reviewed"] == 0
    assert mcp_notify.deliver_to_channel.await_count == 1
    event = await db.scalar(select(ProactiveEvent))
    assert event.observe_until > NOW and not event.is_test
    assert (await db.scalar(select(ProactiveJob.status))) == "done"
    await db.refresh(cfg)
    assert (await service.evaluate_prefilter(db, u, cfg, now_utc=NOW)) == (False, "cooldown")


async def test_followup_delay_reschedule_and_source_removal(db, monkeypatch):
    u, cfg, conv = await account(db)
    msg = await db.scalar(select(Message).limit(1))
    bot = Message(conversation_id=conv.id, role="assistant", status="completed", content="好")
    db.add(bot)
    await db.flush()
    await activity.on_turn(db, conv, msg, bot)
    await db.commit()
    change = topics.Change(action="create", key="interview", source=msg.id, reason="面试", earliest=NOW)
    monkeypatch.setattr(topics, "ask", AsyncMock(return_value=topics.Extraction(changes=[change])))
    await topics.extract(db, u.id, conv, NOW, UTC)
    await db.commit()
    item = await runtime.pending(db, u.id, NOW)
    assert item and item.reason == "面试"
    original_expiry = item.expires_at
    monkeypatch.setattr(topics, "decide", AsyncMock(return_value=topics.Decision(
        decision="defer", topic_id=item.id, recheck_after_minutes=60)))
    res = await runtime.daily(db, u, now_utc=NOW)
    assert res["reason"] == "defer" and item.expires_at == original_expiry
    assert item.review_at == NOW + timedelta(hours=1)
    change.action = "reschedule"
    change.earliest = NOW + timedelta(days=4)
    topics.apply_changes(db, u.id, [change], {msg.id}, {"interview": item}, NOW, UTC)
    assert item.earliest_at == change.earliest and item.version == 3
    await db.commit()
    assert await runtime.pending(db, u.id, NOW + timedelta(days=2)) is None
    await db.delete(msg)
    await db.commit()
    assert await db.scalar(select(func.count(ProactiveFollowup.id))) == 0


async def test_mid_generation_turn_wins(db, monkeypatch):
    u, _, conv = await account(db)
    async def interleave(*args):
        async with async_sessionmaker(db.bind)() as other:
            other_conv = await other.get(Conversation, conv.id)
            other_conv.active_run_id = "pending"
            other_conv.last_message_at = NOW
            await other.commit()
        return topics.Decision(decision="send", topic="checkin", message="旧的消息")
    monkeypatch.setattr(topics, "decide", interleave)
    assert (await runtime.daily(db, u, now_utc=NOW))["reason"] == "conversation_changed"
    assert await db.scalar(select(func.count(ProactiveEvent.id))) == 0


async def test_silent_milestone_and_global_user_off(db):
    u, cfg, conv = await account(db, active=False)
    u.birthday = NOW.date().replace(year=2000)
    birthday = next(t for t in proactive_seed.DEFAULT_TRIGGERS if t["trigger_type"] == "birthday")
    ordinary = next(t for t in proactive_seed.DEFAULT_TRIGGERS if t["category"] == "festival")
    trigger = ProactiveTrigger(**birthday)
    db.add_all([trigger, ProactiveTrigger(**ordinary)])
    await db.commit()
    tr = await db.scalar(select(ProactiveTrigger).where(ProactiveTrigger.category == "festival"))
    assert await service.trigger_block(db, u, cfg, tr, NOW) == "silent"
    assert await service.trigger_block(db, u, cfg, trigger, NOW) == "outside_window"
    before = NOW - timedelta(hours=1)
    assert await service.trigger_block(db, u, cfg, trigger, before + timedelta(days=1)) == "not_personal_date"
    assert (await service.run_proactive_tick(db, now_utc=before))["triggers_sent"] == 1
    assert await service.trigger_block(db, u, cfg, trigger, before, check_duplicate="manual") == "duplicate"
    await db.refresh(cfg)
    cfg.enabled = False
    await db.commit()
    assert await service.trigger_block(db, u, cfg, trigger, NOW) == "disabled"


async def test_claims_recovery_and_201_users(db, monkeypatch):
    for i in range(201):
        db.add(User(agent_namespace=uuid.uuid4().hex, agent_api_key="test", email=f"{i}@example.test", display_name=f"U{i}", password_hash="x"))
    await db.commit()
    monkeypatch.setattr(policy, "in_shadow", lambda uid: True)
    counts = await runtime.tick(db, now_utc=NOW)
    assert counts["reviewed"] == 201 and not counts["failed"]
    assert await db.scalar(select(func.count(ProactiveEvent.id))) == 0
    later = NOW + timedelta(hours=4)
    factory = async_sessionmaker(db.bind, expire_on_commit=False)
    async with factory() as peer:
        first = dict(await runtime.claim(db, later))
        second = dict(await runtime.claim(peer, later))
        assert len(first) == 50 and set(first).isdisjoint(second)
        resumed = dict(await runtime.claim(peer, later + timedelta(minutes=6), limit=201))
        assert all(resumed[k] > v for k, v in first.items())
        uid = next(iter(first))
        await runtime.finish(db, uid, first[uid], later)
        assert (await db.get(ProactiveUserState, uid)).version == resumed[uid]


async def test_missed_reply_new_topic_and_late_quote(db, monkeypatch):
    u, cfg, conv = await account(db)
    model = AsyncMock(return_value=topics.Decision(
        decision="send", topic="checkin", message="想不想聊聊摄影？", expects_reply=True))
    monkeypatch.setattr(topics, "decide", model)
    result = await runtime.daily(db, u, now_utc=NOW)
    assert result["sent"]
    await db.refresh(cfg)
    event = await db.scalar(select(ProactiveEvent))
    assert (await runtime.daily(db, u, now_utc=NOW + timedelta(hours=1)))["reason"] in (
        "awaiting_reply", "no_topic")
    assert model.await_count == 1
    original = await db.scalar(select(Message).where(Message.role == "user").limit(1))
    follow = ProactiveFollowup(user_id=u.id, source_id=original.id, topic_key="interview",
        reason="面试", earliest_at=NOW, review_at=NOW, expires_at=NOW + timedelta(days=3))
    db.add(follow)
    await db.commit()
    model.return_value = topics.Decision(
        decision="send", topic="care_followup", topic_id=follow.id, message="面试结束了吧，先歇一会儿。")
    assert (await runtime.daily(db, u, now_utc=NOW + timedelta(hours=1)))["sent"]
    assert follow.status == "sent" and not follow.reason
    later = event.observe_until + timedelta(hours=2)
    for _ in range(2):
        assert (await activity.rhythm_for(db, u.id, later, UTC)).response == pytest.approx(0.65)
    reply = Message(conversation_id=conv.id, role="user", content="想聊",
                    tool_payload={"quotes": [{"message_id": str(event.message_id)}]}, created_at=later)
    bot = Message(conversation_id=conv.id, role="assistant", content="好")
    db.add_all([reply, bot])
    await db.flush()
    await activity.on_turn(db, conv, reply, bot)
    await db.commit()
    assert (await activity.rhythm_for(db, u.id, later, UTC)).response == 1
    await db.refresh(event)
    assert event.feedback == "positive" and event.replied_at == later


async def test_repeated_model_failure_and_cancel(db):
    u, cfg, conv = await account(db)
    msg = await db.scalar(select(Message).limit(1))
    item = ProactiveFollowup(user_id=u.id, source_id=msg.id, topic_key="interview",
        reason="面试", earliest_at=NOW, review_at=NOW, expires_at=NOW + timedelta(days=2))
    db.add(item)
    await db.commit()
    for minutes in (0, 15, 45):
        assert (await runtime.daily(db, u, now_utc=NOW + timedelta(minutes=minutes)))["reason"] == "invalid_decision"
        await db.commit()
    assert item.status == "failed" and not item.reason and item.failures == 3
    assert not await db.scalar(select(ProactiveEvent))
    change = topics.Change(action="create", key="visit", source=msg.id, reason="看展", earliest=NOW)
    items = {}
    topics.apply_changes(db, u.id, [change], {msg.id}, items, NOW, UTC)
    change.action = "cancel"
    topics.apply_changes(db, u.id, [change], {msg.id}, items, NOW, UTC)
    assert items["visit"].status == "cancel" and not items["visit"].reason


async def test_consent_sources_and_scheduled_task_dedup(db, monkeypatch):
    u, cfg, conv = await account(db)
    u.memory_enabled = True
    group = MemoryCollection(user_id=u.id, slug="memory", name="Memory")
    feed = UserFeed(user_id=u.id, title="订阅", url="https://example.test", last_fetched_at=NOW)
    db.add_all([group, feed, MemoryEntry(user_id=u.id, content="画展", target="memory"),
        UserNote(user_id=u.id, kind="todo", title="面试", due_at=NOW),
        ScheduledTask(user_id=u.id, conversation_id=conv.id, name="面试", schedule_type="once",
                      prompt="提醒面试", next_run_at=NOW)])
    await db.commit()
    await mcp_feeds.cache_headlines(feed, [{"title": "已获取的标题", "link": "secret"}])
    data = await topics.context(db, u, conv, NOW, cfg.topics)
    assert data["memories"] and data["feeds"] == [["已获取的标题", ""]] and not data["todos"]
    assert not topics.already_scheduled(data["scheduled"], "面试", NOW + timedelta(days=1))
    group.enabled = feed.enabled = False
    await db.commit()
    data = await topics.context(db, u, conv, NOW, cfg.topics)
    assert not data["memories"] and not data["feeds"]
    group.enabled = True
    await db.commit()
    async def revoke(*args):
        async with async_sessionmaker(db.bind)() as other:
            user = await other.get(User, u.id)
            user.memory_enabled = False
            await other.commit()
        return topics.Decision(decision="send", topic="checkin", message="去看展了吗？")
    monkeypatch.setattr(topics, "decide", revoke)
    assert (await runtime.daily(db, u, now_utc=NOW))["reason"] == "source_changed"
    assert not await db.scalar(select(ProactiveEvent))


async def test_outbox_rejection_retry_and_uncertain_delivery(db, monkeypatch):
    u, cfg, conv = await account(db)
    db.add(UserNotificationChannel(user_id=u.id, channel_type="webhook", name="mock"))
    await db.commit()
    model = AsyncMock(return_value=topics.Decision(decision="send", topic="checkin", message="周末愉快！"))
    monkeypatch.setattr(topics, "decide", model)
    send = mcp_notify.deliver_to_channel
    send.side_effect = [(False, "HTTP 429: throttled"), TimeoutError()]
    assert (await runtime.daily(db, u, now_utc=NOW))["sent"]
    job = await db.scalar(select(ProactiveJob))
    assert job.status == "pending" and job.attempts == 1
    await proactive_delivery.flush_push(db, NOW + timedelta(minutes=1))
    assert send.await_count == 1
    await proactive_delivery.flush_push(db, NOW + timedelta(minutes=3))
    assert job.status == "unconfirmed" and job.attempts == 2
    await proactive_delivery.flush_push(db, NOW + timedelta(minutes=10))
    assert send.await_count == 2
    trial = await runtime.daily(db, u, now_utc=NOW + timedelta(minutes=12), force=True)
    assert trial["sent"] and not trial["push_results"] and send.await_count == 2
    assert await db.scalar(select(func.count(ProactiveEvent.id)).where(ProactiveEvent.is_test.is_(True))) == 1


async def test_empty_topics_disabled_shadow_and_global_pause(db, monkeypatch):
    u, cfg, conv = await account(db)
    cfg.topics = []
    await db.commit()
    assert (await runtime.daily(db, u, now_utc=NOW))["reason"] == "disabled"
    cfg.topics = ["checkin"]
    await db.commit()
    monkeypatch.setattr(get_settings(), "proactive_shadow", True)
    assert (await runtime.daily(db, u, now_utc=NOW))["reason"] == "shadow"
    assert not (await runtime.tick(db, now_utc=NOW))["checkins_sent"]
    monkeypatch.setattr(get_settings(), "proactive_shadow", False)
    global_cfg = await service.get_global_config(db, use_cache=False)
    global_cfg.enabled = False
    await db.commit()
    assert (await runtime.tick(db, now_utc=NOW))["skipped_global"]
    topics.ask.assert_not_awaited()
    assert not await db.scalar(select(ProactiveEvent))


async def test_proactive_api_preferences_profile_trial_unread_and_admin(admin, client, db):
    from tests.conftest import auth_header

    headers = auth_header(admin["access_token"])
    path = "/api/proactive/settings"
    settings = (await client.get(path, headers=headers)).json()
    assert settings["policy_version"] == 2
    for frequency in ("low", "medium", "high", "off"):
        response = await client.patch(path, headers=headers, json={"frequency": frequency, "policy_version": 2})
        assert response.status_code == 200
        assert (await client.get(path, headers=headers)).json()["frequency"] == frequency
    updated = await client.patch("/api/users/me", headers=headers,
                                 json={"birthday": "2000-04-04", "timezone": "America/New_York"})
    assert updated.status_code == 200
    changed = (await client.get(path, headers=headers)).json()
    assert changed["timezone"] == "America/New_York" and changed["daily_limit"] == 0
    await client.patch(path, headers=headers, json={"timezone": "UTC"})
    await client.patch("/api/users/me", headers=headers, json={"timezone": "Europe/Paris"})
    assert (await client.get(path, headers=headers)).json()["timezone"] == "UTC"
    trial = await client.post("/api/proactive/trigger-test", headers=headers)
    assert trial.json()["sent"] and not trial.json()["push_results"]
    unread = (await client.get("/api/proactive/unread", headers=headers)).json()
    assert unread["count"] == 1 and unread["latest"]["is_test"]
    seen = await client.post(f"/api/proactive/events/{trial.json()['event_id']}/open", headers=headers)
    assert seen.json()["unread_count"] == 0
    overview = await client.get("/api/admin/proactive/overview", headers=headers)
    assert overview.json()["sent"] == 0
    await proactive_seed.ensure_default_proactive_seed(db)
    trigger = await db.scalar(select(ProactiveTrigger).where(ProactiveTrigger.category == "festival").limit(1))
    dispatch = f"/api/admin/proactive/triggers/{trigger.id}/dispatch-now"
    for dry in (True, False):
        res = await client.post(dispatch, headers=headers, json={"dry_run": dry, "include_image": False})
        assert res.json()["matched_count"] == 0
    assert await db.scalar(select(func.count(ProactiveEvent.id))) == 1
    mcp_notify.deliver_to_channel.assert_not_awaited()


async def test_rolling_limit_observation_and_quiet_window(db):
    user, cfg, conv = await account(db)
    cfg.frequency = "high"
    db.add_all([ProactiveEvent(user_id=user.id, conversation_id=conv.id,
               created_at=NOW - timedelta(hours=hours)) for hours in (1, 2, 3, 4, 5, 23)])
    await db.commit()
    assert (await runtime.daily(db, user, now_utc=NOW))["reason"] == "rolling_limit"
    assert (await service.evaluate_prefilter(db, user, cfg, now_utc=NOW + timedelta(hours=1)))[0]
    assert (await runtime.daily(db, user, now_utc=NOW + timedelta(hours=11)))["reason"] == "quiet_hours"
    topics.ask.assert_not_awaited()


async def test_incomplete_and_failed_turns_do_not_create_followups(db):
    user, cfg, conv = await account(db)
    msg = await db.scalar(select(Message).limit(1))
    bot = Message(conversation_id=conv.id, role="assistant", content="", status="streaming")
    db.add(bot)
    await db.flush()
    await activity.on_turn(db, conv, msg, bot)
    await db.commit()
    await topics.extract(db, user.id, conv, NOW, UTC)
    await db.commit()
    job = await db.scalar(select(ProactiveJob))
    assert job.status == "pending" and job.due_at > NOW
    bot.status = "failed"
    await db.commit()
    await topics.extract(db, user.id, conv, job.due_at, UTC)
    assert job.status == "cancelled"
    topics.ask.assert_not_awaited()


def test_ordinary_reviews_dispersed_after_quiet_hours(monkeypatch):
    cfg = UserProactiveSetting(timezone="UTC", quiet_hours_start="23:00", quiet_hours_end="08:00")
    monkeypatch.setattr(runtime.random, "randint", lambda a, b: 37)
    assert runtime.ordinary_review_at(cfg, NOW) == NOW
    assert runtime.ordinary_review_at(cfg, NOW + timedelta(hours=12)) == NOW + timedelta(hours=20, minutes=37)
    cfg.quiet_hours_start = "08:10"
    assert runtime.ordinary_review_at(cfg, NOW + timedelta(hours=12)) == NOW + timedelta(hours=20)


async def test_cancellation_pending_during_extraction(db):
    user, cfg, conv = await account(db)
    rows = list(await db.scalars(select(Message).order_by(Message.created_at)))
    item = ProactiveFollowup(user_id=user.id, source_id=rows[0].id, topic_key="x",
        reason="见面", earliest_at=NOW, review_at=NOW, expires_at=NOW + timedelta(days=1))
    bot = Message(conversation_id=conv.id, role="assistant", content="收到")
    db.add_all([item, bot])
    await db.flush()
    await activity.on_turn(db, conv, rows[-1], bot)
    await db.commit()
    assert (await runtime.daily(db, user, now_utc=NOW))["reason"] == "pending_extraction"
    topics.ask.assert_not_awaited()
    await update_proactive_settings(ProactiveSettingsUpdate(enabled=False), user=user, db=db)
    await db.refresh(item)
    assert item.status == "cancelled" and not item.reason
    assert await db.scalar(select(ProactiveJob.status)) == "cancelled"


async def test_model_registry_response_and_failure(monkeypatch):
    call = AsyncMock(side_effect=['{"decision":"defer","recheck_after_minutes":42}',
                                  '{"decision":"send","recheck_after_minutes":0}', None])
    monkeypatch.setattr(cross_chat_memory, "_call_fast_llm", call)
    decision = await real_ask("test", {"time": NOW}, topics.Decision)
    assert decision.decision == "defer" and decision.recheck_after_minutes == 42
    assert await real_ask("test", {}, topics.Decision) is None
    assert await real_ask("test", {}, topics.Decision) is None


async def test_configured_fast_model_for_decision_and_greeting(app, monkeypatch):
    from app.services import model_registry
    import httpx

    endpoint = SimpleNamespace(base_url="https://model.example.test/v1/chat/completions",
                               upstream_model="test-fast", api_key="test")
    resolve = AsyncMock(return_value=endpoint)
    monkeypatch.setattr(model_registry, "resolve_role_endpoint", resolve)
    replies = ['{"decision":"drop"}', '{"title":"生日快乐","body":"祝你今天开心！"}']
    post = AsyncMock(side_effect=[
        httpx.Response(200, json={"choices": [{"message": {"content": content}}]}) for content in replies])
    monkeypatch.setattr(cross_chat_memory, "_get_fast_llm_client", lambda: SimpleNamespace(post=post))
    decision = await real_ask("test", {}, topics.Decision)
    assert decision.decision == "drop"
    greeting = await service._rewrite_copy_with_fast_llm(
        trigger=SimpleNamespace(name="生日", llm_prompt_hint=""), base_title="生日", base_body="祝福",
        user_name="Test", assistant_name="Whitz", memories=[])
    assert greeting == ("生日快乐", "祝你今天开心！")
    assert resolve.await_count == 2
    assert all(call.args[1] == "fast" for call in resolve.await_args_list)
    assert all(call.args[0] == endpoint.base_url and call.kwargs["json"]["model"] == "test-fast"
               for call in post.await_args_list)
