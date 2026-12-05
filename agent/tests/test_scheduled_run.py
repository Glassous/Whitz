from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from app.core.config import AgentSettings
from app.core.models import ModelRouter
from app.graph.builder import build_agent_graph


class CapturingChatModel(BaseChatModel):
    responses: list[AIMessage]
    bound_tool_names: list[str] = []
    cursor: int = 0

    @property
    def _llm_type(self) -> str:
        return "capturing"

    def bind_tools(self, tools: Any, **kwargs: Any):
        self.bound_tool_names = [t.name for t in tools]
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        idx = min(self.cursor, len(self.responses) - 1)
        self.cursor += 1
        return ChatResult(generations=[ChatGeneration(message=self.responses[idx])])

    async def _agenerate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        return self._generate(messages)


class FakeRouter(ModelRouter):
    def __init__(self, model: CapturingChatModel) -> None:
        super().__init__(
            settings=AgentSettings(
                llm_base_url="https://mock.local/v1",
                llm_api_key="sk-mock",
                llm_model="mock-gpt",
                llm_adaptive_probe_enabled=False,
            )
        )
        self.model = model

    def build_chat_model(self, ep, **kwargs):
        return self.model


@pytest.mark.asyncio
async def test_unattended_mode_omits_hitl_tools_and_blocks_hitl_gate():
    checkpointer = InMemorySaver()
    # Even if a model hallucinates a call to clarify, hitl_gate must NOT interrupt when allow_hitl=False.
    model = CapturingChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call-clarify-1",
                        "name": "clarify",
                        "args": {"question": "请问需要哪一天的？"},
                    }
                ],
            ),
            AIMessage(content="已完成后台定时汇总任务。"),
        ]
    )
    router = FakeRouter(model)
    graph = build_agent_graph(checkpointer=checkpointer)

    config = {
        "configurable": {
            "thread_id": f"sched-{uuid.uuid4().hex[:8]}",
            "user_id": "u1",
            "conversation_id": "c1",
            "allow_hitl": False,
            "model_router": router,
        }
    }
    res = await graph.ainvoke(
        {
            "messages": [{"role": "user", "content": "生成日报"}],
            "allow_hitl": False,
        },
        config=config,
    )
    assert "clarify" not in model.bound_tool_names
    assert "execute_code" not in model.bound_tool_names
    assert "react_to_user_message" not in model.bound_tool_names
    assert res["final_output"] == "已完成后台定时汇总任务。"
    tool_msgs = [m for m in res["messages"] if getattr(m, "name", None) == "clarify"]
    assert len(tool_msgs) == 1
    parsed = json.loads(tool_msgs[0].content)
    assert parsed["status"] == "blocked"


@pytest.mark.asyncio
async def test_scheduled_run_readonly_memory_omits_write_tools_and_blocks_extract():
    from app.runner import _maybe_dispatch_async_memory_extract

    checkpointer = InMemorySaver()
    model = CapturingChatModel(
        responses=[
            AIMessage(content="已参考记忆完成定时任务。"),
        ]
    )
    router = FakeRouter(model)
    graph = build_agent_graph(checkpointer=checkpointer)

    config = {
        "configurable": {
            "thread_id": f"sched-ro-{uuid.uuid4().hex[:8]}",
            "user_id": "u1",
            "conversation_id": "c1",
            "allow_hitl": False,
            "memory_enabled": True,
            "memory_write_enabled": False,
            "model_router": router,
        }
    }
    res = await graph.ainvoke(
        {
            "messages": [{"role": "user", "content": "生成日报"}],
            "allow_hitl": False,
            "memory_enabled": True,
            "memory_write_enabled": False,
        },
        config=config,
    )
    assert "memory_search" in model.bound_tool_names
    assert "memory_list" in model.bound_tool_names
    assert "memory_propose" not in model.bound_tool_names
    assert "memory_manage_collection" not in model.bound_tool_names
    assert res["final_output"] == "已参考记忆完成定时任务。"

    class DummyArq:
        def __init__(self) -> None:
            self.jobs: list[tuple[str, dict[str, Any]]] = []

        async def enqueue_job(self, name: str, payload: dict[str, Any], **_kw: Any) -> None:
            self.jobs.append((name, payload))

    arq = DummyArq()
    await _maybe_dispatch_async_memory_extract(
        meta={"status": "completed", "output": "这是一段足够长的定时任务输出内容"},
        payload={
            "input": "请每天定时总结今日工作进展与待办事项",
            "memory_enabled": True,
            "memory_write_enabled": False,
        },
        arq_pool=arq,
    )
    assert arq.jobs == []


@pytest.mark.asyncio
async def test_scheduled_run_skip_memory_omits_all_memory_tools():
    checkpointer = InMemorySaver()
    model = CapturingChatModel(
        responses=[
            AIMessage(content="已不参考记忆完成定时任务。"),
        ]
    )
    router = FakeRouter(model)
    graph = build_agent_graph(checkpointer=checkpointer)

    config = {
        "configurable": {
            "thread_id": f"sched-nomem-{uuid.uuid4().hex[:8]}",
            "user_id": "u1",
            "conversation_id": "c1",
            "allow_hitl": False,
            "memory_enabled": False,
            "memory_write_enabled": False,
            "model_router": router,
        }
    }
    res = await graph.ainvoke(
        {
            "messages": [{"role": "user", "content": "生成日报"}],
            "allow_hitl": False,
            "memory_enabled": False,
            "memory_write_enabled": False,
        },
        config=config,
    )
    assert "memory_search" not in model.bound_tool_names
    assert "memory_list" not in model.bound_tool_names
    assert "memory_propose" not in model.bound_tool_names
    assert "memory_manage_collection" not in model.bound_tool_names
    assert res["final_output"] == "已不参考记忆完成定时任务。"
