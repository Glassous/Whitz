"""Internal MCP service for Personal RSS/Atom Feeds (whitz-feeds, zero-OAuth)."""

from __future__ import annotations

import json
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import get_redis
from app.db.models import User, UserFeed
from app.services import external_mcp

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_feeds",
        "description": "列出用户已订阅的所有 RSS/Atom 信息源。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "subscribe_feed",
        "description": "为用户订阅一个新的公开 RSS/Atom 源（如技术博客、Hacker News、GitHub Releases 等，免 OAuth）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "公开 RSS/Atom URL"},
                "title": {"type": "string", "description": "可选自定义名称"},
                "category": {"type": "string", "default": "general"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "unsubscribe_feed",
        "description": "取消订阅指定 RSS/Atom 源。",
        "inputSchema": {
            "type": "object",
            "properties": {"feed_id": {"type": "string"}},
            "required": ["feed_id"],
        },
    },
    {
        "name": "fetch_feed_digest",
        "description": "聚合拉取用户已订阅 RSS/Atom 源的最新文章摘要，可用于每日简报或资讯追踪。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "可选按分类筛选"},
                "limit_per_feed": {"type": "integer", "default": 4},
            },
        },
    },
]


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "isError": False}


def _err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps({"error": msg}, ensure_ascii=False)}], "isError": True}


async def cache_headlines(feed, entries):
    """Re-use only titles already retrieved at the user's request, without URLs or credentials."""
    titles = [[e["title"][:160], e.get("published", "")[:64]] for e in entries[:3] if e.get("title")]
    try:
        await get_redis().set(f"feeds:headlines:{feed.user_id}:{feed.id}", json.dumps(titles), ex=86400)
    except Exception:
        pass  # The optional cache must never fail an explicit feed request.


async def cached_headlines(db, uid):
    feeds = await db.scalars(select(UserFeed.id).where(UserFeed.user_id == uid, UserFeed.enabled.is_(True),
        UserFeed.last_fetched_at.is_not(None)).order_by(UserFeed.last_fetched_at.desc(), UserFeed.id).limit(4))
    titles = []
    try:
        for feed_id in feeds:
            raw = await get_redis().get(f"feeds:headlines:{uid}:{feed_id}")
            if raw:
                titles.extend(json.loads(raw))
    except Exception:
        return []
    return titles


async def _fetch_single_feed(url: str, limit: int = 4) -> list[dict[str, str]]:
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(10.0, connect=4.0),
        follow_redirects=True,
        headers={"User-Agent": "WhitzPersonalAgent/1.0"},
        trust_env=False,
    ) as hc:
        resp = await hc.get(url)
        resp.raise_for_status()
        root = ET.fromstring(resp.text[:350_000])
        items: list[dict[str, str]] = []
        for item in root.findall(".//item")[:limit]:
            items.append(
                {
                    "title": (item.findtext("title") or "").strip(),
                    "link": (item.findtext("link") or "").strip(),
                    "published": (item.findtext("pubDate") or "").strip(),
                    "summary": re.sub(r"<[^>]+>", " ", item.findtext("description") or "")[:240].strip(),
                }
            )
        if not items:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall(".//atom:entry", ns)[:limit]:
                link_el = entry.find("atom:link", ns)
                href = link_el.attrib.get("href", "") if link_el is not None else ""
                items.append(
                    {
                        "title": (entry.findtext("atom:title", "", ns) or "").strip(),
                        "link": href,
                        "published": (entry.findtext("atom:updated", "", ns) or "").strip(),
                        "summary": re.sub(r"<[^>]+>", " ", entry.findtext("atom:summary", "", ns) or "")[:240].strip(),
                    }
                )
        return items


async def call_tool(
    db: AsyncSession, user: User, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    try:
        if name == "list_feeds":
            rows = (
                await db.execute(
                    select(UserFeed).where(UserFeed.user_id == user.id).order_by(desc(UserFeed.created_at))
                )
            ).scalars().all()
            return _ok(
                {
                    "count": len(rows),
                    "feeds": [
                        {
                            "id": str(r.id),
                            "title": r.title,
                            "url": r.url,
                            "category": r.category,
                            "enabled": r.enabled,
                        }
                        for r in rows
                    ],
                }
            )

        if name == "subscribe_feed":
            raw_url = str(arguments.get("url") or "").strip()
            safe_url = await external_mcp.validate_remote_mcp_url(raw_url)
            existing = (
                await db.execute(
                    select(UserFeed).where(UserFeed.user_id == user.id, UserFeed.url == safe_url)
                )
            ).scalar_one_or_none()
            if existing is not None:
                return _ok({"ok": True, "already_subscribed": True, "id": str(existing.id), "url": existing.url})
            row = UserFeed(
                id=uuid.uuid4(),
                user_id=user.id,
                title=str(arguments.get("title") or safe_url)[:160],
                url=safe_url,
                category=str(arguments.get("category") or "general").strip()[:64] or "general",
                enabled=True,
            )
            db.add(row)
            await db.commit()
            return _ok({"ok": True, "id": str(row.id), "title": row.title, "url": row.url})

        if name == "unsubscribe_feed":
            fid = uuid.UUID(str(arguments.get("feed_id") or ""))
            row = (
                await db.execute(select(UserFeed).where(UserFeed.id == fid, UserFeed.user_id == user.id))
            ).scalar_one_or_none()
            if row is None:
                return _err("未找到该订阅源")
            await db.delete(row)
            await db.commit()
            return _ok({"ok": True, "deleted_id": str(fid)})

        if name == "fetch_feed_digest":
            cat = str(arguments.get("category") or "").strip()
            limit = max(1, min(int(arguments.get("limit_per_feed") or 4), 8))
            stmt = select(UserFeed).where(UserFeed.user_id == user.id, UserFeed.enabled.is_(True))
            if cat:
                stmt = stmt.where(UserFeed.category == cat)
            feeds = (await db.execute(stmt.limit(8))).scalars().all()
            digest: list[dict[str, Any]] = []
            now = datetime.now(timezone.utc)
            for f in feeds:
                try:
                    entries = await _fetch_single_feed(f.url, limit=limit)
                    f.last_fetched_at = now
                    await cache_headlines(f, entries)
                    digest.append({"feed": f.title or f.url, "category": f.category, "entries": entries})
                except Exception as exc:
                    digest.append({"feed": f.title or f.url, "error": str(exc)[:160]})
            await db.commit()
            return _ok({"feeds_checked": len(feeds), "digest": digest})

        return _err(f"Unknown feeds tool: {name}")
    except external_mcp.ExternalMcpError as exc:
        return _err(exc.detail)
    except Exception as exc:
        return _err(f"订阅源操作失败: {exc}")
