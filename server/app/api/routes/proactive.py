"""REST API routes for Proactivity settings, test trigger, and zero-OAuth notification channels."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import ProactiveEvent, User, UserNotificationChannel
from app.db.session import get_db
from app.services import external_mcp, mcp_notify, proactive_service

router = APIRouter(prefix="/api/proactive", tags=["proactive"])


class ProactiveSettingsUpdate(BaseModel):
    enabled: bool | None = None
    frequency: Literal["off", "low", "medium", "high"] | None = None
    quiet_hours_start: str | None = Field(default=None, max_length=8)
    quiet_hours_end: str | None = Field(default=None, max_length=8)
    timezone: str | None = Field(default=None, max_length=64)
    daily_limit: int | None = Field(default=None, ge=0, le=10)
    min_interval_hours: int | None = Field(default=None, ge=1, le=24)
    topics: list[str] | None = None
    push_channel_ids: list[str] | None = None


class NotificationChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    channel_type: Literal["webhook", "bark", "feishu", "dingtalk", "wecom", "email"] = "webhook"
    url: str | None = Field(default=None, max_length=1024)
    email: str | None = Field(default=None, max_length=255)
    enabled: bool = True


@router.get("/settings")
async def get_proactive_settings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await proactive_service.get_or_create_settings(db, user)
    return proactive_service.serialize_settings(row)


@router.patch("/settings")
async def update_proactive_settings(
    body: ProactiveSettingsUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await proactive_service.get_or_create_settings(db, user)
    if body.enabled is not None:
        row.enabled = body.enabled
    if body.frequency is not None:
        row.frequency = body.frequency
        preset = proactive_service.FREQUENCY_PRESETS.get(body.frequency)
        if preset and body.daily_limit is None:
            row.daily_limit = preset["daily_limit"]
        if preset and body.min_interval_hours is None:
            row.min_interval_hours = preset["min_interval_hours"]
    if body.quiet_hours_start is not None:
        row.quiet_hours_start = body.quiet_hours_start.strip()[:8]
    if body.quiet_hours_end is not None:
        row.quiet_hours_end = body.quiet_hours_end.strip()[:8]
    if body.timezone is not None:
        row.timezone = body.timezone.strip()[:64] or "Asia/Shanghai"
    if body.daily_limit is not None:
        row.daily_limit = body.daily_limit
    if body.min_interval_hours is not None:
        row.min_interval_hours = body.min_interval_hours
    if body.topics is not None:
        row.topics = [t for t in body.topics if t in proactive_service.VALID_TOPICS]
    if body.push_channel_ids is not None:
        row.push_channel_ids = [str(x) for x in body.push_channel_ids][:10]
    await db.commit()
    await db.refresh(row)
    return proactive_service.serialize_settings(row)


@router.get("/events")
async def list_proactive_events(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(ProactiveEvent)
            .where(ProactiveEvent.user_id == user.id)
            .order_by(desc(ProactiveEvent.created_at))
            .limit(20)
        )
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "conversation_id": str(r.conversation_id) if r.conversation_id else None,
            "topic": r.topic,
            "status": r.status,
            "summary": r.summary,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/trigger-test")
async def trigger_proactive_test(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await proactive_service.generate_and_deliver_proactive_message(db, user, force=True)


@router.get("/channels")
async def list_notification_channels(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(UserNotificationChannel)
            .where(UserNotificationChannel.user_id == user.id)
            .order_by(desc(UserNotificationChannel.created_at))
        )
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "channel_type": r.channel_type,
            "config_hint": r.config_hint,
            "enabled": bool(r.enabled),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/channels", status_code=status.HTTP_201_CREATED)
async def create_notification_channel(
    body: NotificationChannelCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cfg: dict[str, Any] = {}
    if body.channel_type == "email":
        cfg["email"] = (body.email or user.email or "").strip()
        if not cfg["email"]:
            raise HTTPException(400, "请填写收件邮箱")
    else:
        url = (body.url or "").strip()
        if not url:
            raise HTTPException(400, "请填写 Webhook / Bark URL")
        try:
            await external_mcp.validate_remote_mcp_url(url)
        except external_mcp.ExternalMcpError as exc:
            raise HTTPException(exc.status_code, exc.detail) from exc
        cfg["url"] = url

    enc, hint = mcp_notify.encrypt_channel_config(cfg)
    row = UserNotificationChannel(
        id=uuid.uuid4(),
        user_id=user.id,
        name=body.name.strip(),
        channel_type=body.channel_type,
        encrypted_config=enc,
        config_hint=hint,
        enabled=body.enabled,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {
        "id": str(row.id),
        "name": row.name,
        "channel_type": row.channel_type,
        "config_hint": row.config_hint,
        "enabled": bool(row.enabled),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.delete("/channels/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notification_channel(
    channel_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    row = (
        await db.execute(
            select(UserNotificationChannel).where(
                UserNotificationChannel.id == channel_id,
                UserNotificationChannel.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "通知渠道不存在")
    await db.delete(row)
    await db.commit()


@router.post("/channels/{channel_id}/test")
async def test_notification_channel(
    channel_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(UserNotificationChannel).where(
                UserNotificationChannel.id == channel_id,
                UserNotificationChannel.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "通知渠道不存在")
    ok, detail = await mcp_notify.deliver_to_channel(
        row,
        user=user,
        title="Whitz 通知渠道测试",
        body="这是一条来自 Whitz 个人助理的测试推送，说明渠道已连通！",
    )
    return {"ok": ok, "detail": detail}
