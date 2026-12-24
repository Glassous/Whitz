import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_conversation
from app.api.schemas import (
    ConversationOut,
    ConversationShareCreate,
    ConversationShareOut,
    MessageQuoteOut,
    PublicShareDetailOut,
    PublicShareMessageOut,
    ShareSensitiveCheckRequest,
    ShareSensitiveCheckResponse,
)
from app.db.models import Conversation, ConversationShare, Message, User
from app.db.session import get_db
from app.services import audit, chat_stream, interactive, realtime_bus, share_safety

router = APIRouter(tags=["shares"])


async def _resolve_selected_messages(
    db: AsyncSession,
    conv: Conversation,
    *,
    selected_message_ids: list[uuid.UUID],
    select_all: bool,
) -> list[Message]:
    if conv.kind == "main":
        if select_all:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "主聊天仅支持手动勾选指定消息分享，不支持全选",
            )
        if not selected_message_ids:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "请至少勾选一条主聊天消息后再生成分享",
            )

    rows = list(
        (
            await db.execute(
                select(Message).where(
                    Message.conversation_id == conv.id,
                    Message.role.in_(("user", "assistant")),
                    Message.status == "completed",
                )
            )
        )
        .scalars()
        .all()
    )
    ordered = chat_stream.sort_messages(rows)

    if select_all:
        if not ordered:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "当前对话没有可分享的已完成消息")
        return ordered

    if not selected_message_ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "请至少勾选一条消息")

    id_set = set(selected_message_ids)
    selected = [m for m in ordered if m.id in id_set]
    if not selected:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "未找到有效的已勾选消息")
    return selected


def _sanitize_snapshot_messages(
    messages: list[Message], include_reasoning: bool
) -> list[dict[str, Any]]:
    snapshot: list[dict[str, Any]] = []
    for m in messages:
        payload = m.tool_payload if isinstance(m.tool_payload, dict) else {}
        quotes: list[dict[str, str]] = []
        for q in payload.get("quotes") or []:
            if isinstance(q, dict) and q.get("text"):
                quotes.append(
                    {
                        "message_id": str(q.get("message_id") or ""),
                        "role": str(q.get("role") or "assistant"),
                        "text": str(q.get("text") or ""),
                    }
                )
        attachments: list[dict[str, Any]] = []
        for att in payload.get("attachments") or []:
            if isinstance(att, dict):
                attachments.append(
                    {
                        "filename": str(att.get("filename") or "附件"),
                        "ext": str(att.get("ext") or ""),
                        "category": str(att.get("category") or "file"),
                        "size_bytes": int(att.get("size_bytes") or 0),
                    }
                )
        reasoning = None
        if include_reasoning and isinstance(payload.get("reasoning"), str):
            reasoning = payload["reasoning"]

        snapshot.append(
            {
                "id": str(m.id),
                "role": m.role,
                "content": interactive.summary(m.content or "") if m.role == "assistant" else m.content or "",
                "created_at": m.created_at.isoformat(),
                "reasoning": reasoning,
                "quotes": quotes,
                "attachments": attachments,
            }
        )
    return snapshot


def _to_share_out(share: ConversationShare) -> ConversationShareOut:
    return ConversationShareOut(
        id=share.id,
        conversation_id=share.conversation_id,
        token=share.token,
        title=share.title,
        include_reasoning=bool(share.include_reasoning),
        message_count=len(share.snapshot_messages or []),
        view_count=int(share.view_count or 0),
        is_revoked=bool(share.is_revoked),
        expires_at=share.expires_at,
        created_at=share.created_at,
    )


