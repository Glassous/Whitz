"""Internal endpoints for Agent runtime to preflight and execute built-in image generation."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.internal_files import _authenticate_namespace
from app.db.session import get_db
from app.services import image_gateway
from app.services.model_registry import ModelRegistryError

router = APIRouter(prefix="/api/internal/images", tags=["internal-images"])


class ImagePreflightRequest(BaseModel):
    conversation_id: str
    aspect_ratio: str | None = Field(default=None, max_length=16)
    source_file_id: str | None = Field(default=None, max_length=64)
    requested_model_id: str | None = Field(default=None, max_length=64)


class ImageGenerateRequest(BaseModel):
    conversation_id: str
    prompt: str = Field(min_length=1, max_length=4000)
    aspect_ratio: str | None = Field(default=None, max_length=16)
    source_file_id: str | None = Field(default=None, max_length=64)
    requested_model_id: str | None = Field(default=None, max_length=64)
    call_id: str | None = Field(default=None, max_length=128)


def _parse_conv_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "对话不存在") from exc


@router.post("/preflight")
async def preflight_image(
    body: ImagePreflightRequest,
    authorization: str | None = Header(default=None),
    x_whitz_profile: str | None = Header(default=None),
    x_whitz_namespace: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await _authenticate_namespace(db, authorization, x_whitz_namespace or x_whitz_profile)
    conv_id = _parse_conv_id(body.conversation_id)
    try:
        return await image_gateway.preflight_image_request(
            db,
            user=user,
            conversation_id=conv_id,
            aspect_ratio=body.aspect_ratio,
            source_file_id=body.source_file_id,
            requested_model_id=body.requested_model_id,
        )
    except (image_gateway.ImageGatewayError, ModelRegistryError) as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc


@router.post("/generate")
async def generate_image(
    body: ImageGenerateRequest,
    authorization: str | None = Header(default=None),
    x_whitz_profile: str | None = Header(default=None),
    x_whitz_namespace: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    user = await _authenticate_namespace(db, authorization, x_whitz_namespace or x_whitz_profile)
    conv_id = _parse_conv_id(body.conversation_id)
    try:
        return await image_gateway.generate_and_persist_image(
            db,
            user=user,
            conversation_id=conv_id,
            prompt=body.prompt,
            aspect_ratio=body.aspect_ratio,
            source_file_id=body.source_file_id,
            requested_model_id=body.requested_model_id,
            call_id=body.call_id,
        )
    except (image_gateway.ImageGatewayError, ModelRegistryError) as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
