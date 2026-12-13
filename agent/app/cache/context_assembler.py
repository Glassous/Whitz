"""Explicit Context Engineering assembler with trust levels, priorities, token budgets, and KV prefix preservation."""

from __future__ import annotations

import json
import math
import re
from enum import IntEnum
from typing import Any, Literal, Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, Field

from app.core.multimodal import fold_multimodal_message_for_history

ContextTrustLevel = Literal[
    "system_trusted",
    "user_trusted",
    "retrieved_semi_trusted",
    "external_untrusted",
]


class ContextPriority(IntEnum):
    """Explicit priority tiers for context retention under token budget pressure."""

    PINNED_PREFIX = 100
    LATEST_TURN = 90
    RECENT_TURNS = 70
    HISTORY_TURNS = 40
    STALE_TOOL_OUTPUT = 20


class ContextBudgetReport(BaseModel):
    """Diagnostic summary of context assembly, trust breakdown, and budget trimming."""

    total_budget_tokens: int | None = None
    prefix_tokens: int = 0
    kept_tokens: int = 0
    dropped_turns: int = 0
    folded_tool_messages: int = 0
    kv_prefix_preserved: bool = True
    trust_breakdown: dict[str, int] = Field(default_factory=dict)


_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def estimate_message_tokens(msg: BaseMessage) -> int:
    """Fast heuristic token estimator supporting CJK, Latin, tool calls, and multimodal blocks."""
    content = getattr(msg, "content", "")
    media_tokens = 0
    if isinstance(content, list):
        text_parts: list[str] = []
        for b in content:
            if isinstance(b, dict):
                btype = str(b.get("type") or "")
                if btype in ("image_url", "image"):
                    media_tokens += 1000
                elif btype == "file":
                    media_tokens += 2500
                else:
                    text_parts.append(str(b.get("text") or b.get("thinking") or ""))
            else:
                text_parts.append(str(b))
        text = " ".join(text_parts)
    else:
        text = str(content or "")
    cjk = len(_CJK_RE.findall(text))
    other = len(text) - cjk
    tc_overhead = 0
    if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
        tc_overhead = len(json.dumps(msg.tool_calls, ensure_ascii=False, default=str)) // 3
    return max(4, int(math.ceil(cjk * 0.72 + other * 0.28)) + tc_overhead + media_tokens + 6)


def classify_message_trust(
    msg: BaseMessage,
    *,
    system_context_msg_id: str = "whitz-system-context",
    kv_init_context_msg_id: str = "whitz-kv-init-context",
) -> ContextTrustLevel:
    """Classify a LangChain message into a declarative trust level for context governance."""
    msg_id = getattr(msg, "id", None)
    if isinstance(msg, SystemMessage) or msg_id in (system_context_msg_id, kv_init_context_msg_id):
        return "system_trusted"
    if isinstance(msg, ToolMessage):
        content = msg.content if isinstance(msg.content, str) else ""
        if "<untrusted_tool_result" in content:
            return "external_untrusted"
        return "retrieved_semi_trusted"
    if isinstance(msg, HumanMessage):
        add_kw = getattr(msg, "additional_kwargs", None) or {}
        if add_kw.get("whitz_kv_context_block"):
            content = msg.content if isinstance(msg.content, str) else ""
            if "<rag_prefetch>" in content or "<rag_low_confidence>" in content:
                return "retrieved_semi_trusted"
            return "system_trusted"
        return "user_trusted"
    return "system_trusted"


