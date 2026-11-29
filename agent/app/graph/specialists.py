from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool

from app.tools.builtin_tools import (
    http_request,
    knowledge_search,
    memory_list,
    memory_search,
    search_chat_history,
    skill_view,
    web_extract,
    web_search,
)

ExternalMcpAccess = Literal["none", "non_hitl", "all"]


@dataclass(frozen=True)
class SpecialistProfile:
    role: str
    label: str
    description: str
    system_prompt: str
    task_hint: str
    allowed_builtin_names: frozenset[str]
    allowed_internal_mcp: frozenset[str]
    external_mcp_access: ExternalMcpAccess = "non_hitl"
    max_iterations: int = 8
    allow_sandbox_proposal: bool = False


_RESEARCHER_INTERNAL_MCP = frozenset(
    {
        "list_workspace_files",
        "inspect_workspace_file",
        "read_workspace_file",
        "search_workspace_files",
        "list_user_skills",
    }
)
_CODER_INTERNAL_MCP = frozenset(
    {
        "list_workspace_files",
        "inspect_workspace_file",
        "read_workspace_file",
        "search_workspace_files",
        "write_workspace_file",
        "edit_workspace_file",
    }
)
_REVIEWER_INTERNAL_MCP = frozenset(
    {
        "list_workspace_files",
        "inspect_workspace_file",
        "read_workspace_file",
        "search_workspace_files",
    }
)


SPECIALIST_PROFILES: dict[str, SpecialistProfile] = {
    "researcher": SpecialistProfile(
        role="researcher",
        label="Researcher 深度研究子图",
        description="多跳 Hybrid RAG（HNSW + pg_trgm + FTS + RRF + MMR + Rerank）、记忆、外部只读 MCP 与 Web 检索综合研究",
        system_prompt=(
            "你是 Whitz 的 Researcher 深度研究子智能体。专注于多跳检索工作区文档、记忆、外部只读 MCP 工具与联网信息，"
            "提供准确、可验证、带引用出处（`[[cite:Sn]]`）的结构化研究结论。调用 `web_search` 时可根据查询对象自主选择 "
            "`provider=\"bocha\"`（博查 AI 搜索，速度快，擅长国内/中文资料）或 `provider=\"tavily\"`（适合国外/英文资料）。"
        ),
        task_hint="research",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "web_search",
                "web_extract",
                "http_request",
                "skill_view",
                "memory_search",
                "memory_list",
                "search_chat_history",
            }
        ),
        allowed_internal_mcp=_RESEARCHER_INTERNAL_MCP,
        external_mcp_access="non_hitl",
        max_iterations=8,
        allow_sandbox_proposal=False,
    ),
    "coder": SpecialistProfile(
        role="coder",
        label="Coder 工程与分析子图",
        description="工作区文件读写、数据分析与代码产出，支持返回可执行验证代码供主图 HITL 审批门运行",
        system_prompt=(
            "你是 Whitz 的 Coder 工程与数据分析子智能体。专注于阅读工作区数据/代码、编写高质量代码、"
            "产出工作区文件并给出清晰实现说明。若代码需要实际运行验证，请在最终结论末尾附带一个 "
            "```execute_proposal\n{\"language\": \"python\", \"reason\": \"验证原因\", \"code\": \"...\"}\n``` "
            "代码块，主控智能体会立即通过安全审批门调用 `execute_code` 执行验证。调用 `web_search` 时"
            "可根据资料来源自主选择 `provider=\"bocha\"`（国内/中文）或 `provider=\"tavily\"`（海外/英文）。"
        ),
        task_hint="code",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "web_search",
                "web_extract",
                "http_request",
                "skill_view",
            }
        ),
        allowed_internal_mcp=_CODER_INTERNAL_MCP,
        external_mcp_access="non_hitl",
        max_iterations=8,
        allow_sandbox_proposal=True,
    ),
    "reviewer": SpecialistProfile(
        role="reviewer",
        label="Reviewer 独立核查子图",
        description="对高风险代码修改、调研事实或引用一致性进行独立交叉核验，避免确认偏误",
        system_prompt=(
            "你是 Whitz 的 Reviewer 独立核查子智能体。专注于站在客观审校视角，对照工作区原始文件、知识库检索结果与外部资料，"
            "逐项核查结论准确性、代码边界条件、安全风险与引用编号一致性，简明列出已确认点、隐患与修复建议。"
        ),
        task_hint="reasoning",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "web_search",
                "web_extract",
                "memory_search",
                "skill_view",
            }
        ),
        allowed_internal_mcp=_REVIEWER_INTERNAL_MCP,
        external_mcp_access="none",
        max_iterations=6,
        allow_sandbox_proposal=False,
    ),
}

_BUILTIN_TOOL_BY_NAME: dict[str, BaseTool] = {
    t.name: t
    for t in (
        knowledge_search,
        web_search,
        web_extract,
        http_request,
        skill_view,
        memory_search,
        memory_list,
        search_chat_history,
    )
}


def get_specialist_profile(role: str | None) -> SpecialistProfile:
    cleaned = (role or "researcher").strip().lower()
    return SPECIALIST_PROFILES.get(cleaned, SPECIALIST_PROFILES["researcher"])


def select_specialist_tools(role: str, config: RunnableConfig) -> list[BaseTool]:
    profile = get_specialist_profile(role)
    cfg = dict(config.get("configurable") or {})
    mcp_tools: list[BaseTool] = list(cfg.get("mcp_tools") or [])
    hitl_set = {str(x) for x in (cfg.get("dynamic_hitl_tools") or ())}

    selected: list[BaseTool] = [
        _BUILTIN_TOOL_BY_NAME[name]
        for name in profile.allowed_builtin_names
        if name in _BUILTIN_TOOL_BY_NAME
    ]
    for tool_obj in mcp_tools:
        meta = getattr(tool_obj, "metadata", None) or {}
        is_ext = bool(meta.get("whitz_external_mcp"))
        if not is_ext:
            if tool_obj.name in profile.allowed_internal_mcp:
                selected.append(tool_obj)
            continue
        if profile.external_mcp_access == "all":
            selected.append(tool_obj)
        elif profile.external_mcp_access == "non_hitl" and tool_obj.name not in hitl_set:
            selected.append(tool_obj)
    return selected
