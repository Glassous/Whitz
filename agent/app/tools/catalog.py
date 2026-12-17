"""Unified Tool Catalog, risk/trust metadata, and standardized ToolResult protocol."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

ToolRiskLevel = Literal["read", "write", "high_risk"]
ToolTrustLevel = Literal["trusted", "untrusted_external"]
ToolGovernanceTier = Literal["auto", "ai_review", "always_human"]
ToolDomain = Literal[
    "rag",
    "memory",
    "web",
    "workspace",
    "canvas",
    "notes",
    "feeds",
    "notify",
    "utility",
    "schedule",
    "skill",
    "chat_history",
    "orchestration",
    "hitl",
    "external_mcp",
    "other",
]


@dataclass(frozen=True)
class ToolSpec:
    """Declarative metadata describing a tool's business domain, risk level, and trust boundary."""

    name: str
    domain: ToolDomain = "other"
    risk_level: ToolRiskLevel = "read"
    trust_level: ToolTrustLevel = "trusted"
    requires_hitl: bool = False
    requires_conversation_id: bool = False
    source: Literal["builtin", "internal_mcp", "external_mcp"] = "builtin"
    governance_tier: ToolGovernanceTier = "auto"
    egress_capable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "domain": self.domain,
            "risk_level": self.risk_level,
            "trust_level": self.trust_level,
            "requires_hitl": self.requires_hitl,
            "requires_conversation_id": self.requires_conversation_id,
            "source": self.source,
            "governance_tier": self.governance_tier,
            "egress_capable": self.egress_capable,
        }


class ToolResult(BaseModel):
    """Standardized return protocol for all agent tool invocations."""

    ok: bool = True
    tool: str
    domain: ToolDomain = "other"
    risk_level: ToolRiskLevel = "read"
    trust_level: ToolTrustLevel = "trusted"
    content: str = ""
    error: str | None = None
    duration_ms: float = 0.0
    sanitized: bool = False
    guardrail_blocked: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def status(self) -> Literal["success", "error"]:
        return "success" if self.ok and not self.error and not self.guardrail_blocked else "error"

    def to_tool_message_content(self) -> str:
        """Return ToolMessage-compatible string content (preserving JSON & untrusted wrappers)."""
        if self.content:
            return self.content
        if self.error:
            return json.dumps({"error": self.error}, ensure_ascii=False)
        return json.dumps({"ok": self.ok}, ensure_ascii=False)