class ContextAssembler:
    """Priority- and trust-aware context assembler that strictly preserves KV prefix cache layers."""

    def __init__(
        self,
        *,
        system_context_msg_id: str = "whitz-system-context",
        kv_init_context_msg_id: str = "whitz-kv-init-context",
    ) -> None:
        self.system_context_msg_id = system_context_msg_id
        self.kv_init_context_msg_id = kv_init_context_msg_id

    def assemble(
        self,
        messages: Sequence[Any],
        *,
        recent_keep: int = 8,
        old_tool_char_limit: int = 600,
        max_prompt_tokens: int | None = None,
        max_verbatim_messages: int | None = None,
    ) -> tuple[list[BaseMessage], ContextBudgetReport]:
        """Assemble messages under token & verbatim limits while keeping pinned KV prefix intact."""
        sys_msg: SystemMessage | None = None
        kv_init_msg: BaseMessage | None = None
        non_sys: list[BaseMessage] = []
        for m in messages:
            if isinstance(m, SystemMessage):
                if getattr(m, "id", None) == self.system_context_msg_id or sys_msg is None:
                    sys_msg = m
            elif getattr(m, "id", None) == self.kv_init_context_msg_id:
                kv_init_msg = m
            else:
                non_sys.append(m)

        # Priority tier STALE_TOOL_OUTPUT: fold oversized ToolMessages older than `recent_keep`
        folded_tool_count = 0
        cutoff = max(0, len(non_sys) - recent_keep)
        folded_non_sys: list[BaseMessage] = []
        for idx, m in enumerate(non_sys):
            if (
                idx < cutoff
                and isinstance(m, ToolMessage)
                and isinstance(m.content, str)
                and len(m.content) > old_tool_char_limit
            ):
                folded_tool_count += 1
                folded = m.content[:old_tool_char_limit] + f"\n... [历史工具输出已折叠，原长 {len(m.content)} 字符]"
                folded_non_sys.append(
                    ToolMessage(
                        content=folded,
                        tool_call_id=m.tool_call_id,
                        name=m.name,
                        status=getattr(m, "status", "success"),
                        id=m.id,
                    )
                )
            else:
                folded_non_sys.append(m)

        # Group into turn-aligned blocks so tool_call / ToolMessage / ephemeral visual observations never split
        turns: list[list[BaseMessage]] = []
        for m in folded_non_sys:
            add_kw = getattr(m, "additional_kwargs", None) or {}
            is_ephemeral = isinstance(m, HumanMessage) and bool(
                add_kw.get("whitz_ephemeral_media") or add_kw.get("whitz_kv_context_block")
            )
            if (isinstance(m, HumanMessage) and not is_ephemeral) or not turns:
                turns.append([m])
            else:
                turns[-1].append(m)

        # Fold heavy multimodal / oversized inline document blocks in OLDER turns
        for turn_idx in range(max(0, len(turns) - 1)):
            turns[turn_idx] = [
                fold_multimodal_message_for_history(m) if isinstance(m, HumanMessage) else m
                for m in turns[turn_idx]
            ]
        if turns:
            latest = turns[-1]
            ephemeral_indices = [
                i
                for i, m in enumerate(latest)
                if isinstance(m, HumanMessage)
                and bool((getattr(m, "additional_kwargs", None) or {}).get("whitz_ephemeral_media"))
            ]
            if len(ephemeral_indices) > 2:
                to_fold = set(ephemeral_indices[:-2])
                turns[-1] = [
                    fold_multimodal_message_for_history(m) if (i in to_fold and isinstance(m, HumanMessage)) else m
                    for i, m in enumerate(latest)
                ]

        # Priority tier PINNED_PREFIX: reserve prefix budget first
        sys_tokens = estimate_message_tokens(sys_msg) if sys_msg is not None else 0
        kv_init_tokens = estimate_message_tokens(kv_init_msg) if kv_init_msg is not None else 0
        prefix_tokens = sys_tokens + kv_init_tokens
        budget = max(2000, int(max_prompt_tokens) - sys_tokens) if max_prompt_tokens else None
        msg_cap = max(2, int(max_verbatim_messages)) if max_verbatim_messages else None

        # Priority tiers LATEST_TURN -> RECENT_TURNS -> HISTORY_TURNS
        kept_turns: list[list[BaseMessage]] = []
        used_tokens = 0
        used_msgs = 0
        dropped_turns = 0

        for idx in range(len(turns) - 1, -1, -1):
            turn = turns[idx]
            is_latest_turn = idx == len(turns) - 1
            if is_latest_turn and budget is not None:
                turn_tokens = sum(estimate_message_tokens(m) for m in turn)
                if turn_tokens > budget and len(turn) > 4:
                    compact_turn: list[BaseMessage] = []
                    tail_keep = max(0, len(turn) - 4)
                    for m_i, m in enumerate(turn):
                        if (
                            m_i < tail_keep
                            and isinstance(m, ToolMessage)
                            and isinstance(m.content, str)
                            and len(m.content) > 400
                        ):
                            folded_tool_count += 1
                            compact_turn.append(
                                ToolMessage(
                                    content=m.content[:400]
                                    + f"\n... [同轮较早工具结果已压缩，原长 {len(m.content)} 字符]",
                                    tool_call_id=m.tool_call_id,
                                    name=m.name,
                                    status=getattr(m, "status", "success"),
                                    id=m.id,
                                )
                            )
                        else:
                            compact_turn.append(m)
                    turn = compact_turn

            turn_tokens = sum(estimate_message_tokens(m) for m in turn)
            if not is_latest_turn:
                if msg_cap is not None and used_msgs + len(turn) > msg_cap:
                    dropped_turns = idx + 1
                    break
                if budget is not None and used_tokens + turn_tokens > budget:
                    dropped_turns = idx + 1
                    break
            kept_turns.append(turn)
            used_tokens += turn_tokens
            used_msgs += len(turn)

        kept_turns.reverse()
        windowed: list[BaseMessage] = [m for turn in kept_turns for m in turn]

        # Guard against leading orphaned ToolMessages
        while windowed and isinstance(windowed[0], ToolMessage):
            windowed.pop(0)

        prepared: list[BaseMessage] = []
        if sys_msg is not None:
            prepared.append(sys_msg)
        if kv_init_msg is not None:
            prepared.append(kv_init_msg)
        prepared.extend(windowed)

        trust_breakdown: dict[str, int] = {}
        total_kept_tokens = 0
        for m in prepared:
            t_lvl = classify_message_trust(
                m,
                system_context_msg_id=self.system_context_msg_id,
                kv_init_context_msg_id=self.kv_init_context_msg_id,
            )
            toks = estimate_message_tokens(m)
            trust_breakdown[t_lvl] = trust_breakdown.get(t_lvl, 0) + toks
            total_kept_tokens += toks

        report = ContextBudgetReport(
            total_budget_tokens=int(max_prompt_tokens) if max_prompt_tokens else None,
            prefix_tokens=prefix_tokens,
            kept_tokens=total_kept_tokens,
            dropped_turns=dropped_turns,
            folded_tool_messages=folded_tool_count,
            kv_prefix_preserved=True,
            trust_breakdown=trust_breakdown,
        )
        return prepared, report


DEFAULT_CONTEXT_ASSEMBLER = ContextAssembler()
