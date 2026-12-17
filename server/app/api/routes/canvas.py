"""REST API routes for Collaborative Generative Canvas documents & revisions."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services import canvas_service

router = APIRouter(tags=["canvas"])


class CanvasCreateRequest(BaseModel):
    title: str = Field(default="未命名画布", max_length=160)
    kind: str = Field(default="markdown", max_length=24)
    language: str = Field(default="", max_length=32)
    content: str = ""
    summary: str = Field(default="手动创建画布", max_length=240)


class CanvasUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    kind: str | None = Field(default=None, max_length=24)
    language: str | None = Field(default=None, max_length=32)
    content: str | None = None
    base_version: int | None = None
    summary: str = Field(default="用户手动编辑", max_length=240)


@router.get("/api/conversations/{conversation_id}/canvases")
async def list_conversation_canvases(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    try:
        return await canvas_service.list_canvases(db, user, conversation_id)
    except canvas_service.CanvasError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc


@router.post(
    "/api/conversations/{conversation_id}/canvases",
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation_canvas(
    conversation_id: uuid.UUID,
    body: CanvasCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await canvas_service.create_canvas(
            db,
            user,
            conversation_id=conversation_id,
            title=body.title,
            kind=body.kind,
            language=body.language,
            content=body.content,
            author="user",
            summary=body.summary,
        )
    except canvas_service.CanvasError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc


@router.get("/api/canvases/{canvas_id}")
async def get_canvas_detail(
    canvas_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await canvas_service.get_canvas(db, user, canvas_id, include_revisions=True)
    except canvas_service.CanvasError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc


@router.patch("/api/canvases/{canvas_id}")
async def update_canvas_detail(
    canvas_id: uuid.UUID,
    body: CanvasUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await canvas_service.update_canvas(
            db,
            user,
            canvas_id,
            title=body.title,
            kind=body.kind,
            language=body.language,
            content=body.content,
            base_version=body.base_version,
            author="user",
            summary=body.summary,
        )
    except canvas_service.CanvasError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc


@router.post("/api/canvases/{canvas_id}/revert/{version}")
async def revert_canvas_version(
    canvas_id: uuid.UUID,
    version: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await canvas_service.revert_canvas(db, user, canvas_id, version)
    except canvas_service.CanvasError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