# Default catalog entries for Whitz built-in and internal MCP tools
_DEFAULT_SPECS: dict[str, ToolSpec] = {
    # RAG / Knowledge
    "knowledge_search": ToolSpec("knowledge_search", domain="rag", risk_level="read", trust_level="trusted"),
    "rag_search_workspace": ToolSpec("rag_search_workspace", domain="rag", risk_level="read", trust_level="trusted"),
    # Memory
    "memory_search": ToolSpec("memory_search", domain="memory", risk_level="read", trust_level="trusted"),
    "memory_list": ToolSpec("memory_list", domain="memory", risk_level="read", trust_level="trusted"),
    "memory_propose": ToolSpec("memory_propose", domain="memory", risk_level="write", trust_level="trusted"),
    "memory_manage_collection": ToolSpec("memory_manage_collection", domain="memory", risk_level="write", trust_level="trusted"),
    # Web / External HTTP (untrusted external outputs!)
    "web_search": ToolSpec("web_search", domain="web", risk_level="read", trust_level="untrusted_external"),
    "web_extract": ToolSpec("web_extract", domain="web", risk_level="read", trust_level="untrusted_external"),
    "http_request": ToolSpec(
        "http_request",
        domain="web",
        risk_level="write",
        trust_level="untrusted_external",
        governance_tier="ai_review",
        egress_capable=True,
    ),
    # Chat history & UI reaction
    "search_chat_history": ToolSpec("search_chat_history", domain="chat_history", risk_level="read", trust_level="trusted"),
    "read_conversation_history": ToolSpec("read_conversation_history", domain="chat_history", risk_level="read", trust_level="trusted"),
    "react_to_user_message": ToolSpec("react_to_user_message", domain="orchestration", risk_level="write", trust_level="trusted"),
    # Planning / Orchestration
    "todo_list": ToolSpec("todo_list", domain="orchestration", risk_level="write", trust_level="trusted"),
    "request_deep_thinking": ToolSpec("request_deep_thinking", domain="orchestration", risk_level="read", trust_level="trusted"),
    "delegate_subtask": ToolSpec("delegate_subtask", domain="orchestration", risk_level="write", trust_level="trusted"),
    # Skills
    "skill_view": ToolSpec("skill_view", domain="skill", risk_level="read", trust_level="trusted"),
    # HITL / High-risk
    "clarify": ToolSpec(
        "clarify", domain="hitl", risk_level="read", trust_level="trusted", requires_hitl=True, governance_tier="always_human"
    ),
    "execute_code": ToolSpec(
        "execute_code", domain="hitl", risk_level="high_risk", trust_level="trusted", requires_hitl=False, governance_tier="auto"
    ),
    "generate_image": ToolSpec(
        "generate_image", domain="hitl", risk_level="write", trust_level="trusted", requires_hitl=False, governance_tier="auto"
    ),
    # Internal MCP: Workspace files
    "list_workspace_files": ToolSpec(
        "list_workspace_files", domain="workspace", risk_level="read", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "inspect_workspace_file": ToolSpec(
        "inspect_workspace_file", domain="workspace", risk_level="read", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "read_workspace_file": ToolSpec(
        "read_workspace_file", domain="workspace", risk_level="read", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "search_workspace_files": ToolSpec(
        "search_workspace_files", domain="workspace", risk_level="read", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "write_workspace_file": ToolSpec(
        "write_workspace_file", domain="workspace", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "edit_workspace_file": ToolSpec(
        "edit_workspace_file", domain="workspace", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    # Internal MCP: Schedules
    "list_scheduled_tasks": ToolSpec(
        "list_scheduled_tasks", domain="schedule", risk_level="read", trust_level="trusted", source="internal_mcp",
    ),
    "create_scheduled_task": ToolSpec(
        "create_scheduled_task", domain="schedule", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "update_scheduled_task": ToolSpec(
        "update_scheduled_task", domain="schedule", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "delete_scheduled_task": ToolSpec(
        "delete_scheduled_task", domain="schedule", risk_level="high_risk", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp", governance_tier="ai_review",
    ),
    # Built-in Utilities (zero-OAuth, lightweight)
    "calculate_math": ToolSpec("calculate_math", domain="utility", risk_level="read", trust_level="trusted"),
    "datetime_toolkit": ToolSpec("datetime_toolkit", domain="utility", risk_level="read", trust_level="trusted"),
    "unit_convert": ToolSpec("unit_convert", domain="utility", risk_level="read", trust_level="trusted"),
    "json_query": ToolSpec("json_query", domain="utility", risk_level="read", trust_level="trusted"),
    "csv_analyze": ToolSpec("csv_analyze", domain="utility", risk_level="read", trust_level="trusted"),
    "text_diff": ToolSpec("text_diff", domain="utility", risk_level="read", trust_level="trusted"),
    "regex_extract": ToolSpec("regex_extract", domain="utility", risk_level="read", trust_level="trusted"),
    "weather_forecast": ToolSpec("weather_forecast", domain="web", risk_level="read", trust_level="untrusted_external"),
    "wikipedia_search": ToolSpec("wikipedia_search", domain="web", risk_level="read", trust_level="untrusted_external"),
    "arxiv_search": ToolSpec("arxiv_search", domain="web", risk_level="read", trust_level="untrusted_external"),
    "rss_read": ToolSpec("rss_read", domain="feeds", risk_level="read", trust_level="untrusted_external"),
    "github_public_inspect": ToolSpec("github_public_inspect", domain="web", risk_level="read", trust_level="untrusted_external"),
    "mermaid_validate": ToolSpec("mermaid_validate", domain="utility", risk_level="read", trust_level="trusted"),
    # Internal MCP: Canvas
    "create_canvas": ToolSpec(
        "create_canvas", domain="canvas", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "read_canvas": ToolSpec(
        "read_canvas", domain="canvas", risk_level="read", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "update_canvas": ToolSpec(
        "update_canvas", domain="canvas", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "patch_canvas": ToolSpec(
        "patch_canvas", domain="canvas", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "list_canvases": ToolSpec(
        "list_canvases", domain="canvas", risk_level="read", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    "revert_canvas": ToolSpec(
        "revert_canvas", domain="canvas", risk_level="write", trust_level="trusted",
        requires_conversation_id=True, source="internal_mcp",
    ),
    # Internal MCP: Notes & Todos
    "list_notes_and_todos": ToolSpec(
        "list_notes_and_todos", domain="notes", risk_level="read", trust_level="trusted", source="internal_mcp",
    ),
    "create_note_or_todo": ToolSpec(
        "create_note_or_todo", domain="notes", risk_level="write", trust_level="trusted", source="internal_mcp",
    ),
    "update_note_or_todo": ToolSpec(
        "update_note_or_todo", domain="notes", risk_level="write", trust_level="trusted", source="internal_mcp",
    ),
    "complete_todo": ToolSpec(
        "complete_todo", domain="notes", risk_level="write", trust_level="trusted", source="internal_mcp",
    ),
    "delete_note_or_todo": ToolSpec(
        "delete_note_or_todo", domain="notes", risk_level="high_risk", trust_level="trusted",
        source="internal_mcp", governance_tier="ai_review",
    ),
    # Internal MCP: Feeds (RSS/Atom)
    "list_feeds": ToolSpec(
        "list_feeds", domain="feeds", risk_level="read", trust_level="trusted", source="internal_mcp",
    ),
    "subscribe_feed": ToolSpec(
        "subscribe_feed", domain="feeds", risk_level="write", trust_level="trusted", source="internal_mcp",
    ),
    "unsubscribe_feed": ToolSpec(
        "unsubscribe_feed", domain="feeds", risk_level="write", trust_level="trusted", source="internal_mcp",
    ),
    "fetch_feed_digest": ToolSpec(
        "fetch_feed_digest", domain="feeds", risk_level="read", trust_level="untrusted_external", source="internal_mcp",
    ),
    # Internal MCP: Notify (External push)
    "list_notification_channels": ToolSpec(
        "list_notification_channels", domain="notify", risk_level="read", trust_level="trusted", source="internal_mcp",
    ),
    "send_notification": ToolSpec(
        "send_notification", domain="notify", risk_level="write", trust_level="trusted",
        source="internal_mcp", governance_tier="ai_review", egress_capable=True,
    ),
}


class ToolCatalog:
    """Registry that resolves ToolSpec metadata for built-in, internal MCP, and external MCP tools."""

    def __init__(self, specs: dict[str, ToolSpec] | None = None) -> None:
        self._specs: dict[str, ToolSpec] = dict(_DEFAULT_SPECS)
        if specs:
            self._specs.update(specs)

    def register(self, spec: ToolSpec) -> None:
        self._specs[spec.name] = spec

    def resolve(self, name: str, tool_obj: BaseTool | None = None) -> ToolSpec:
        tool_meta = (getattr(tool_obj, "metadata", None) or {}) if tool_obj is not None else {}
        if tool_meta.get("whitz_external_mcp"):
            req_hitl = bool(tool_meta.get("requires_hitl", False))
            read_only = bool(tool_meta.get("read_only_hint", False))
            return ToolSpec(
                name=name,
                domain="external_mcp",
                risk_level="read" if read_only else "write",
                trust_level="untrusted_external",
                requires_hitl=req_hitl,
                requires_conversation_id=False,
                source="external_mcp",
                governance_tier="always_human" if req_hitl else ("auto" if read_only else "ai_review"),
                egress_capable=not read_only,
            )
        if name in self._specs:
            return self._specs[name]
        return ToolSpec(name=name, domain="other", risk_level="read", trust_level="trusted")

    def list_specs(self, *, domain: ToolDomain | None = None, risk_level: ToolRiskLevel | None = None) -> list[ToolSpec]:
        out = list(self._specs.values())
        if domain is not None:
            out = [s for s in out if s.domain == domain]
        if risk_level is not None:
            out = [s for s in out if s.risk_level == risk_level]
        return out


DEFAULT_TOOL_CATALOG = ToolCatalog()
