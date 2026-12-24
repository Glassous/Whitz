from contextlib import aclosing
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user, get_owned_conversation
from app.api.schemas import (
    ApprovalRequest,
    ChatTicketOut,
    ChatTicketRequest,
    ClarifyRequest,
    EditMessageRequest,
    MessageReactionCreateRequest,
    MessageReactionOut,
    RegenerateMessageRequest,
    SendMessageRequest,
)
from app.db.models import Conversation, InteractiveAction, Message, RunTelemetry, User
from app.db.session import get_db
from app.services import (
    audit,
    chat_stream,
    chat_tickets,
    limits,
    membership,
    model_registry,
    reactions,
    realtime_bus,
    request_guard,
    run_supervisor,
)
from app.services.agent_client import AgentClient, AgentError

router = APIRouter(prefix="/api/conversations", tags=["chat"])
events_router = APIRouter(prefix="/api/events", tags=["events"])


@events_router.get("/stream")
async def user_events_stream(
    request: Request,
    user: User = Depends(get_current_user),
):
    """Lightweight per-user real-time sync SSE stream for multi-device/multi-tab state convergence."""

    async def _gen():
        yield chat_stream.sse("sync.connected", {"user_id": str(user.id)})
        async with aclosing(realtime_bus.subscribe_user_events(user.id)) as stream:
            async for ev_name, payload in stream:
                if await request.is_disconnected():
                    return
                yield chat_stream.sse(ev_name, payload)

    return EventSourceResponse(_gen(), ping=15)


def _reset_hint(status_info: dict) -> str:
    windows = [status_info.get("weekly") or {}, status_info.get("five_hour") or {}]
    candidates = [
        (window["remaining"], window.get("reset_at"))
        for window in windows
        if window.get("remaining") is not None
    ]
    if not candidates:
        return ""
    reset_at = min(candidates, key=lambda item: item[0])[1]
    if not reset_at:
        return ""
    try:
        moment = datetime.fromisoformat(str(reset_at))
    except ValueError:
        return ""
    return f"，额度将于 {moment.astimezone(timezone.utc).strftime('%m-%d %H:%M UTC')} 刷新"


async def _client_for(user: User) -> AgentClient:
    return AgentClient(user.agent_namespace, user.agent_api_key)


async def _resolve_and_audit_model(
    request: Request,
    db: AsyncSession,
    user: User,
    conv: Conversation,
    model_id: uuid.UUID | None,
):
    try:
        return await model_registry.resolve_user_model(db, user, model_id, channel="web")
    except model_registry.ModelAccessDeniedError as exc:
        await audit.record(
            "model.access_denied",
            actor=user,
            target_type="conversation",
            target_id=conv.id,
            outcome="failure",
            severity="warning",
            risk_score=75,
            request=request,
            metadata={
                "channel": "web",
                "model_id": exc.model_id,
                "model_slug": exc.model_slug,
                "required_tier": exc.required_tier,
                "user_tier": exc.user_tier,
            },
        )
        raise HTTPException(exc.status_code, exc.detail) from exc
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc


