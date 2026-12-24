"""Private assistant-message cards. A card can have only one accepted action."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_conversation
from app.db.models import Conversation, InteractiveAction as Action, Message, User
from app.db.session import get_db
from app.services import chat_tickets, interactive, limits, membership, realtime_bus, request_guard

router = APIRouter(prefix="/api/conversations/{conversation_id}/ui", tags=["chat"])


async def source(db, conv, message_id):
    msg = await db.get(Message, message_id)
    if not msg or msg.conversation_id != conv.id or msg.role != "assistant":
        raise HTTPException(404, "找不到原始回复")
    return msg


async def snapshot(db, msg):
    rows = await db.execute(
        select(Action, Message.status).outerjoin(Message, Action.reply_id == Message.id)
        .where(Action.message_id == msg.id, Action.revision.is_not(None))
    )
    saved = {row.revision: {"id": str(row.id), "values": row.values,
                            "status": status or row.status} for row, status in rows}
    return [
        {"index": index, "revision": card.revision, "card": card.model_dump(by_alias=True, exclude_none=True),
         "submission": saved.get(card.revision)}
        for index, card in interactive.cards(msg.content)
    ]


async def notify(user, msg):
    await realtime_bus.publish_user_event(user.id, "ui.updated", {
        "conversation_id": str(msg.conversation_id), "message_id": str(msg.id),
    })


@router.get("/{message_id}")
async def load(message_id: uuid.UUID, conv: Conversation = Depends(get_owned_conversation),
               db: AsyncSession = Depends(get_db)):
    return await snapshot(db, await source(db, conv, message_id))


@router.post("/{message_id}")
async def submit(message_id: uuid.UUID, body: interactive.Submission, request: Request,
                 conv: Conversation = Depends(get_owned_conversation),
                 user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await request_guard.verify_user_request(request, user, db)
    await chat_tickets.require(request, user.id, conv.id, "send")
    msg = await source(db, conv, message_id)
    card = next((c for _, c in interactive.cards(msg.content) if c.revision == body.revision), None)
    if not card:
        raise HTTPException(409, "组件已变更，请刷新后重试")
    try:
        content = interactive.render_request(card, body.values)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    plan = membership.plan_for(membership.effective_tier(user))
    if not await limits.allow_chat(user.id, plan.chat_per_minute):
        raise HTTPException(429, "提交过于频繁，请稍后再试")
    result = await db.execute(
        insert(Action).values(id=body.request_id, conversation_id=conv.id, message_id=msg.id,
                              revision=body.revision, values=body.values, content=content, status="queued")
        .on_conflict_do_nothing().returning(Action.id)
    )
    if result.scalar_one_or_none() is None:
        existing = await db.get(Action, body.request_id)
        if (not existing or existing.message_id != msg.id or existing.revision != body.revision
                or existing.values != body.values):
            raise HTTPException(409, "此操作已提交，请刷新查看")
    await db.commit()
    await notify(user, msg)
    return await snapshot(db, msg)


@router.post("/{message_id}/{action_id}/cancel")
async def cancel(message_id: uuid.UUID, action_id: uuid.UUID, request: Request,
                 conv: Conversation = Depends(get_owned_conversation),
                 user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await request_guard.verify_user_request(request, user, db)
    await chat_tickets.require(request, user.id, conv.id, "stop")
    msg = await source(db, conv, message_id)
    action = await db.scalar(select(Action).where(Action.id == action_id, Action.message_id == msg.id)
                             .with_for_update())
    if not action or action.status != "queued":
        raise HTTPException(409, "该请求已离开队列")
    # Remember this request ID so a delayed HTTP retry cannot undo cancellation.
    # NULL frees the (message, revision) key for a new, intentional submission.
    action.status = "withdrawn"
    action.revision = None
    action.values = {}
    action.content = ""
    await db.commit()
    await notify(user, msg)
    return await snapshot(db, msg)
