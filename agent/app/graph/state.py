from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    run_id: str
    thread_id: str
    conversation_id: str
    conversation_kind: str
    assistant_name: str
    rolling_summary: str
    cross_chat_context: str
    memory_index: str
    pinned_memories: str
    user_id: str
    agent_namespace: str
    persona: str
    profile_context: str
    timezone: str
    instructions: str
    attachments: list[dict[str, Any]]
    directly_delivered_file_ids: list[str]
    attachment_delivery_map: dict[str, str]
    skills: list[dict[str, Any]]
    requested_skills: list[str]
    memory_enabled: bool
    memory_write_enabled: bool
    memory_require_confirm: bool
    allow_hitl: bool
    requested_route: str
    selected_route: str
    selected_model: str
    thinking_enabled: bool
    thinking_escalated: bool
    plan: dict[str, Any] | None
    tool_call_count: int
    max_tool_iterations: int
    usage: dict[str, int]
    subagent_outputs: Annotated[list[dict[str, Any]], operator.add]
    rag_scope: dict[str, Any]
    rag_evidence: list[dict[str, Any]]
    rag_diagnostics: dict[str, Any]
    citations: list[dict[str, Any]]
    current_time_str: str
    async_memory_extract: bool
    memory_extracted: bool
    guardrail_events: list[dict[str, Any]]
    cache_meta: dict[str, Any]
    kv_prefix_state: dict[str, Any]
    kv_cache_stats: dict[str, Any]
    dynamic_hitl_tools: list[str]
    external_mcp_summary: list[dict[str, Any]]
    tainted_by_untrusted: bool
    taint_sources: list[str]
    session_approved_tools: list[str]
    nonce_seed: str
    final_output: str


class SubagentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    role: str
    parent_call_id: str
    task: str
    context: str
    result: str
    artifacts: list[dict[str, Any]]
    proposed_code: dict[str, Any] | None
    iterations: int
    max_iterations: int
    usage: dict[str, int]


def empty_usage() -> dict[str, int]:
    """Return a zeroed token-usage accumulator including prompt-cache hits."""
    return {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cached_tokens": 0,
    }


def _extract_cached_tokens(meta: dict[str, Any], tok: dict[str, Any] | None, step_prompt: int) -> int:
    raw = 0
    details = meta.get("input_token_details")
    if isinstance(details, dict) and details.get("cache_read") is not None:
        raw = int(details.get("cache_read") or 0)
    elif any(
        meta.get(k) is not None
        for k in ("cached_tokens", "prompt_cache_hit_tokens", "cache_read_input_tokens")
    ):
        raw = int(
            meta.get("cached_tokens")
            or meta.get("prompt_cache_hit_tokens")
            or meta.get("cache_read_input_tokens")
            or 0
        )
    elif isinstance(tok, dict):
        p_details = tok.get("prompt_tokens_details")
        if isinstance(p_details, dict) and p_details.get("cached_tokens") is not None:
            raw = int(p_details.get("cached_tokens") or 0)
        else:
            raw = int(
                tok.get("prompt_cache_hit_tokens")
                or tok.get("cache_read_input_tokens")
                or tok.get("cached_tokens")
                or 0
            )
    raw = max(0, raw)
    return min(step_prompt, raw) if step_prompt > 0 else raw


def merge_usage(acc: dict[str, int] | None, msg: Any) -> dict[str, int]:
    """Accumulate prompt, completion, total, and prompt-cache-hit tokens from an AIMessage."""
    base = empty_usage()
    if isinstance(acc, dict):
        for k in base:
            base[k] = int(acc.get(k) or 0)

    step_prompt = 0
    step_comp = 0
    step_total = 0
    meta = getattr(msg, "usage_metadata", None)
    meta_dict = meta if isinstance(meta, dict) else {}
    resp_meta = getattr(msg, "response_metadata", None)
    tok: dict[str, Any] | None = None
    if isinstance(resp_meta, dict):
        cand = resp_meta.get("token_usage") or resp_meta.get("usage")
        if isinstance(cand, dict):
            tok = cand

    if meta_dict:
        step_prompt = int(meta_dict.get("input_tokens") or meta_dict.get("prompt_tokens") or 0)
        step_comp = int(meta_dict.get("output_tokens") or meta_dict.get("completion_tokens") or 0)
        step_total = int(meta_dict.get("total_tokens") or 0)
    if step_total == 0 and step_prompt == 0 and step_comp == 0 and tok is not None:
        step_prompt = int(tok.get("prompt_tokens") or tok.get("input_tokens") or 0)
        step_comp = int(tok.get("completion_tokens") or tok.get("output_tokens") or 0)
        step_total = int(tok.get("total_tokens") or 0)
    if step_total == 0 and (step_prompt or step_comp):
        step_total = step_prompt + step_comp

    step_cached = _extract_cached_tokens(meta_dict, tok, step_prompt)

    base["prompt_tokens"] += step_prompt
    base["completion_tokens"] += step_comp
    base["total_tokens"] += step_total
    base["cached_tokens"] += step_cached
    return base
