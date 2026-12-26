"""REST API routes for Proactivity settings, unread badge, funnel tracking, push tokens, and channels."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import ProactiveEvent, User, UserNotificationChannel, UserPushToken
from app.db.session import get_db
from app.services import external_mcp, mcp_notify, proactive_activity, proactive_policy, proactive_service

router = APIRouter(prefix="/api/proactive", tags=["proactive"])


class ProactiveSettingsUpdate(BaseModel):
    policy_version: Literal[1, 2] | None = None
    enabled: bool | None = None
    frequency: Literal["off", "low", "medium", "high"] | None = None
    quiet_hours_start: str | None = Field(default=None, max_length=8)
    quiet_hours_end: str | None = Field(default=None, max_length=8)
    timezone: str | None = Field(default=None, max_length=64)
    daily_limit: int | None = Field(default=None, ge=0, le=10)
    min_interval_hours: int | None = Field(default=None, ge=1, le=24)
    weekly_campaign_limit: int | None = Field(default=None, ge=0, le=14)
    avatar_blend_consent: bool | None = None
    categories: dict[str, bool] | None = None
    topics: list[str] | None = None
    push_channel_ids: list[str] | None = None


class NotificationChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    channel_type: Literal["webhook", "bark", "feishu", "dingtalk", "wecom", "email"] = "webhook"
    url: str | None = Field(default=None, max_length=1024)
    email: str | None = Field(default=None, max_length=255)
    enabled: bool = True


class PushTokenRegisterIn(BaseModel):
    platform: Literal["android", "ios", "web"] = "android"
    token: str = Field(min_length=8, max_length=512)
    device_label: str = Field(default="", max_length=80)


class PushTokenDeleteIn(BaseModel):
    platform: Literal["android", "ios", "web"] = "android"
    token: str = Field(min_length=8, max_length=512)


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
    await db.refresh(row, with_for_update=True)
    old_limits = (row.daily_limit, row.min_interval_hours)
    if body.enabled is not None:
        row.enabled = body.enabled
    if body.frequency is not None:
        changed = body.frequency != row.frequency
        row.frequency = body.frequency
        if changed or body.policy_version == 2:
            preset = proactive_service.FREQUENCY_PRESETS[body.frequency]
            row.daily_limit = preset["daily_limit"]
            row.min_interval_hours = preset["min_interval_hours"]
            row.legacy_limits = False
            row.policy_version = 2
    # Legacy web forms echo both old fields even when only editing quiet hours.
    # An explicit numeric-only PATCH remains a supported custom restriction.
    submitted = (body.daily_limit, body.min_interval_hours)
    explicit_limits = any(v is not None and v != old for v, old in zip(submitted, old_limits))
    if body.policy_version != 2 and explicit_limits and row.frequency != "off":
        if body.daily_limit is not None:
            row.daily_limit = body.daily_limit
        if body.min_interval_hours is not None:
            row.min_interval_hours = body.min_interval_hours
        preset = proactive_service.FREQUENCY_PRESETS[row.frequency]
        row.legacy_limits = (row.daily_limit, row.min_interval_hours) != (
            preset["daily_limit"], preset["min_interval_hours"])
        row.policy_version = 1
    if body.quiet_hours_start is not None:
        row.quiet_hours_start = body.quiet_hours_start.strip()[:8]
    if body.quiet_hours_end is not None:
        row.quiet_hours_end = body.quiet_hours_end.strip()[:8]
    if body.timezone is not None:
        row.timezone = body.timezone.strip()[:64] or "Asia/Shanghai"
    if body.weekly_campaign_limit is not None:
        row.weekly_campaign_limit = body.weekly_campaign_limit
    if body.avatar_blend_consent is not None:
        row.avatar_blend_consent = body.avatar_blend_consent
    if body.categories is not None:
        row.categories = proactive_service.normalize_categories(
            {**proactive_service.normalize_categories(getattr(row, "categories", None)), **body.categories}
        )
    if body.topics is not None:
        row.topics = [t for t in body.topics if t in proactive_service.VALID_TOPICS]
    if body.push_channel_ids is not None:
        try:
            row.push_channel_ids = [str(uuid.UUID(x)) for x in body.push_channel_ids][:10]
        except ValueError:
            raise HTTPException(422, "推送渠道 ID 无效") from None
    await proactive_activity.wake(db, user.id, datetime.now(timezone.utc), review=True)
    if "care_followup" not in proactive_policy.active_topics(row):
        await proactive_activity.clear_topics(db, user.id)
    await db.commit()
    await db.refresh(row)
    return proactive_service.serialize_settings(row)


@router.get("/unread")
async def get_proactive_unread(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await proactive_service.get_unread_summary(db, user.id)


@router.get("/events")
async def list_proactive_events(
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(ProactiveEvent)
            .where(ProactiveEvent.user_id == user.id)
            .order_by(desc(ProactiveEvent.created_at))
            .limit(limit)
        )
    ).scalars().all()
    return [proactive_service.serialize_event(r) for r in rows]


@router.post("/events/{event_id}/open")
async def mark_proactive_event_opened(
    event_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await proactive_service.mark_event_opened(db, user.id, event_id)
    if res is None:
        raise HTTPException(404, "主动消息记录不存在")
    return res


@router.post("/events/mark-all-read")
async def mark_all_proactive_events_read(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    updated = await proactive_service.mark_all_events_read(db, user.id)
    return {"updated": updated, "unread_count": 0}


@router.post("/events/{event_id}/opt-out")
async def opt_out_proactive_event(
    event_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await proactive_service.opt_out_from_event(db, user, event_id)
    if res is None:
        raise HTTPException(404, "主动消息记录不存在")
    return res


@router.post("/trigger-test")
async def trigger_proactive_test(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await proactive_service.generate_and_deliver_proactive_message(db, user, force=True)


@router.post("/push-tokens")
async def register_push_token(
    body: PushTokenRegisterIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    existing = (
        await db.execute(
            select(UserPushToken).where(
                UserPushToken.platform == body.platform,
                UserPushToken.token == body.token.strip(),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.user_id = user.id
        existing.device_label = body.device_label.strip()[:80]
        existing.enabled = True
        existing.last_seen_at = now
        row = existing
    else:
        row = UserPushToken(
            id=uuid.uuid4(),
            user_id=user.id,
            platform=body.platform,
            token=body.token.strip(),
            device_label=body.device_label.strip()[:80],
            enabled=True,
            last_seen_at=now,
        )
        db.add(row)
    await db.commit()
    await db.refresh(row)
    return {
        "id": str(row.id),
        "platform": row.platform,
        "device_label": row.device_label,
        "enabled": bool(row.enabled),
        "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
    }


@router.delete("/push-tokens", status_code=status.HTTP_204_NO_CONTENT)
async def unregister_push_token(
    body: PushTokenDeleteIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    row = (
        await db.execute(
            select(UserPushToken).where(
                UserPushToken.user_id == user.id,
                UserPushToken.platform == body.platform,
                UserPushToken.token == body.token.strip(),
            )
        )
    ).scalar_one_or_none()
    if row is not None:
        await db.delete(row)
        await db.commit()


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
