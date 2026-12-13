from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

from app.core.structured_output import invoke_structured
from app.rag.query_rewriter import QueryRewriteOutput, build_query_plan
from whitz_rag.types import RagScope


class _DemoSchema(BaseModel):
    queries: list[str] = Field(default_factory=list)
    score: int = 0


class _NativeStructuredLLM:
    def with_structured_output(self, schema: type[BaseModel]):
        class _Runner:
            async def ainvoke(self, _messages):
                return schema(queries=["pgvector hnsw"], score=9)

        return _Runner()


class _FallbackJsonLLM:
    def with_structured_output(self, _schema: type[BaseModel]):
        raise NotImplementedError("provider does not support json_schema")

    async def ainvoke(self, _messages):
        return AIMessage(content='好的，结果如下：{"queries": ["fallback query"], "score": 7}')


class _NoStructuredMethodLLM:
    async def ainvoke(self, _messages):
        return AIMessage(content='{"queries": ["plain json"], "sources": ["file"]}')


@pytest.mark.asyncio
async def test_invoke_structured_native_and_fallback() -> None:
    parsed, used_native = await invoke_structured(_NativeStructuredLLM(), [HumanMessage(content="test")], _DemoSchema)
    assert used_native is True
    assert parsed is not None
    assert parsed.queries == ["pgvector hnsw"]
    assert parsed.score == 9

    fb_parsed, fb_native = await invoke_structured(_FallbackJsonLLM(), [HumanMessage(content="test")], _DemoSchema)
    assert fb_native is False
    assert fb_parsed is not None
    assert fb_parsed.queries == ["fallback query"]
    assert fb_parsed.score == 7


@pytest.mark.asyncio
async def test_query_rewriter_uses_structured_output_helper() -> None:
    class _FakeRouter:
        def has_configured_model(self) -> bool:
            return True

        def endpoint_for(self, _route: str):
            class _Ep:
                base_url = "https://api.example.com/v1"

            return _Ep()

        async def get_chat_model(self, *_args, **_kwargs):
            return _NoStructuredMethodLLM(), None

    plan = await build_query_plan(
        messages=[
            HumanMessage(content="先聊聊 Whitz 的架构文档"),
            AIMessage(content="Whitz 采用 LangGraph 多智能体架构。"),
            HumanMessage(content="那份文档里怎么讲它的权限隔离？"),
        ],
        rag_scope=RagScope(mode="auto"),
        attachments=[{"file_id": "f1", "attached": True}],
        memory_enabled=True,
        memory_index="user prefs",
        conversation_kind="side",
        router=_FakeRouter(),  # type: ignore[arg-type]
        allow_llm_rewrite=True,
    )
    assert plan.should_prefetch is True
    assert plan.used_llm_rewrite is True
    assert plan.queries == ["plain json"]
    assert "file" in plan.sources
    # Verify schema itself validates properly
    assert QueryRewriteOutput(queries=["a"], sources=["file"]).queries == ["a"]
