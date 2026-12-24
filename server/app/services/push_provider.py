"""Pluggable push delivery abstraction for proactive messages.

Currently delivers through Whitz's existing zero-OAuth external channels
(Bark / Feishu / DingTalk / WeCom / Generic Webhook / Email). Includes a clean
FCM placeholder provider reading `user_push_tokens` so Firebase Cloud Messaging
can be enabled later with zero schema migration.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User, UserNotificationChannel, UserPushToken
from app.services import mcp_notify

logger = logging.getLogger("whitz.push")


class PushProvider(Protocol):
    async def send(
        self,
        db: AsyncSession,
        user: User,
        *,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
        selected_channel_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]: ...


class ExternalChannelPushProvider:
    async def send(
        self,
        db: AsyncSession,
        user: User,
        *,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
        selected_channel_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        rows = (
            await db.execute(
                select(UserNotificationChannel).where(
                    UserNotificationChannel.user_id == user.id,
                    UserNotificationChannel.enabled.is_(True),
                )
            )
        ).scalars().all()
        for ch in rows[:5]:
            if selected_channel_ids and str(ch.id) not in selected_channel_ids:
                continue
            ok, detail = await mcp_notify.deliver_to_channel(ch, user=user, title=title, body=body)
            results.append({"provider": "channel", "channel": ch.name, "ok": ok, "detail": detail})
        return results


class FcmPushProvider:
    """Placeholder Android FCM push provider (activates once FCM_SERVICE_ACCOUNT_JSON is set)."""

    def is_configured(self) -> bool:
        return bool(os.getenv("FCM_SERVICE_ACCOUNT_JSON", "").strip())

    async def send(
        self,
        db: AsyncSession,
        user: User,
        *,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
        selected_channel_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        if not self.is_configured():
            return []
        tokens = (
            await db.execute(
                select(UserPushToken).where(
                    UserPushToken.user_id == user.id,
                    UserPushToken.platform == "android",
                    UserPushToken.enabled.is_(True),
                )
            )
        ).scalars().all()
        if not tokens:
            return []
        # Future hook: sign HTTP v1 request with service account JSON and handle UNREGISTERED cleanup.
        logger.info("FCM configured with %d Android token(s) for user %s (HTTP v1 sender pending creds)", len(tokens), user.id)
        return [{"provider": "fcm", "tokens": len(tokens), "ok": False, "detail": "fcm_sender_not_initialized"}]


_EXTERNAL_PROVIDER = ExternalChannelPushProvider()
_FCM_PROVIDER = FcmPushProvider()


async def dispatch_proactive_push(
    db: AsyncSession,
    user: User,
    *,
    title: str,
    body: str,
    data: dict[str, Any] | None = None,
    selected_channel_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    out.extend(
        await _EXTERNAL_PROVIDER.send(
            db,
            user,
            title=title,
            body=body,
            data=data,
            selected_channel_ids=selected_channel_ids,
        )
    )
    out.extend(
        await _FCM_PROVIDER.send(
            db,
            user,
            title=title,
            body=body,
            data=data,
            selected_channel_ids=selected_channel_ids,
        )
    )
    return out
