from __future__ import annotations

from dataclasses import dataclass

from whitz_rag.types import EvidenceItem

from app.rag.citations import CitationRegistry, verify_citations
from app.rag.fallback import evaluate_rag_fallback, format_low_confidence_notice


@dataclass
class _StubItem:
    score: float
    rerank_score: float | None = None
    confidence: str = "low"


def test_evaluate_rag_fallback_triggers_on_empty_and_low_confidence() -> None:
    # 1. Empty hits in auto mode -> suggest web search
    dec_empty = evaluate_rag_fallback(raw_items=[], kept_items=[], rag_scope_mode="auto")
    assert dec_empty.triggered is True
    assert dec_empty.reason == "empty_hits"
    assert dec_empty.suggested_action == "web_search_suggested"
    assert "web_search" in format_low_confidence_notice(dec_empty)

    # 2. Only low-confidence items in files_only mode -> clarify_or_abstain
    dec_low = evaluate_rag_fallback(
        raw_items=[_StubItem(score=0.05, rerank_score=0.08)],
        kept_items=[],
        rag_scope_mode="files_only",
    )
    assert dec_low.triggered is True
    assert dec_low.reason == "all_low_confidence"
    assert dec_low.suggested_action == "clarify_or_abstain"
    assert dec_low.weak_candidates_count == 1
    assert dec_low.max_score == 0.08
    assert "仅文件模式" in format_low_confidence_notice(dec_low)

    # 3. High/medium kept items -> no fallback
    dec_ok = evaluate_rag_fallback(
        raw_items=[_StubItem(score=0.8, confidence="high")],
        kept_items=[_StubItem(score=0.8, confidence="high")],
        rag_scope_mode="auto",
    )
    assert dec_ok.triggered is False
    assert format_low_confidence_notice(dec_ok) == ""

    # 4. Indexing files in progress -> no fallback
    dec_idx = evaluate_rag_fallback(
        raw_items=[],
        kept_items=[],
        rag_scope_mode="auto",
        indexing_files=["report.pdf"],
    )
    assert dec_idx.triggered is False


def test_verify_citations_detects_valid_and_hallucinated_refs() -> None:
    reg = CitationRegistry()
    reg.register(
        [
            EvidenceItem(
                citation_id="S1",
                source_type="file",
                source_id="f1",
                chunk_id="c1",
                title="arch.md",
                subtitle="L1-L10",
                snippet="Whitz uses pgvector",
                content="Whitz uses pgvector",
                score=0.9,
                metadata={"locator": "L1-L10"},
            ),
            EvidenceItem(
                citation_id="S2",
                source_type="memory",
                source_id="m1",
                chunk_id="c2",
                title="pref",
                subtitle="mem-1",
                snippet="User prefers Python",
                content="User prefers Python",
                score=0.8,
                metadata={"locator": "mem-1"},
            ),
        ]
    )

    good = verify_citations("系统采用 pgvector [S1]，并参考偏好 [2]，详情见 [文档](https://example.com)。", reg)
    assert good.is_consistent is True
    assert good.valid_ids == ["S1", "S2"]
    assert good.invalid_ids == []

    bad = verify_citations("根据报告 [S1] 和 [S5] 以及 [9] 得出结论。", reg)
    assert bad.is_consistent is False
    assert bad.valid_ids == ["S1"]
    assert bad.invalid_ids == ["S5", "S9"]
