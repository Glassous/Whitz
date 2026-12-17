"""Collaborative Generative Canvas business service with optimistic locking & revision history."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CanvasDocument, CanvasRevision, Conversation, User
from app.services import realtime_bus

VALID_CANVAS_KINDS = frozenset({"markdown", "html", "code", "mermaid", "svg", "json", "csv"})


class CanvasError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def serialize_canvas(doc: CanvasDocument, *, include_content: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(doc.id),
        "conversation_id": str(doc.conversation_id),
        "title": doc.title,
        "kind": doc.kind,
        "language": doc.language or "",
        "version": int(doc.version or 1),
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
    }
    if include_content:
        out["content"] = doc.content or ""
    return out


def serialize_revision(rev: CanvasRevision) -> dict[str, Any]:
    return {
        "id": str(rev.id),
        "canvas_id": str(rev.canvas_id),
        "version": int(rev.version),
        "author": rev.author,
        "summary": rev.summary or "",
        "content": rev.content or "",
        "created_at": rev.created_at.isoformat() if rev.created_at else None,
    }


async def _ensure_conv(db: AsyncSession, user: User, conversation_id: uuid.UUID) -> Conversation:
    res = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    conv = res.scalar_one_or_none()
    if conv is None:
        raise CanvasError(404, "对话不存在或无权访问")
    return conv


async def list_canvases(
    db: AsyncSession, user: User, conversation_id: uuid.UUID
) -> list[dict[str, Any]]:
    await _ensure_conv(db, user, conversation_id)
    res = await db.execute(
        select(CanvasDocument)
        .where(CanvasDocument.user_id == user.id, CanvasDocument.conversation_id == conversation_id)
        .order_by(desc(CanvasDocument.updated_at))
        .limit(50)
    )
    return [serialize_canvas(d, include_content=False) for d in res.scalars().all()]


async def get_canvas(
    db: AsyncSession, user: User, canvas_id: uuid.UUID, *, include_revisions: bool = True
) -> dict[str, Any]:
    res = await db.execute(
        select(CanvasDocument).where(CanvasDocument.id == canvas_id, CanvasDocument.user_id == user.id)
    )
    doc = res.scalar_one_or_none()
    if doc is None:
        raise CanvasError(404, "画布不存在或无权访问")
    out = serialize_canvas(doc, include_content=True)
    if include_revisions:
        rev_res = await db.execute(
            select(CanvasRevision)
            .where(CanvasRevision.canvas_id == doc.id)
            .order_by(desc(CanvasRevision.version))
            .limit(30)
        )
        out["revisions"] = [
            {
                "id": str(r.id),
                "version": int(r.version),
                "author": r.author,
                "summary": r.summary or "",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rev_res.scalars().all()
        ]
    return out


async def create_canvas(
    db: AsyncSession,
    user: User,
    *,
    conversation_id: uuid.UUID,
    title: str,
    kind: str = "markdown",
    content: str = "",
    language: str = "",
    author: str = "agent",
    summary: str = "创建画布",
) -> dict[str, Any]:
    await _ensure_conv(db, user, conversation_id)
    norm_kind = (kind or "markdown").strip().lower()
    if norm_kind not in VALID_CANVAS_KINDS:
        norm_kind = "markdown"
    doc = CanvasDocument(
        id=uuid.uuid4(),
        user_id=user.id,
        conversation_id=conversation_id,
        title=(title or "未命名画布").strip()[:160] or "未命名画布",
        kind=norm_kind,
        language=(language or "").strip()[:32],
        content=content or "",
        version=1,
    )
    rev = CanvasRevision(
        id=uuid.uuid4(),
        canvas_id=doc.id,
        version=1,
        content=doc.content,
        author=author,
        summary=(summary or "创建画布")[:240],
    )
    db.add(doc)
    db.add(rev)
    await db.commit()
    await db.refresh(doc)
    payload = serialize_canvas(doc, include_content=True)
    await realtime_bus.publish(user.id, "canvas.created", payload)
    return payload


async def update_canvas(
    db: AsyncSession,
    user: User,
    canvas_id: uuid.UUID,
    *,
    content: str | None = None,
    title: str | None = None,
    kind: str | None = None,
    language: str | None = None,
    base_version: int | None = None,
    author: str = "user",
    summary: str = "更新内容",
) -> dict[str, Any]:
    res = await db.execute(
        select(CanvasDocument).where(CanvasDocument.id == canvas_id, CanvasDocument.user_id == user.id)
    )
    doc = res.scalar_one_or_none()
    if doc is None:
        raise CanvasError(404, "画布不存在或无权访问")
    if base_version is not None and int(base_version) != int(doc.version):
        raise CanvasError(
            409,
            f"画布版本冲突（当前版本 v{doc.version}，提交基线 v{base_version}），请刷新后再保存",
        )
    if title is not None and title.strip():
        doc.title = title.strip()[:160]
    if kind is not None and kind.strip().lower() in VALID_CANVAS_KINDS:
        doc.kind = kind.strip().lower()
    if language is not None:
        doc.language = language.strip()[:32]
    if content is not None:
        doc.content = content
    doc.version = int(doc.version or 1) + 1
    rev = CanvasRevision(
        id=uuid.uuid4(),
        canvas_id=doc.id,
        version=doc.version,
        content=doc.content,
        author=author,
        summary=(summary or "更新内容")[:240],
    )
    db.add(rev)
    await db.commit()
    await db.refresh(doc)
    payload = serialize_canvas(doc, include_content=True)
    payload["patch_summary"] = rev.summary
    payload["author"] = author
    await realtime_bus.publish(user.id, "canvas.updated", payload)
    return payload


async def patch_canvas(
    db: AsyncSession,
    user: User,
    canvas_id: uuid.UUID,
    *,
    old_text: str,
    new_text: str,
    replace_all: bool = False,
    author: str = "agent",
    summary: str = "局部协同修改",
) -> dict[str, Any]:
    res = await db.execute(
        select(CanvasDocument).where(CanvasDocument.id == canvas_id, CanvasDocument.user_id == user.id)
    )
    doc = res.scalar_one_or_none()
    if doc is None:
        raise CanvasError(404, "画布不存在或无权访问")
    current = doc.content or ""
    if not old_text or old_text not in current:
        raise CanvasError(400, "未在当前画布中找到待替换的目标片段，请先调用 read_canvas 核对最新内容")
    updated_content = current.replace(old_text, new_text) if replace_all else current.replace(old_text, new_text, 1)
    return await update_canvas(
        db,
        user,
        canvas_id,
        content=updated_content,
        author=author,
        summary=summary,
    )


async def revert_canvas(
    db: AsyncSession, user: User, canvas_id: uuid.UUID, target_version: int
) -> dict[str, Any]:
    res = await db.execute(
        select(CanvasDocument).where(CanvasDocument.id == canvas_id, CanvasDocument.user_id == user.id)
    )
    doc = res.scalar_one_or_none()
    if doc is None:
        raise CanvasError(404, "画布不存在或无权访问")
    rev_res = await db.execute(
        select(CanvasRevision).where(
            CanvasRevision.canvas_id == doc.id,
            CanvasRevision.version == int(target_version),
        )
    )
    target_rev = rev_res.scalar_one_or_none()
    if target_rev is None:
        raise CanvasError(404, f"未找到版本 v{target_version}")
    return await update_canvas(
        db,
        user,
        canvas_id,
        content=target_rev.content,
        author="user",
        summary=f"回滚至版本 v{target_version}",
    )
