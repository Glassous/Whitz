from __future__ import annotations

import re
from typing import Any, Sequence

from pydantic import BaseModel, Field
from whitz_rag.types import EvidenceItem

_CITATION_TAG_RE = re.compile(r"\[([Ss]?\d+)\](?!\()")


class CitationAudit(BaseModel):
    """Audit result verifying whether inline citation markers in an answer match registered sources."""

    referenced_ids: list[str] = Field(default_factory=list)
    valid_ids: list[str] = Field(default_factory=list)
    invalid_ids: list[str] = Field(default_factory=list)
    is_consistent: bool = True


def verify_citations(text: str, registry: CitationRegistry) -> CitationAudit:
    """Verify that inline `[S1]` / `[1]` citations in generated text map to registered citations."""
    if not text:
        return CitationAudit()

    known_ids = {
        str(c.get("citation_id") or "").upper()
        for c in registry.all_citations()
        if c.get("citation_id")
    }
    referenced: list[str] = []
    seen: set[str] = set()
    for match in _CITATION_TAG_RE.finditer(text):
        raw_tok = match.group(1).upper()
        norm_id = raw_tok if raw_tok.startswith("S") else f"S{raw_tok}"
        if norm_id not in seen:
            seen.add(norm_id)
            referenced.append(norm_id)

    valid = [cid for cid in referenced if cid in known_ids]
    invalid = [cid for cid in referenced if cid not in known_ids]
    return CitationAudit(
        referenced_ids=referenced,
        valid_ids=valid,
        invalid_ids=invalid,
        is_consistent=len(invalid) == 0,
    )


class CitationRegistry:
    """Per-run deduplicated citation registry shared across `rag_prefetch`, tools, and subgraphs."""

    def __init__(self) -> None:
        self._by_key: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []

    @classmethod
    def from_serialized(cls, citations: Sequence[dict[str, Any]] | None) -> "CitationRegistry":
        """Rehydrate registry from persisted citation dicts across HITL interrupt/resume."""
        reg = cls()
        for idx, raw in enumerate(citations or (), start=1):
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            cid = str(item.get("citation_id") or f"S{idx}")
            item["citation_id"] = cid
            key = f"{item.get('source_type') or 'unknown'}:{item.get('source_id') or cid}:{item.get('locator') or idx}"
            if key not in reg._by_key:
                reg._by_key[key] = item
                reg._order.append(key)
        return reg

    def register(self, items: Sequence[EvidenceItem]) -> list[dict[str, Any]]:
        """Register EvidenceItems, mutating their `citation_id` to a stable `S{n}` and returning new/updated dicts."""
        registered: list[dict[str, Any]] = []
        for item in items:
            key = item.dedup_key()
            existing = self._by_key.get(key)
            if existing is not None:
                item.citation_id = str(existing["citation_id"])
                if item.score > float(existing.get("score") or 0.0):
                    updated = item.to_citation_dict()
                    updated["citation_id"] = item.citation_id
                    self._by_key[key] = updated
                    existing = updated
                registered.append(existing)
            else:
                cid = f"S{len(self._order) + 1}"
                item.citation_id = cid
                cite_dict = item.to_citation_dict()
                cite_dict["citation_id"] = cid
                self._by_key[key] = cite_dict
                self._order.append(key)
                registered.append(cite_dict)
        return registered

    def all_citations(self) -> list[dict[str, Any]]:
        return [self._by_key[k] for k in self._order if k in self._by_key]

    @property
    def next_index(self) -> int:
        return len(self._order) + 1


def emit_rag_context_event(
    *,
    stage: str,
    citations: list[dict[str, Any]],
    diagnostics: dict[str, Any] | None = None,
) -> None:
    """Emit a live `rag.context` custom event through LangGraph stream writer."""
    try:
        from langgraph.config import get_stream_writer

        writer = get_stream_writer()
        writer(
            {
                "type": "rag.context",
                "stage": stage,
                "citations": citations,
                "diagnostics": diagnostics or {},
            }
        )
    except Exception:
        pass
