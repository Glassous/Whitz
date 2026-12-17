"""Internal MCP service for Collaborative Generative Canvas (whitz-canvas)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.services import canvas_service

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "create_canvas",
        "description": "在当前对话右侧创建一张可协同编辑的生成式画布（支持 markdown / html / code / mermaid / svg / json / csv），创建后用户可实时预览、手动编辑或选中局部让 AI 改写。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string", "description": "当前对话 UUID（系统自动注入）"},
                "title": {"type": "string", "description": "画布标题"},
                "kind": {
                    "type": "string",
                    "enum": ["markdown", "html", "code", "mermaid", "svg", "json", "csv"],
                    "default": "markdown",
                },
                "language": {"type": "string", "description": "当 kind=code 时的语言名，如 python/typescript"},
                "content": {"type": "string", "description": "完整初始内容"},
                "summary": {"type": "string", "description": "简短版本说明"},
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "read_canvas",
        "description": "读取指定画布的最新完整内容和版本号（含用户刚刚手动修改的内容）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canvas_id": {"type": "string", "description": "画布 UUID"},
            },
            "required": ["canvas_id"],
        },
    },
    {
        "name": "update_canvas",
        "description": "整体重写指定画布的内容并生成新版本；若只需修改局部段落，请优先使用 patch_canvas。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canvas_id": {"type": "string"},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "summary": {"type": "string", "description": "本次修改说明"},
            },
            "required": ["canvas_id", "content"],
        },
    },
    {
        "name": "patch_canvas",
        "description": "对画布中的精确片段进行局部协同替换（保留用户其余部分的编辑），适用于局部润色、修 Bug 或扩写。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canvas_id": {"type": "string"},
                "old_text": {"type": "string", "description": "待替换的精确原文片段"},
                "new_text": {"type": "string", "description": "替换后的新片段"},
                "replace_all": {"type": "boolean", "default": False},
                "summary": {"type": "string", "description": "本次局部修改说明"},
            },
            "required": ["canvas_id", "old_text", "new_text"],
        },
    },
    {
        "name": "list_canvases",
        "description": "列出当前对话下的所有协同画布及最新版本号。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string"},
            },
        },
    },
    {
        "name": "revert_canvas",
        "description": "将指定画布回滚到某个历史版本。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canvas_id": {"type": "string"},
                "version": {"type": "integer"},
            },
            "required": ["canvas_id", "version"],
        },
    },
]


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}


def _err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps({"error": msg}, ensure_ascii=False)}], "isError": True}


async def call_tool(
    db: AsyncSession, user: User, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    try:
        if name == "create_canvas":
            conv_id = uuid.UUID(str(arguments.get("conversation_id") or ""))
            doc = await canvas_service.create_canvas(
                db,
                user,
                conversation_id=conv_id,
                title=str(arguments.get("title") or "未命名画布"),
                kind=str(arguments.get("kind") or "markdown"),
                language=str(arguments.get("language") or ""),
                content=str(arguments.get("content") or ""),
                author="agent",
                summary=str(arguments.get("summary") or "AI 创建画布"),
            )
            return _ok(
                {
                    "ok": True,
                    "canvas_id": doc["id"],
                    "title": doc["title"],
                    "kind": doc["kind"],
                    "version": doc["version"],
                    "note": "画布已创建并实时推送至右侧协同面板。",
                }
            )

        if name == "read_canvas":
            cid = uuid.UUID(str(arguments.get("canvas_id") or ""))
            doc = await canvas_service.get_canvas(db, user, cid, include_revisions=False)
            return _ok(doc)

        if name == "update_canvas":
            cid = uuid.UUID(str(arguments.get("canvas_id") or ""))
            doc = await canvas_service.update_canvas(
                db,
                user,
                cid,
                title=arguments.get("title"),
                content=str(arguments.get("content") or ""),
                author="agent",
                summary=str(arguments.get("summary") or "AI 更新画布"),
            )
            return _ok({"ok": True, "canvas_id": doc["id"], "version": doc["version"], "title": doc["title"]})

        if name == "patch_canvas":
            cid = uuid.UUID(str(arguments.get("canvas_id") or ""))
            doc = await canvas_service.patch_canvas(
                db,
                user,
                cid,
                old_text=str(arguments.get("old_text") or ""),
                new_text=str(arguments.get("new_text") or ""),
                replace_all=bool(arguments.get("replace_all")),
                author="agent",
                summary=str(arguments.get("summary") or "AI 局部协同修改"),
            )
            return _ok({"ok": True, "canvas_id": doc["id"], "version": doc["version"], "title": doc["title"]})

        if name == "list_canvases":
            conv_id = uuid.UUID(str(arguments.get("conversation_id") or ""))
            items = await canvas_service.list_canvases(db, user, conv_id)
            return _ok({"count": len(items), "canvases": items})

        if name == "revert_canvas":
            cid = uuid.UUID(str(arguments.get("canvas_id") or ""))
            ver = int(arguments.get("version") or 1)
            doc = await canvas_service.revert_canvas(db, user, cid, ver)
            return _ok({"ok": True, "canvas_id": doc["id"], "version": doc["version"]})

        return _err(f"Unknown canvas tool: {name}")
    except canvas_service.CanvasError as exc:
        return _err(exc.detail)
    except Exception as exc:
        return _err(f"画布操作失败: {exc}")