@router.post(
    "/api/conversations/{conversation_id}/shares/check-sensitive",
    response_model=ShareSensitiveCheckResponse,
)
async def check_share_sensitive(
    body: ShareSensitiveCheckRequest,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ShareSensitiveCheckResponse:
    selected = await _resolve_selected_messages(
        db,
        conv,
        selected_message_ids=body.selected_message_ids,
        select_all=body.select_all,
    )
    result = await share_safety.check_messages_sensitive(
        db,
        user,
        selected,
        include_reasoning=body.include_reasoning,
    )
    return ShareSensitiveCheckResponse(**result)


@router.post(
    "/api/conversations/{conversation_id}/shares",
    response_model=ConversationShareOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_share(
    body: ConversationShareCreate,
    request: Request,
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationShareOut:
    selected = await _resolve_selected_messages(
        db,
        conv,
        selected_message_ids=body.selected_message_ids,
        select_all=body.select_all,
    )
    snapshot = _sanitize_snapshot_messages(selected, include_reasoning=body.include_reasoning)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=body.expires_in_hours)
        if body.expires_in_hours
        else None
    )
    fallback_title = (user.assistant_name or "Whitz") if conv.kind == "main" else conv.title
    share = ConversationShare(
        conversation_id=conv.id,
        user_id=user.id,
        token=secrets.token_urlsafe(24),
        title=(body.title or fallback_title or "分享的对话").strip()[:200],
        selected_message_ids=[str(m.id) for m in selected],
        include_reasoning=bool(body.include_reasoning),
        snapshot_messages=snapshot,
        expires_at=expires_at,
    )
    db.add(share)
    await db.commit()
    await db.refresh(share)
    await audit.record(
        "conversation.share_create",
        actor=user,
        target_type="conversation_share",
        target_id=share.id,
        request=request,
        metadata={
            "conversation_id": str(conv.id),
            "conversation_kind": conv.kind,
            "message_count": len(snapshot),
        },
    )
    return _to_share_out(share)


@router.get(
    "/api/conversations/{conversation_id}/shares",
    response_model=list[ConversationShareOut],
)
async def list_shares(
    conv: Conversation = Depends(get_owned_conversation),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationShareOut]:
    rows = (
        await db.execute(
            select(ConversationShare)
            .where(
                ConversationShare.conversation_id == conv.id,
                ConversationShare.user_id == user.id,
            )
            .order_by(ConversationShare.created_at.desc())
        )
    ).scalars().all()
    return [_to_share_out(s) for s in rows]


@router.delete("/api/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_share(
    share_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    share = await db.get(ConversationShare, share_id)
    if share is None or share.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "分享链接不存在")
    if not share.is_revoked:
        share.is_revoked = True
        await db.commit()
        await audit.record(
            "conversation.share_revoke",
            actor=user,
            target_type="conversation_share",
            target_id=share.id,
            request=request,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _load_active_public_share(db: AsyncSession, token: str) -> ConversationShare:
    share = (
        await db.execute(select(ConversationShare).where(ConversationShare.token == token))
    ).scalar_one_or_none()
    if share is None or share.is_revoked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "分享链接不存在或已被撤销")
    if share.expires_at is not None and share.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_410_GONE, "该分享链接已过期")
    return share


@router.get("/api/public/shares/{token}", response_model=PublicShareDetailOut)
async def get_public_share(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> PublicShareDetailOut:
    share = await _load_active_public_share(db, token)
    await db.execute(
        update(ConversationShare)
        .where(ConversationShare.id == share.id)
        .values(view_count=ConversationShare.view_count + 1)
    )
    await db.commit()
    author = await db.get(User, share.user_id)
    author_name = (author.display_name if author else None) or "Whitz 用户"

    messages_out = [
        PublicShareMessageOut(
            id=str(m.get("id") or ""),
            role=str(m.get("role") or "assistant"),
            content=str(m.get("content") or ""),
            created_at=str(m.get("created_at") or ""),
            reasoning=m.get("reasoning") if share.include_reasoning else None,
            quotes=[MessageQuoteOut(**q) for q in (m.get("quotes") or []) if isinstance(q, dict)],
            attachments=list(m.get("attachments") or []),
        )
        for m in (share.snapshot_messages or [])
        if isinstance(m, dict)
    ]

    return PublicShareDetailOut(
        token=share.token,
        title=share.title,
        author_display_name=author_name,
        include_reasoning=bool(share.include_reasoning),
        view_count=int(share.view_count or 0) + 1,
        expires_at=share.expires_at,
        created_at=share.created_at,
        messages=messages_out,
    )


@router.post(
    "/api/public/shares/{token}/fork",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
)
async def fork_public_share(
    token: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Conversation:
    share = await _load_active_public_share(db, token)
    new_conv = Conversation(
        user_id=user.id,
        kind="side",
        title=f"{share.title}（分享副本）"[:200],
        thread_id=str(uuid.uuid4()),
        last_message_at=datetime.now(timezone.utc),
    )
    db.add(new_conv)
    await db.flush()

    base_ts = datetime.now(timezone.utc)
    for idx, item in enumerate(share.snapshot_messages or []):
        if not isinstance(item, dict):
            continue
        payload: dict[str, Any] | None = None
        if item.get("quotes"):
            payload = {"quotes": item["quotes"]}
        msg = Message(
            conversation_id=new_conv.id,
            role=str(item.get("role") or "assistant"),
            content=str(item.get("content") or ""),
            tool_payload=payload,
            status="completed",
            created_at=base_ts + timedelta(milliseconds=idx),
        )
        db.add(msg)

    await db.commit()
    await db.refresh(new_conv)
    await audit.record(
        "conversation.fork_from_share",
        actor=user,
        target_type="conversation",
        target_id=new_conv.id,
        request=request,
        metadata={"share_id": str(share.id), "token": share.token},
    )
    await realtime_bus.publish_user_event(
        user.id,
        "conversation.updated",
        {"action": "created", "conversation_id": str(new_conv.id), "title": new_conv.title, "kind": new_conv.kind},
    )
    return new_conv