async def _preflight_chat_turn(
    request: Request,
    conv: Conversation,
    user: User,
    db: AsyncSession,
    *,
    model_id: uuid.UUID | None = None,
    audit_action: str,
    audit_metadata: dict,
):
    await request_guard.verify_user_request(request, user, db)
    await chat_tickets.require(request, user.id, conv.id, "send", model_id=model_id)
    if conv.active_run_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "当前会话有进行中的任务，请先停止或等待完成")

    selected_model, user_tier, accessible_models = await _resolve_and_audit_model(
        request, db, user, conv, model_id
    )
    plan = membership.plan_for(user_tier)
    if not await limits.allow_chat(user.id, plan.chat_per_minute):
        await audit.record(
            "chat.rate_limited",
            actor=user,
            target_type="conversation",
            target_id=conv.id,
            outcome="failure",
            severity="warning",
            request=request,
        )
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "发送过于频繁，请稍后再试")

    credits = await membership.status(db, user)
    if credits["remaining"] <= 0:
        await audit.record(
            "chat.credits_exhausted",
            actor=user,
            target_type="conversation",
            target_id=conv.id,
            outcome="failure",
            severity="warning",
            request=request,
            metadata={"tier": credits["tier"], "remaining": credits["remaining"]},
        )
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            f"积分已用尽{_reset_hint(credits)}，升级 Plus / Pro 可获得更多积分",
        )

    await audit.record(
        audit_action,
        actor=user,
        target_type="conversation",
        target_id=conv.id,
        request=request,
        metadata={
            **audit_metadata,
            "user_tier": user_tier,
            "model_id": str(selected_model.id) if selected_model else None,
            "model_slug": selected_model.slug if selected_model else "auto",
        },
    )

    sse_slot = await limits.acquire_sse(user.id)
    if sse_slot is None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "当前对话并发已满，请稍后再试")
    run_slot = await limits.acquire_run(user.id, plan.max_runs_per_user)
    if run_slot is None:
        await limits.release_sse(user.id, sse_slot)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "当前任务并发已满，请稍后再试")

    allowed_ids = [str(m.id) for m in accessible_models]
    return plan, sse_slot, run_slot, selected_model, user_tier, allowed_ids


@router.post("/{conversation_id}/tickets", response_model=ChatTicketOut)
async def create_ticket(
    body: ChatTicketRequest,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await request_guard.verify_user_request(request, user, db)
    if body.action == "send" and body.model_id is not None:
        await _resolve_and_audit_model(request, db, user, conv, body.model_id)
    return await chat_tickets.issue(
        user.id,
        conv.id,
        body.action,
        body.nonce,
        chat_tickets.client_ip(request),
        model_id=body.model_id,
        session_id=getattr(request.state, "session_id", None),
        ua_hash=request_guard.ua_fingerprint(request),
    )


@router.post("/{conversation_id}/messages")
async def send_message(
    body: SendMessageRequest,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan, sse_slot, run_slot, selected_model, user_tier, allowed_ids = await _preflight_chat_turn(
        request,
        conv,
        user,
        db,
        model_id=body.model_id,
        audit_action="chat.send",
        audit_metadata={
            "content_length": len(body.content),
            "file_count": len(body.file_ids),
            "skill_count": len(body.skill_names),
            "model_route": body.model_route,
        },
    )
    idemp = request.headers.get("idempotency-key") or request.headers.get("x-idempotency-key")
    inner = chat_stream.stream_chat(
        conv.id,
        user.id,
        user.agent_namespace,
        user.agent_api_key,
        body.content,
        file_ids=body.file_ids,
        skill_names=body.skill_names,
        model_route=body.model_route,
        model_id=str(selected_model.id) if selected_model else None,
        user_tier=user_tier,
        allowed_model_ids=allowed_ids,
        rag_scope=body.rag_scope.model_dump(mode="json") if body.rag_scope is not None else None,
        quotes=[q.model_dump(mode="json") for q in body.quotes] if body.quotes else None,
        max_seconds=plan.run_max_seconds,
        max_tool_iterations=plan.max_tool_iterations,
        run_slot=run_slot,
        idempotency_key=idemp,
    )
    # run_slot is owned and released by detached RunSupervisor; SSE only owns sse_slot!
    return EventSourceResponse(
        limits.wrap_stream(inner, user.id, sse_slot=sse_slot), ping=10
    )


@router.post("/{conversation_id}/messages/{message_id}/regenerate")
async def regenerate_message(
    message_id: uuid.UUID,
    request: Request,
    body: RegenerateMessageRequest | None = Body(default=None),
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = list(
        (await db.execute(select(Message).where(Message.conversation_id == conv.id))).scalars().all()
    )
    ordered = chat_stream.sort_messages(rows)
    target_idx = next((idx for idx, m in enumerate(ordered) if m.id == message_id), None)
    if target_idx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "消息不存在")
    if ordered[target_idx].role != "assistant":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "仅支持重新生成助手回复")
    has_user_before = any(m.role == "user" for m in ordered[:target_idx])
    if not has_user_before:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "未找到对应的用户消息")

    route = body.model_route if body is not None else "auto"
    req_model_id = body.model_id if body is not None else None
    plan, sse_slot, run_slot, selected_model, user_tier, allowed_ids = await _preflight_chat_turn(
        request,
        conv,
        user,
        db,
        model_id=req_model_id,
        audit_action="chat.regenerate",
        audit_metadata={"target_message_id": str(message_id), "model_route": route},
    )
    await db.execute(
        update(RunTelemetry)
        .where(RunTelemetry.message_id == message_id)
        .values(is_regenerated=True)
    )
    await db.commit()
    idemp = request.headers.get("idempotency-key") or request.headers.get("x-idempotency-key")
    inner = chat_stream.stream_regenerate(
        conv.id,
        user.id,
        user.agent_namespace,
        user.agent_api_key,
        message_id,
        model_route=route,
        model_id=str(selected_model.id) if selected_model else None,
        user_tier=user_tier,
        allowed_model_ids=allowed_ids,
        rag_scope=body.rag_scope.model_dump(mode="json") if (body is not None and body.rag_scope is not None) else None,
        max_seconds=plan.run_max_seconds,
        max_tool_iterations=plan.max_tool_iterations,
        run_slot=run_slot,
        idempotency_key=idemp,
    )
    return EventSourceResponse(
        limits.wrap_stream(inner, user.id, sse_slot=sse_slot), ping=10
    )


