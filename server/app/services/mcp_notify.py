"""Internal MCP service & delivery helper for Zero-OAuth External Notifications (whitz-notify).

Supports: Bark, Feishu Webhook, DingTalk Webhook, WeCom Webhook, Generic Webhook, and Email (SMTP).
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User, UserNotificationChannel
from app.services import email as email_service
from app.services import external_mcp

logger = logging.getLogger("whitz.notify")

VALID_CHANNEL_TYPES = frozenset({"webhook", "bark", "feishu", "dingtalk", "wecom", "email"})

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_notification_channels",
        "description": "列出用户已配置的外部通知渠道（Bark / 飞书 / 钉钉 / 企业微信 / Webhook / 邮件）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "send_notification",
        "description": "向用户已配置的外部通知渠道发送一条精炼提醒消息（如重要待办提醒、后台任务完成通知）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "通知标题"},
                "body": {"type": "string", "description": "通知正文"},
                "channel_id": {"type": "string", "description": "可选指定渠道 UUID；为空则发往所有已启用渠道"},
            },
            "required": ["title", "body"],
        },
    },
]


def encrypt_channel_config(config: dict[str, Any]) -> tuple[str, str]:
    raw = json.dumps(config, ensure_ascii=False).encode("utf-8")
    token = external_mcp._fernet().encrypt(raw).decode("utf-8")
    url = str(config.get("url") or config.get("email") or "").strip()
    hint = (url[:18] + "•••" + url[-10:]) if len(url) > 32 else url
    return token, hint


def decrypt_channel_config(encrypted: str | None) -> dict[str, Any]:
    if not encrypted:
        return {}
    try:
        raw = external_mcp._fernet().decrypt(encrypted.encode("utf-8"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def deliver_to_channel(
    channel: UserNotificationChannel,
    *,
    user: User,
    title: str,
    body: str,
) -> tuple[bool, str]:
    cfg = decrypt_channel_config(channel.encrypted_config)
    ctype = (channel.channel_type or "webhook").lower()
    t_str = (title or "Whitz 提醒")[:120]
    b_str = (body or "")[:1500]

    try:
        if ctype == "email":
            to_email = str(cfg.get("email") or user.email or "").strip()
            if not to_email:
                return False, "未配置收件邮箱"
            if hasattr(email_service, "send_plain_email"):
                await email_service.send_plain_email(to_email, t_str, b_str)
                return True, "邮件已发送"
            return False, "当前环境未启用邮件正文发送"

        url = str(cfg.get("url") or "").strip()
        if not url:
            return False, "渠道未配置 URL"
        await external_mcp.validate_remote_mcp_url(url)

        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=4.0), trust_env=False) as hc:
            if ctype == "bark":
                bark_url = f"{url.rstrip('/')}/{quote(t_str)}/{quote(b_str)}"
                r = await hc.get(bark_url)
            elif ctype == "feishu":
                r = await hc.post(
                    url,
                    json={"msg_type": "text", "content": {"text": f"【{t_str}】\n{b_str}"}},
                )
            elif ctype == "dingtalk":
                r = await hc.post(
                    url,
                    json={"msgtype": "text", "text": {"content": f"【{t_str}】\n{b_str}"}},
                )
            elif ctype == "wecom":
                r = await hc.post(
                    url,
                    json={"msgtype": "text", "text": {"content": f"【{t_str}】\n{b_str}"}},
                )
            else:
                r = await hc.post(
                    url,
                    json={"title": t_str, "body": b_str, "source": "whitz"},
                )
            if r.status_code >= 400:
                return False, f"HTTP {r.status_code}: {r.text[:160]}"
            return True, "发送成功"
    except Exception as exc:
        return False, str(exc)[:200]


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "isError": False}


def _err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps({"error": msg}, ensure_ascii=False)}], "isError": True}


async def call_tool(
    db: AsyncSession, user: User, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    try:
        if name == "list_notification_channels":
            rows = (
                await db.execute(
                    select(UserNotificationChannel).where(UserNotificationChannel.user_id == user.id)
                )
            ).scalars().all()
            return _ok(
                {
                    "count": len(rows),
                    "channels": [
                        {
                            "id": str(r.id),
                            "name": r.name,
                            "channel_type": r.channel_type,
                            "enabled": r.enabled,
                            "hint": r.config_hint,
                        }
                        for r in rows
                    ],
                }
            )

        if name == "send_notification":
            title = str(arguments.get("title") or "Whitz 提醒").strip()
            body = str(arguments.get("body") or "").strip()
            if not body:
                return _err("通知正文不能为空")
            cid_raw = str(arguments.get("channel_id") or "").strip()
            stmt = select(UserNotificationChannel).where(
                UserNotificationChannel.user_id == user.id,
                UserNotificationChannel.enabled.is_(True),
            )
            if cid_raw:
                stmt = stmt.where(UserNotificationChannel.id == uuid.UUID(cid_raw))
            channels = (await db.execute(stmt)).scalars().all()
            if not channels:
                return _err("未找到已启用的外部通知渠道，请先在设置中配置 Bark / 飞书 / 钉钉 / Webhook")
            results = []
            for ch in channels[:5]:
                ok, detail = await deliver_to_channel(ch, user=user, title=title, body=body)
                results.append({"channel": ch.name, "type": ch.channel_type, "ok": ok, "detail": detail})
            return _ok({"sent_count": sum(1 for x in results if x["ok"]), "results": results})

        return _err(f"Unknown notify tool: {name}")
    except Exception as exc:
        return _err(f"通知发送失败: {exc}")
