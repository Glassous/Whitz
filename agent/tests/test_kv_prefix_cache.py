from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import runner
from app.cache.kv_prefix import (
    MISSING_SECTION_SEMANTICS_RULE,
    ContextSnapshot,
    KvSessionState,
    KvSessionStore,
    build_append_only_compaction_instruction,
    compute_longest_common_prefix_ratio,
    format_sent_at,
    prepend_sent_at_to_message,
)
from app.core.config import AgentSettings
from app.core.models import ModelRouter
from app.graph.builder import (
    KV_INIT_CONTEXT_MSG_ID,
    SYSTEM_CONTEXT_MSG_ID,
    _prepare_llm_messages,
    build_static_system_prompt,
)
from tests.conftest import FakeRedis
from tests.test_graph_and_runner import ScriptedChatModel


def test_static_system_prompt_excludes_dynamic_clock_and_state() -> None:
    prompt = build_static_system_prompt(
        {
            "conversation_kind": "main",
            "assistant_name": "Whitz",
            "persona": "架构师",
            "pinned_memories": "用户偏好 Python",
            "rolling_summary": "正在优化缓存",
            "attachments": [{"file_id": "f1", "filename": "a.py"}],
            "timezone": "Asia/Shanghai",
        },
        {},
    )
    assert "## 当前时间" not in prompt
    assert "a.py" not in prompt
    assert "用户偏好 Python" not in prompt
    assert "正在优化缓存" not in prompt
    assert "缺段语义规范" in prompt
    assert MISSING_SECTION_SEMANTICS_RULE in prompt


def test_dynamic_state_sync_four_strategies_and_periodic_refresh() -> None:
    snap0 = ContextSnapshot.from_state(
        {
            "timezone": "Asia/Shanghai",
            "persona": "严谨工程师",
            "attachments": [
                {"file_id": "f1", "filename": "spec.md", "size_bytes": 1024},
                {"file_id": "f2", "filename": "main.py", "size_bytes": 2048},
            ],
            "rag_scope": {"mode": "all"},
        },
        {},
    )
    init_rendered = snap0.render_initial_context()
    assert "<user_context>" in init_rendered
    assert "<context>" in init_rendered
    assert "spec.md" in init_rendered

    # Strategy 1 (row-level diff) + Strategy 2 (short field) + Strategy 3 (field-level cleared)
    snap1 = ContextSnapshot.from_state(
        {
            "timezone": "America/New_York",
            "persona": "",
            "attachments": [
                {"file_id": "f1", "filename": "spec.md", "size_bytes": 1024},
                {"file_id": "f2", "filename": "main.py", "size_bytes": 2048},
                {"file_id": "f3", "filename": "cache.py", "size_bytes": 512},
            ],
            "rag_scope": {"mode": "files_only"},
        },
        {},
    )
    delta1, cur = snap0.compute_delta(snap1, refresh_interval=4, refresh_bytes=16384)
    assert "<user_context_update>" in delta1
    assert '<persona cleared="true"/>' in delta1
    assert "<timezone>America/New_York</timezone>" in delta1
    assert "<attachments_diff>" in delta1
    assert "<added>" in delta1 and "cache.py" in delta1
    assert 'mode="files_only"' in delta1
    assert cur.diff_count_since_refresh == 1

    # Periodic full refresh on the 4th diff
    cur.diff_count_since_refresh = 4
    snap2 = ContextSnapshot.from_state(
        {
            "timezone": "America/New_York",
            "persona": "",
            "attachments": [
                {"file_id": "f1", "filename": "spec.md", "size_bytes": 1024},
                {"file_id": "f3", "filename": "cache.py", "size_bytes": 512},
                {"file_id": "f4", "filename": "test.py", "size_bytes": 256},
            ],
            "rag_scope": {"mode": "files_only"},
        },
        {},
    )
    delta_refresh, cur_after = cur.compute_delta(snap2, refresh_interval=4, refresh_bytes=16384)
    assert "<attachments>" in delta_refresh
    assert "<attachments_diff>" not in delta_refresh
    assert cur_after.diff_count_since_refresh == 0

    # Strategy 4 (empty tag notification when cleared)
    snap_empty = ContextSnapshot.from_state(
        {
            "timezone": "America/New_York",
            "persona": "",
            "attachments": [],
            "rag_scope": {"mode": "files_only"},
        },
        {},
    )
    delta_empty, _ = cur_after.compute_delta(snap_empty)
    assert '<attachments cleared="true"/>' in delta_empty


def test_sent_at_formatting_and_lcp_prefix_stability() -> None:
    dt = datetime(2026, 12, 6, 0, 15, tzinfo=timezone.utc)
    tag = format_sent_at(dt, tz_name="Asia/Shanghai")
    assert tag.startswith("<sent_at>2026-12-06 08:15")
    assert tag.endswith("</sent_at>")

    sys_msg = SystemMessage(id=SYSTEM_CONTEXT_MSG_ID, content="STATIC_SYS_" + ("x" * 600))
    init_msg = HumanMessage(id=KV_INIT_CONTEXT_MSG_ID, content="<user_context>tz=Asia/Shanghai</user_context>")
    h1 = prepend_sent_at_to_message(HumanMessage(content="第一轮问题"), tag)
    a1 = AIMessage(content="第一轮回答")

    turn1 = _prepare_llm_messages([sys_msg, init_msg, h1])
    h2 = prepend_sent_at_to_message(HumanMessage(content="第二轮追问"), format_sent_at(dt, tz_name="Asia/Shanghai"))
    turn2 = _prepare_llm_messages([sys_msg, init_msg, h1, a1, h2])

    assert turn1[0].content == turn2[0].content
    assert turn1[1].content == turn2[1].content
    assert compute_longest_common_prefix_ratio(turn1, turn2) > 0.75