@router.post("/{conversation_id}/messages/{message_id}/edit")
async def edit_and_resend_message(
    message_id: uuid.UUID,
    body: EditMessageRequest,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(Message, message_id)
    if target is None or target.conversation_id != conv.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "消息不存在")
    if target.role != "user":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "仅支持编辑用户消息并重发")

    plan, sse_slot, run_slot, selected_model, user_tier, allowed_ids = await _preflight_chat_turn(
        request,
        conv,
        user,
        db,
        model_id=body.model_id,
        audit_action="chat.edit",
        audit_metadata={
            "target_message_id": str(message_id),
            "content_length": len(body.content),
            "file_count": len(body.file_ids),
            "skill_count": len(body.skill_names),
            "model_route": body.model_route,
        },
    )
    idemp = request.headers.get("idempotency-key") or request.headers.get("x-idempotency-key")
    inner = chat_stream.stream_edit(
        conv.id,
        user.id,
        user.agent_namespace,
        user.agent_api_key,
        message_id,
        body.content,
        file_ids=body.file_ids,
        skill_names=body.skill_names,
        model_route=body.model_route,
        model_id=str(selected_model.id) if selected_model else None,
        user_tier=user_tier,
        allowed_model_ids=allowed_ids,
        rag_scope=body.rag_scope.model_dump(mode="json") if body.rag_scope is not None else None,
        quotes=[q.model_dump(mode="json") for q in body.quotes] if body.quotes else None,
        max_seconds=plan.run_max_seconds,
        max_tool_iterations=plan.max_tool_iterations,
        run_slot=run_slot,
        idempotency_key=idemp,
    )
    return EventSourceResponse(
        limits.wrap_stream(inner, user.id, sse_slot=sse_slot), ping=10
    )


@router.get("/{conversation_id}/runs/{run_id}/events")
async def reconnect_events(
    run_id: str,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await request_guard.verify_user_request(request, user, db, body_bytes=b"")
    await chat_tickets.require(request, user.id, conv.id, "reconnect")
    sse_slot = await limits.acquire_sse(user.id)
    if sse_slot is None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "当前对话并发已满，请稍后再试")
    plan = membership.plan_for(membership.effective_tier(user))
    last_event_id = request.headers.get("last-event-id")
    inner = chat_stream.stream_reconnect(
        conv.id,
        user.agent_namespace,
        user.agent_api_key,
        run_id,
        last_event_id=last_event_id,
        max_seconds=plan.run_max_seconds,
    )
    return EventSourceResponse(
        limits.wrap_stream(inner, user.id, sse_slot=sse_slot), ping=10
    )


