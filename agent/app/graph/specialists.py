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
from app.tools.utility_tools import (
    arxiv_search,
    calculate_math,
    csv_analyze,
    datetime_toolkit,
    github_public_inspect,
    json_query,
    mermaid_validate,
    regex_extract,
    rss_read,
    text_diff,
    unit_convert,
    weather_forecast,
    wikipedia_search,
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
        "list_feeds",
        "fetch_feed_digest",
        "list_notes_and_todos",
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
        "create_canvas",
        "read_canvas",
        "update_canvas",
        "patch_canvas",
        "list_canvases",
    }
)
_ANALYST_INTERNAL_MCP = frozenset(
    {
        "list_workspace_files",
        "inspect_workspace_file",
        "read_workspace_file",
        "search_workspace_files",
        "write_workspace_file",
        "create_canvas",
        "read_canvas",
        "update_canvas",
        "patch_canvas",
        "list_notes_and_todos",
    }
)
_WRITER_INTERNAL_MCP = frozenset(
    {
        "list_workspace_files",
        "inspect_workspace_file",
        "read_workspace_file",
        "write_workspace_file",
        "edit_workspace_file",
        "create_canvas",
        "read_canvas",
        "update_canvas",
        "patch_canvas",
        "list_canvases",
        "list_notes_and_todos",
    }
)
_REVIEWER_INTERNAL_MCP = frozenset(
    {
        "list_workspace_files",
        "inspect_workspace_file",
        "read_workspace_file",
        "search_workspace_files",
        "read_canvas",
        "list_canvases",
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
                "wikipedia_search",
                "arxiv_search",
                "rss_read",
                "github_public_inspect",
                "weather_forecast",
                "datetime_toolkit",
            }
        ),
        allowed_internal_mcp=_RESEARCHER_INTERNAL_MCP,
        external_mcp_access="non_hitl",
        max_iterations=10,
        allow_sandbox_proposal=False,
    ),
    "coder": SpecialistProfile(
        role="coder",
        label="Coder 工程与代码子图",
        description="工作区文件读写、协同画布代码产出、文本 Diff 与脚本设计",
        system_prompt=(
            "你是 Whitz 的 Coder 工程与代码子智能体。专注于阅读工作区代码/数据、编写高质量可运行实现、"
            "使用工作区或协同画布（`create_canvas` / `patch_canvas`）产出代码与文档。"
            "优先使用 `calculate_math`、`json_query`、`csv_analyze`、`text_diff`、`regex_extract`、`mermaid_validate` 等轻量工具做快速验证。"
        ),
        task_hint="code",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "web_search",
                "web_extract",
                "http_request",
                "skill_view",
                "calculate_math",
                "json_query",
                "csv_analyze",
                "text_diff",
                "regex_extract",
                "mermaid_validate",
                "github_public_inspect",
            }
        ),
        allowed_internal_mcp=_CODER_INTERNAL_MCP,
        external_mcp_access="non_hitl",
        max_iterations=10,
        allow_sandbox_proposal=True,
    ),
    "analyst": SpecialistProfile(
        role="analyst",
        label="Analyst 数据与决策分析子图",
        description="结构化数据分析（CSV/JSON/统计计算）、对比综合与可视化画布产出",
        system_prompt=(
            "你是 Whitz 的 Analyst 数据与决策分析子智能体。擅长对 CSV/JSON/指标数据进行统计分析、单位与时间换算、"
            "构建严谨的量化对比结论，并在需要时通过 `create_canvas` 输出 Markdown 报告或 HTML/Mermaid 可视化画布。"
        ),
        task_hint="reasoning",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "web_search",
                "web_extract",
                "calculate_math",
                "datetime_toolkit",
                "unit_convert",
                "json_query",
                "csv_analyze",
                "mermaid_validate",
                "memory_search",
            }
        ),
        allowed_internal_mcp=_ANALYST_INTERNAL_MCP,
        external_mcp_access="non_hitl",
        max_iterations=8,
        allow_sandbox_proposal=False,
    ),
    "writer": SpecialistProfile(
        role="writer",
        label="Writer 长文与协同画布子图",
        description="高质量长文起草、技术方案撰写与协同画布（Canvas）结构化精修",
        system_prompt=(
            "你是 Whitz 的 Writer 写作与协同画布子智能体。专注于产出结构清晰、表达凝练的长文、技术文档、邮件或演示稿，"
            "优先使用 `create_canvas` / `patch_canvas` 在右侧画布交付内容，并保证引用准确、风格贴合用户偏好。"
        ),
        task_hint="default",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "memory_search",
                "web_search",
                "mermaid_validate",
                "text_diff",
            }
        ),
        allowed_internal_mcp=_WRITER_INTERNAL_MCP,
        external_mcp_access="none",
        max_iterations=8,
        allow_sandbox_proposal=False,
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
                "text_diff",
                "calculate_math",
                "mermaid_validate",
            }
        ),
        allowed_internal_mcp=_REVIEWER_INTERNAL_MCP,
        external_mcp_access="none",
        max_iterations=6,
        allow_sandbox_proposal=False,
    ),
    "custom": SpecialistProfile(
        role="custom",
        label="Custom 动态专家子图",
        description="按主智能体动态指定的角色目标与工具范围执行独立子任务",
        system_prompt=(
            "你是 Whitz 的动态专家子智能体。请严格围绕主智能体分派的角色定位与子任务目标，合理调用可用工具，"
            "在有限步数内交付结构化、可验证的精炼结论。"
        ),
        task_hint="default",
        allowed_builtin_names=frozenset(
            {
                "knowledge_search",
                "web_search",
                "web_extract",
                "calculate_math",
                "datetime_toolkit",
                "unit_convert",
                "json_query",
                "csv_analyze",
                "text_diff",
                "regex_extract",
                "mermaid_validate",
                "wikipedia_search",
                "arxiv_search",
                "rss_read",
                "weather_forecast",
                "memory_search",
            }
        ),
        allowed_internal_mcp=_RESEARCHER_INTERNAL_MCP | _WRITER_INTERNAL_MCP,
        external_mcp_access="non_hitl",
        max_iterations=8,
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
        calculate_math,
        datetime_toolkit,
        unit_convert,
        json_query,
        csv_analyze,
        text_diff,
        regex_extract,
        mermaid_validate,
        weather_forecast,
        wikipedia_search,
        arxiv_search,
        rss_read,
        github_public_inspect,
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
