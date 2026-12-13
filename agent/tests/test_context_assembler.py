from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.cache.context_assembler import ContextAssembler, classify_message_trust


def test_context_assembler_preserves_kv_prefix_and_reports_trust_and_budget() -> None:
    assembler = ContextAssembler()
    sys_msg = SystemMessage(id="whitz-system-context", content="Static system prompt")
    kv_init = HumanMessage(
        id="whitz-kv-init-context",
        content="<user_context>user=alice</user_context>",
        additional_kwargs={"whitz_kv_context_block": True},
    )

    messages = [
        sys_msg,
        kv_init,
        HumanMessage(content="第一轮问题 " + ("详细背景" * 120)),
        AIMessage(content="第一轮回答 " + ("分析内容" * 120)),
        HumanMessage(content="第二轮问题"),
        AIMessage(content="", tool_calls=[{"id": "tc1", "name": "web_extract", "args": {"url": "https://a.com"}}]),
        ToolMessage(
            tool_call_id="tc1",
            name="web_extract",
            content='<untrusted_tool_result source="web_extract">' + ("A" * 1500) + "</untrusted_tool_result>",
        ),
        AIMessage(content="第二轮回答"),
        HumanMessage(content="最新一轮问题"),
    ]

    prepared, report = assembler.assemble(
        messages,
        recent_keep=2,
        old_tool_char_limit=200,
        max_prompt_tokens=2200,
        max_verbatim_messages=4,
    )

    # Pinned KV prefix must remain at indices 0 and 1, byte-identical
    assert prepared[0].id == "whitz-system-context"
    assert prepared[1].id == "whitz-kv-init-context"
    assert report.kv_prefix_preserved is True
    assert report.prefix_tokens > 0
    assert report.folded_tool_messages >= 1
    assert report.dropped_turns >= 1
    assert "system_trusted" in report.trust_breakdown
    assert "user_trusted" in report.trust_breakdown
    # Latest turn is always retained
    assert any(isinstance(m, HumanMessage) and m.content == "最新一轮问题" for m in prepared)


def test_classify_message_trust_levels() -> None:
    assert classify_message_trust(SystemMessage(content="sys")) == "system_trusted"
    assert classify_message_trust(HumanMessage(content="hi")) == "user_trusted"
    assert (
        classify_message_trust(
            HumanMessage(content="<rag_prefetch>doc</rag_prefetch>", additional_kwargs={"whitz_kv_context_block": True})
        )
        == "retrieved_semi_trusted"
    )
    assert (
        classify_message_trust(
            ToolMessage(tool_call_id="1", name="web_extract", content="<untrusted_tool_result>x</untrusted_tool_result>")
        )
        == "external_untrusted"
    )