@router.post("/{conversation_id}/stop")
async def stop_run(
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await request_guard.verify_user_request(request, user, db)
    await chat_tickets.require(request, user.id, conv.id, "stop")
    if not conv.active_run_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "没有进行中的任务")
    run_id = conv.active_run_id
    expected = request.query_params.get("run_id")
    if expected and expected != run_id:
        raise HTTPException(409, "当前任务已变更")
    result: dict = {"id": run_id, "run_id": run_id, "status": "cancelled"}
    if run_id != "pending":
        client = await _client_for(user)
        try:
            result = await client.cancel_run(run_id)
            if result.get("status") == "cancelling":
                # The worker still owns this run. Its terminal event unlocks the queue.
                return result
        except AgentError as exc:
            # Never brick a conversation when the agent run already expired (404)
            if exc.status_code != 404:
                raise HTTPException(exc.status_code, exc.detail)
        finally:
            await client.aclose()
        await run_supervisor.cancel_local_supervisor(run_id)
    await db.refresh(conv, with_for_update=True)
    if conv.active_run_id != run_id:
        return result
    if run_id == "pending":
        await db.execute(update(InteractiveAction).where(
            InteractiveAction.conversation_id == conv.id, InteractiveAction.status == "starting",
        ).values(status="cancelled"))
    row = await db.execute(
        select(Message).where(
            Message.conversation_id == conv.id,
            Message.run_id == run_id,
            Message.role == "assistant",
        )
    )
    assistant = row.scalars().first()
    if assistant is not None and assistant.status in ("streaming", "waiting"):
        assistant.status = "cancelled"
    conv.active_run_id = None
    conv.active_run_status = None
    conv.pending_control = None
    await db.commit()
    await realtime_bus.publish_user_event(
        user.id,
        "conversation.run_updated",
        {
            "conversation_id": str(conv.id),
            "active_run_id": None,
            "active_run_status": None,
            "last_status": "cancelled",
            "pending_control": None,
        },
    )
    await audit.record(
        "chat.stop",
        actor=user,
        target_type="conversation",
        target_id=conv.id,
        request=request,
        metadata={"run_id": run_id},
    )
    return result


@router.post("/{conversation_id}/approval")
async def approval(
    body: ApprovalRequest,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await request_guard.verify_user_request(request, user, db)
    await chat_tickets.require(request, user.id, conv.id, "approval")
    if not conv.active_run_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "没有进行中的任务")
    run_id = conv.active_run_id
    client = await _client_for(user)
    try:
        result = await client.resume_run(
            run_id,
            kind="approval",
            request_id=body.request_id,
            execution_generation=body.execution_generation,
            choice=body.choice,
        )
    except AgentError as exc:
        raise HTTPException(exc.status_code, exc.detail)
    finally:
        await client.aclose()
    conv.pending_control = None
    conv.active_run_status = "running"
    assistant = (
        await db.execute(
            select(Message).where(
                Message.conversation_id == conv.id,
                Message.run_id == run_id,
                Message.role == "assistant",
            )
        )
    ).scalars().first()
    if assistant is not None and assistant.status == "waiting":
        assistant.status = "streaming"
    if body.choice == "deny":
        # Persist hitl_denied_count into assistant runtime metadata so telemetry captures it at run completion
        if assistant is not None:
            extra = dict(assistant.tool_payload or {})
            rt = dict(extra.get("runtime") or {})
            rt["hitl_denied_count"] = int(rt.get("hitl_denied_count") or 0) + 1
            extra["runtime"] = rt
            assistant.tool_payload = extra
        await db.execute(
            update(RunTelemetry)
            .where(RunTelemetry.run_id == run_id)
            .values(hitl_denied_count=RunTelemetry.hitl_denied_count + 1)
        )
    await db.commit()
    await realtime_bus.publish_user_event(
        user.id,
        "control.resolved",
        {"conversation_id": str(conv.id), "run_id": run_id, "kind": "approval"},
    )
    await realtime_bus.publish_user_event(
        user.id,
        "conversation.run_updated",
        {
            "conversation_id": str(conv.id),
            "active_run_id": run_id,
            "active_run_status": "running",
            "pending_control": None,
        },
    )
    await audit.record(
        "chat.approval",
        actor=user,
        target_type="conversation",
        target_id=conv.id,
        request=request,
        metadata={"choice": body.choice},
    )
    return result


