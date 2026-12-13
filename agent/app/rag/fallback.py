"""Explicit low-confidence RAG fallback policy for Whitz agent."""

from __future__ import annotations

from typing import Any, Literal, Sequence

from pydantic import BaseModel

FallbackReason = Literal["none", "empty_hits", "all_low_confidence"]
FallbackAction = Literal["none", "web_search_suggested", "clarify_or_abstain"]


class RagFallbackDecision(BaseModel):
    """Structured decision describing whether RAG prefetch hit low confidence and how to fall back."""

    triggered: bool = False
    reason: FallbackReason = "none"
    suggested_action: FallbackAction = "none"
    weak_candidates_count: int = 0
    max_score: float | None = None


def evaluate_rag_fallback(
    *,
    raw_items: Sequence[Any],
    kept_items: Sequence[Any],
    rag_scope_mode: str = "auto",
    indexing_files: Sequence[str] = (),
) -> RagFallbackDecision:
    """Evaluate whether proactive RAG prefetch should emit an explicit low-confidence fallback signal.

    - If any high/medium evidence was kept, or files are still indexing, no fallback is triggered.
    - If nothing was kept:
      * `files_only` mode -> `clarify_or_abstain` (do not hallucinate file contents; ask user or state missing info)
      * `auto` / other mode -> `web_search_suggested` (suggest degrading to `web_search` or answering transparently)
    """
    if kept_items or indexing_files:
        return RagFallbackDecision(triggered=False, reason="none", suggested_action="none")

    scores: list[float] = []
    for it in raw_items:
        sc = getattr(it, "rerank_score", None)
        if sc is None:
            sc = getattr(it, "score", None)
        if isinstance(sc, (int, float)):
            scores.append(float(sc))

    reason: FallbackReason = "all_low_confidence" if raw_items else "empty_hits"
    action: FallbackAction = "clarify_or_abstain" if rag_scope_mode == "files_only" else "web_search_suggested"
    return RagFallbackDecision(
        triggered=True,
        reason=reason,
        suggested_action=action,
        weak_candidates_count=len(raw_items),
        max_score=round(max(scores), 4) if scores else None,
    )


def format_low_confidence_notice(decision: RagFallbackDecision) -> str:
    """Render a concise tail-injected notice when RAG prefetch triggers low-confidence fallback."""
    if not decision.triggered:
        return ""
    if decision.suggested_action == "clarify_or_abstain":
        return (
            "知识库预检索未找到高置信度匹配证据（当前为仅文件模式）。"
            "请勿编造文档内容；若需精确定位可调用 `knowledge_search` 换关键词检索，或如实告知用户文档中未提及并请其补充。"
        )
    return (
        "知识库预检索未命中高置信度证据（候选均低于置信阈值或为空）。"
        "请勿编造知识库内容；若问题涉及公开/实时信息建议降级调用 `web_search`，或直接基于通用知识诚实作答。"
    )
