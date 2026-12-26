"""Internal MCP service for Personal Notes & Todos (whitz-notes)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User, UserNote
from app.services import proactive_activity

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_notes_and_todos",
        "description": "查询用户的个人结构化笔记与待办事项（支持按类型 note/todo、状态 open/done 和关键词过滤）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["all", "note", "todo"], "default": "all"},
                "status": {"type": "string", "enum": ["all", "open", "done"], "default": "open"},
                "query": {"type": "string", "description": "可选关键词"},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "create_note_or_todo",
        "description": "为用户创建一条个人笔记（note）或待办任务（todo），支持截止时间、优先级（1高/2中/3低）与标签。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["note", "todo"], "default": "todo"},
                "title": {"type": "string"},
                "content": {"type": "string", "default": ""},
                "priority": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
                "due_at": {"type": "string", "description": "可选 ISO 截止时间，如 2026-12-20T18:00:00+08:00"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title"],
        },
    },
    {
        "name": "update_note_or_todo",
        "description": "更新指定笔记或待办的标题、内容、状态、优先级或截止时间。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "note_id": {"type": "string"},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "status": {"type": "string", "enum": ["open", "done", "archived"]},
                "priority": {"type": "integer", "minimum": 1, "maximum": 3},
                "due_at": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["note_id"],
        },
    },
    {
        "name": "complete_todo",
        "description": "将指定待办标记为已完成。",
        "inputSchema": {
            "type": "object",
            "properties": {"note_id": {"type": "string"}},
            "required": ["note_id"],
        },
    },
    {
        "name": "delete_note_or_todo",
        "description": "删除指定笔记或待办事项。",
        "inputSchema": {
            "type": "object",
            "properties": {"note_id": {"type": "string"}},
            "required": ["note_id"],
        },
    },
]


def _serialize(row: UserNote) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "title": row.title,
        "content": row.content,
        "status": row.status,
        "priority": int(row.priority or 2),
        "due_at": row.due_at.isoformat() if row.due_at else None,
        "tags": list(row.tags or []),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "isError": False}


def _err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps({"error": msg}, ensure_ascii=False)}], "isError": True}


def _parse_dt(raw: Any) -> datetime | None:
    if not raw:
        return None
    return datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))


async def call_tool(
    db: AsyncSession, user: User, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    try:
        if name == "list_notes_and_todos":
            kind = str(arguments.get("kind") or "all").lower()
            status = str(arguments.get("status") or "open").lower()
            query = str(arguments.get("query") or "").strip().lower()
            limit = max(1, min(int(arguments.get("limit") or 20), 50))
            stmt = select(UserNote).where(UserNote.user_id == user.id)
            if kind in ("note", "todo"):
                stmt = stmt.where(UserNote.kind == kind)
            if status in ("open", "done", "archived"):
                stmt = stmt.where(UserNote.status == status)
            stmt = stmt.order_by(UserNote.priority.asc(), desc(UserNote.updated_at)).limit(limit)
            rows = (await db.execute(stmt)).scalars().all()
            if query:
                rows = [r for r in rows if query in (r.title or "").lower() or query in (r.content or "").lower()]
            return _ok({"count": len(rows), "items": [_serialize(r) for r in rows]})

        if name == "create_note_or_todo":
            kind = str(arguments.get("kind") or "todo").lower()
            if kind not in ("note", "todo"):
                kind = "todo"
            row = UserNote(
                id=uuid.uuid4(),
                user_id=user.id,
                kind=kind,
                title=str(arguments.get("title") or "").strip()[:160] or "未命名事项",
                content=str(arguments.get("content") or ""),
                status="open",
                priority=max(1, min(int(arguments.get("priority") or 2), 3)),
                due_at=_parse_dt(arguments.get("due_at")),
                tags=[str(t).strip()[:32] for t in (arguments.get("tags") or []) if str(t).strip()][:10],
            )
            db.add(row)
            if row.kind == "todo":
                await proactive_activity.wake(db, user.id, datetime.now(timezone.utc), review=True)
            await db.commit()
            await db.refresh(row)
            return _ok({"ok": True, "item": _serialize(row)})

        if name in ("update_note_or_todo", "complete_todo", "delete_note_or_todo"):
            nid = uuid.UUID(str(arguments.get("note_id") or ""))
            res = await db.execute(select(UserNote).where(UserNote.id == nid, UserNote.user_id == user.id))
            row = res.scalar_one_or_none()
            if row is None:
                return _err("未找到对应笔记或待办")
            if name == "delete_note_or_todo":
                await db.delete(row)
                await proactive_activity.wake(db, user.id, datetime.now(timezone.utc), review=True)
                await db.commit()
                return _ok({"ok": True, "deleted_id": str(nid)})
            if name == "complete_todo":
                row.status = "done"
            else:
                if arguments.get("title") is not None:
                    row.title = str(arguments["title"]).strip()[:160]
                if arguments.get("content") is not None:
                    row.content = str(arguments["content"])
                if arguments.get("status") in ("open", "done", "archived"):
                    row.status = str(arguments["status"])
                if arguments.get("priority") is not None:
                    row.priority = max(1, min(int(arguments["priority"]), 3))
                if "due_at" in arguments:
                    row.due_at = _parse_dt(arguments.get("due_at"))
                if isinstance(arguments.get("tags"), list):
                    row.tags = [str(t).strip()[:32] for t in arguments["tags"] if str(t).strip()][:10]
            if row.kind == "todo":
                await proactive_activity.wake(db, user.id, datetime.now(timezone.utc), review=True)
            await db.commit()
            await db.refresh(row)
            return _ok({"ok": True, "item": _serialize(row)})

        return _err(f"Unknown notes tool: {name}")
    except Exception as exc:
        return _err(f"笔记/待办操作失败: {exc}")