@router.post("/{conversation_id}/clarify")
async def clarify(
    body: ClarifyRequest,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await request_guard.verify_user_request(request, user, db)
    await chat_tickets.require(request, user.id, conv.id, "clarify")
    if not conv.active_run_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "没有进行中的任务")
    run_id = conv.active_run_id
    answers_payload = [a.model_dump() for a in body.answers] if body.answers else None
    client = await _client_for(user)
    try:
        result = await client.resume_run(
            run_id,
            kind="clarify",
            request_id=body.request_id,
            execution_generation=body.execution_generation,
            answer=body.answer,
            answers=answers_payload,
        )
    except AgentError as exc:
        raise HTTPException(exc.status_code, exc.detail)
    finally:
        await client.aclose()
    conv.pending_control = None
    conv.active_run_status = "running"
    assistant = (
        await db.execute(
            select(Message).where(
                Message.conversation_id == conv.id,
                Message.run_id == run_id,
                Message.role == "assistant",
            )
        )
    ).scalars().first()
    if assistant is not None and assistant.status == "waiting":
        assistant.status = "streaming"
    await db.commit()
    await realtime_bus.publish_user_event(
        user.id,
        "control.resolved",
        {"conversation_id": str(conv.id), "run_id": run_id, "kind": "clarify"},
    )
    await realtime_bus.publish_user_event(
        user.id,
        "conversation.run_updated",
        {
            "conversation_id": str(conv.id),
            "active_run_id": run_id,
            "active_run_status": "running",
            "pending_control": None,
        },
    )
    await audit.record(
        "chat.clarify",
        actor=user,
        target_type="conversation",
        target_id=conv.id,
        request=request,
        metadata={"answer_count": len(answers_payload) if answers_payload else 1},
    )
    return result


@router.post("/{conversation_id}/messages/{message_id}/reactions", response_model=MessageReactionOut)
async def react_to_message(
    message_id: uuid.UUID,
    body: MessageReactionCreateRequest,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    msg = await db.get(Message, message_id)
    if msg is None or msg.conversation_id != conv.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "消息不存在")
    if msg.role != "assistant":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "仅支持对助手回复进行评价")

    row = await reactions.upsert_reaction(
        db,
        message=msg,
        user_id=user.id,
        author_type="user",
        reaction=body.reaction,
        reason_code=body.reason_code,
        comment=body.comment,
    )
    items = await reactions.list_message_reactions(db, msg.id)
    await realtime_bus.publish_user_event(
        user.id,
        "message.reaction_updated",
        {
            "conversation_id": str(conv.id),
            "message_id": str(msg.id),
            "reactions": items,
        },
    )
    await audit.record(
        "message.reaction",
        actor=user,
        target_type="message",
        target_id=msg.id,
        request=request,
        metadata={"reaction": row.reaction, "reason_code": row.reason_code},
    )
    return {
        "id": row.id,
        "message_id": row.message_id,
        "author_type": row.author_type,
        "reaction": row.reaction,
        "reason_code": row.reason_code,
        "comment": row.comment,
        "created_at": row.created_at,
    }


@router.delete("/{conversation_id}/messages/{message_id}/reactions", status_code=status.HTTP_204_NO_CONTENT)
async def remove_message_reaction(
    message_id: uuid.UUID,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    msg = await db.get(Message, message_id)
    if msg is None or msg.conversation_id != conv.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "消息不存在")
    deleted = await reactions.delete_reaction(db, message_id=msg.id, user_id=user.id, author_type="user")
    if deleted:
        items = await reactions.list_message_reactions(db, msg.id)
        await realtime_bus.publish_user_event(
            user.id,
            "message.reaction_updated",
            {
                "conversation_id": str(conv.id),
                "message_id": str(msg.id),
                "reactions": items,
            },
        )
        await audit.record(
            "message.reaction_delete",
            actor=user,
            target_type="message",
            target_id=msg.id,
            request=request,
        )
