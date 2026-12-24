"""Drain confirmed selections even when every client disconnects."""
import asyncio
import logging
from contextlib import aclosing, suppress

from sqlalchemy import select, update

from app.db import session
from app.db.models import Conversation, InteractiveAction as Action, Message, User
from app.services import chat_stream, limits, membership, model_registry, realtime_bus

log = logging.getLogger(__name__)


async def dispatch(cid):
    async with session.SessionLocal() as db:
        conv = await db.get(Conversation, cid)
        if not conv or conv.active_run_id:
            return
        action = await db.scalar(
            select(Action).where(Action.conversation_id == cid, Action.status == "queued")
            .order_by(Action.created_at, Action.id).limit(1)
        )
        if not action:
            return
        user = await db.get(User, conv.user_id)
        if not user:
            return
        previous = await db.scalar(select(Message).where(
            Message.conversation_id == cid, Message.role == "assistant"
        ).order_by(Message.created_at.desc()).limit(1))
        content = action.content
        if previous and previous.status in ("failed", "cancelled"):
            content += "\n上一轮" + ("失败" if previous.status == "failed" else "已停止") + "。请依据已有资料继续，缺少必要信息时请向我提问。"
        try:
            _, tier, models = await model_registry.resolve_user_model(db, user)
        except model_registry.ModelRegistryError:
            models = []
        if not user.is_active or not models or (await membership.status(db, user))["remaining"] <= 0:
            await db.execute(update(Action).where(Action.id == action.id, Action.status == "queued")
                             .values(status="blocked"))
            await db.commit()
            await realtime_bus.publish_user_event(user.id, "ui.updated", {
                "conversation_id": str(cid), "message_id": str(action.message_id)})
            return
        plan = membership.plan_for(tier)
        slot = await limits.acquire_run(user.id, plan.max_runs_per_user)
        if not slot:
            return
        stream = chat_stream.stream_chat(
            cid, user.id, user.agent_namespace, user.agent_api_key, content,
            user_tier=tier, allowed_model_ids=[str(m.id) for m in models],
            max_seconds=plan.run_max_seconds, max_tool_iterations=plan.max_tool_iterations,
            run_slot=slot, idempotency_key=f"ui-{action.id}", action_id=action.id,
        )
    # The normal supervisor owns the slot and writes history. Only follow startup.
    async with aclosing(stream):
        async for event in stream:
            if event["event"] == "run.started":
                break


async def tick():
    async with session.SessionLocal() as db:
        ready = select(Conversation.id).where(Conversation.active_run_id.is_(None))
        # A server may exit between reserving the conversation and creating a run.
        # The orphan reconciler clears stale pending claims; only then retry them.
        await db.execute(update(Action).where(
            Action.status == "starting", Action.conversation_id.in_(ready)
        ).values(status="queued"))
        await db.commit()
        ids = list(await db.scalars(select(Action.conversation_id).where(
            Action.status == "queued", Action.conversation_id.in_(ready)
        ).distinct()))
    # A slow model startup in one conversation must not serialize every user.
    async def guarded(cid):
        try:
            await dispatch(cid)
        except Exception:
            log.exception("Interactive queue dispatch failed for %s", cid)

    for offset in range(0, len(ids), 8):
        await asyncio.gather(*(guarded(cid) for cid in ids[offset:offset + 8]))


async def work():
    while True:
        try:
            await tick()
        except Exception:
            log.exception("Interactive queue scan failed")
        await asyncio.sleep(1)


async def stop(worker):
    worker.cancel()
    with suppress(asyncio.CancelledError):
        await worker