@pytest.mark.asyncio
async def test_session_thinking_lock_prevents_mid_session_flip(monkeypatch) -> None:
    router = ModelRouter(
        settings=AgentSettings(
            llm_base_url="https://mock.local/v1",
            llm_api_key="sk-mock",
            llm_model="mock-gpt",
            llm_thinking_mode="auto",
            kv_lock_thinking_per_session=True,
        )
    )
    # Without lock, trivial greeting turns thinking OFF
    t_unlocked, _, reason_unlocked = await router.resolve_thinking_decision(
        "auto",
        [HumanMessage(content="好的")],
    )
    assert t_unlocked is False
    assert reason_unlocked != "kv_session_locked"

    # With session lock=True, trivial greeting MUST keep thinking ON
    t_locked, _, reason_locked = await router.resolve_thinking_decision(
        "auto",
        [HumanMessage(content="好的")],
        locked_thinking=True,
        locked_route="default",
    )
    assert t_locked is True
    assert reason_locked == "kv_session_locked"


@pytest.mark.asyncio
async def test_runner_persists_kv_session_and_sorts_tools(monkeypatch) -> None:
    redis = FakeRedis()
    checkpointer = InMemorySaver()
    seen_thinking: list[bool | None] = []
    seen_tool_names: list[list[str]] = []

    class RecordingModel(ScriptedChatModel):
        def bind_tools(self, tools, **kwargs):
            seen_tool_names.append([t.name for t in tools])
            return self

    class RecordingRouter(ModelRouter):
        def __init__(self, scripted: RecordingModel) -> None:
            super().__init__(
                settings=AgentSettings(
                    llm_base_url="https://mock.local/v1",
                    llm_api_key="sk-mock",
                    llm_model="mock-gpt",
                    llm_thinking_mode="auto",
                    llm_adaptive_probe_enabled=False,
                    kv_cache_enabled=True,
                    kv_lock_thinking_per_session=True,
                )
            )
            self.scripted = scripted

        def build_chat_model(self, ep, **kwargs):
            seen_thinking.append(kwargs.get("thinking_enabled"))
            return self.scripted

    scripted = RecordingModel(
        responses=[
            AIMessage(content="这是架构分析结果。"),
            AIMessage(content="不客气，随时沟通。"),
        ]
    )
    monkeypatch.setattr(runner, "ModelRouter", lambda *a, **kw: RecordingRouter(scripted))

    conv_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    settings = AgentSettings(
        internal_mcp_base_url="",
        kv_cache_enabled=True,
        kv_lock_thinking_per_session=True,
    )

    # Turn 1: complex question -> thinking=True locked
    meta1 = await runner.execute_run(
        uuid.uuid4().hex,
        {
            "thread_id": f"th-{conv_id}",
            "conversation_id": conv_id,
            "user_id": user_id,
            "input": "请详细分析高并发分布式缓存架构设计权衡",
            "model_route": "auto",
            "timezone": "Asia/Shanghai",
        },
        redis=redis,
        checkpointer=checkpointer,
        settings=settings,
    )
    assert meta1["status"] == "completed"

    # Turn 2: trivial greeting -> stays locked at thinking=True
    meta2 = await runner.execute_run(
        uuid.uuid4().hex,
        {
            "thread_id": f"th-{conv_id}",
            "conversation_id": conv_id,
            "user_id": user_id,
            "input": "好的",
            "model_route": "auto",
            "timezone": "Asia/Shanghai",
            "conversation_history": [
                {"role": "user", "content": "请详细分析高并发分布式缓存架构设计权衡", "sent_at": "2026-12-06T00:00:00+08:00"},
                {"role": "assistant", "content": "这是架构分析结果。"},
            ],
        },
        redis=redis,
        checkpointer=checkpointer,
        settings=settings,
    )
    assert meta2["status"] == "completed"
    # Filter out isolated background memory_extractor calls (which pass thinking_enabled=None)
    main_thinking = [x for x in seen_thinking if x is not None]
    assert main_thinking == [True, True]
    assert len(seen_tool_names) == 2
    assert seen_tool_names[0] == sorted(seen_tool_names[0])
    assert seen_tool_names[0] == seen_tool_names[1]

    store = KvSessionStore(redis)
    saved = await store.load(conv_id)
    assert saved.locked_thinking is True
    assert saved.turn_count == 2


def test_compaction_instruction_forbids_tools_and_state_repetition() -> None:
    instr = build_append_only_compaction_instruction(keep_recent_turns=3)
    assert "<compaction_instruction>" in instr
    assert "严禁调用任何工具" in instr
    assert "倒数第 3 轮之前" in instr
