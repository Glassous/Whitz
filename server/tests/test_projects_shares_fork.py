from __future__ import annotations

import importlib.util
import pathlib
import uuid

import pytest
from pydantic import ValidationError

from app.api.schemas import (
    ConversationShareCreate,
    MessageQuoteIn,
    SendMessageRequest,
    ShareSensitiveCheckToggleRequest,
)
from app.db.models import (
    Conversation,
    ConversationShare,
    Message,
    Project,
    ProjectFile,
    User,
)
from app.main import create_app
from app.services import cross_chat_memory as ccm


def test_models_and_migration_0030():
    assert "share_sensitive_check_enabled" in User.__table__.columns
    assert User.__table__.columns["share_sensitive_check_enabled"].default.arg is False

    conv_cols = set(Conversation.__table__.columns.keys())
    assert {"project_id", "forked_from_conversation_id", "forked_from_message_id"} <= conv_cols

    assert {"user_id", "name", "system_prompt", "memory_mode", "default_skills"} <= set(
        Project.__table__.columns.keys()
    )
    assert {"project_id", "file_id", "user_id"} <= set(ProjectFile.__table__.columns.keys())
    assert {
        "conversation_id",
        "user_id",
        "token",
        "selected_message_ids",
        "include_reasoning",
        "snapshot_messages",
        "is_revoked",
        "expires_at",
    } <= set(ConversationShare.__table__.columns.keys())

    mig_path = (
        pathlib.Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0030_projects_shares_and_fork.py"
    )
    spec = importlib.util.spec_from_file_location("mig_0030", mig_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.revision == "0030"
    assert mod.down_revision == "0029"
    assert callable(mod.upgrade) and callable(mod.downgrade)


def test_routes_registered():
    app = create_app()
    paths = app.openapi()["paths"]

    assert "get" in paths.get("/api/projects", {})
    assert "post" in paths.get("/api/projects", {})
    assert "patch" in paths.get("/api/projects/{project_id}", {})
    assert "delete" in paths.get("/api/projects/{project_id}", {})
    assert "post" in paths.get("/api/projects/{project_id}/files", {})

    assert "post" in paths.get("/api/conversations/{conversation_id}/fork", {})
    assert "post" in paths.get("/api/conversations/{conversation_id}/shares", {})
    assert "get" in paths.get("/api/conversations/{conversation_id}/shares", {})
    assert "post" in paths.get("/api/conversations/{conversation_id}/shares/check-sensitive", {})
    assert "delete" in paths.get("/api/shares/{share_id}", {})
    assert "get" in paths.get("/api/public/shares/{token}", {})
    assert "post" in paths.get("/api/public/shares/{token}/fork", {})
    assert "put" in paths.get("/api/users/me/share-sensitive-check", {})


def test_multi_quote_schema_and_formatting():
    q1 = MessageQuoteIn(message_id=uuid.uuid4(), role="assistant", text="第一段引用\n第二行")
    q2 = MessageQuoteIn(message_id=uuid.uuid4(), role="user", text="第二段引用")
    req = SendMessageRequest(content="请结合这两段说明", quotes=[q1, q2])
    assert len(req.quotes) == 2

    too_many = [MessageQuoteIn(message_id=uuid.uuid4(), role="assistant", text=f"q{i}") for i in range(6)]
    with pytest.raises(ValidationError):
        SendMessageRequest(content="hi", quotes=too_many)

    formatted = ccm.prepend_quotes_to_input(
        "请结合这两段说明",
        [q.model_dump(mode="json") for q in req.quotes],
    )
    assert "[引用回复]" in formatted
    assert "引用 1（来自助手消息）" in formatted
    assert "> 第一段引用\n> 第二行" in formatted
    assert "引用 2（来自用户消息）" in formatted
    assert "用户追问：\n请结合这两段说明" in formatted

    msg = Message(
        conversation_id=uuid.uuid4(),
        role="user",
        content="追问内容",
        tool_payload={"quotes": [q1.model_dump(mode="json")]},
        status="completed",
    )
    hist_text = ccm.format_history_message_content(msg)
    assert "[引用回复]" in hist_text
    assert "追问内容" in hist_text


def test_share_and_toggle_schemas():
    toggle = ShareSensitiveCheckToggleRequest(enabled=True, acknowledged_billing=True)
    assert toggle.enabled is True
    share_req = ConversationShareCreate(select_all=True)
    assert share_req.select_all is True
