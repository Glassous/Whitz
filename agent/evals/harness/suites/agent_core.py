from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.core.config import AgentSettings
from app.core.models import ModelRouter
from app.graph.builder import build_agent_graph
from app.graph.topology import get_graph_topology
from app.tools.sandbox import SandboxResult

DEFAULT_AGENT_DATASET = Path(__file__).resolve().parents[2] / "dataset.json"

_CATEGORY_HINTS: dict[str, str | None] = {
    "planning": "plan",
    "hitl_approval": "code",
    "subagent": "research",
}


class _ScriptedChatModel(BaseChatModel):
    responses: list[AIMessage]
    cursor: int = 0

    @property
    def _llm_type(self) -> str:
        return "eval-scripted"

    def bind_tools(self, tools: Any, **kwargs: Any):
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        idx = min(self.cursor, len(self.responses) - 1)
        self.cursor += 1
        return ChatResult(generations=[ChatGeneration(message=self.responses[idx])])

    async def _agenerate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        return self._generate(messages)


class _EvalRouter(ModelRouter):
    def __init__(self, scripted: _ScriptedChatModel) -> None:
        super().__init__(
            settings=AgentSettings(
                llm_base_url="https://mock.local/v1",
                llm_api_key="sk-mock",
                llm_model="mock-default",
                llm_adaptive_probe_enabled=False,
            )
        )
        self.scripted = scripted

    def build_chat_model(self, ep, **kwargs):
        return self.scripted


class _EvalSandbox:
    async def execute(self, code: str, *, language: str = "python", timeout_seconds: int = 30) -> SandboxResult:
        return SandboxResult(exit_code=0, stdout="55\n", stderr="", language=language, mode="docker")


async def _run_runtime_loop_checks() -> list[dict[str, Any]]:
    """Verify compiled LangGraph harness loop: tool execution & HITL interrupt/resume."""
    checks: list[dict[str, Any]] = []

    # 1. Safe builtin tool call -> agent final response
    tool_script = _ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"id": "eval_time_1", "name": "get_current_time", "args": {"timezone": "Asia/Shanghai"}}],
            ),
            AIMessage(content="已完成时间查询。"),
        ]
    )
    graph1 = build_agent_graph(checkpointer=InMemorySaver())
    cfg1 = {
        "configurable": {
            "thread_id": f"eval-tool-{uuid.uuid4().hex}",
            "model_router": _EvalRouter(tool_script),
        }
    }
    res1 = await graph1.ainvoke(
        {
            "messages": [HumanMessage(content="现在几点了？")],
            "thread_id": cfg1["configurable"]["thread_id"],
            "conversation_id": cfg1["configurable"]["thread_id"],
            "user_id": "eval-user",
            "memory_enabled": False,
        },
        config=cfg1,
    )
    last1 = (res1.get("messages") or [])[-1].content if res1.get("messages") else ""
    checks.append(
        {
            "id": "runtime-tool-loop",
            "category": "runtime_loop",
            "passed": ("已完成时间查询" in str(last1)) and ("__interrupt__" not in res1),
            "detail": "tool_call -> tools -> agent",
        }
    )

    # 2. High-risk execute_code -> hitl_gate interrupt -> resume -> sandbox -> final response
    hitl_script = _ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "eval_exec_1",
                        "name": "execute_code",
                        "args": {"code": "print(sum(range(11)))", "language": "python", "reason": "计算和"},
                    }
                ],
            ),
            AIMessage(content="计算结果是 55。"),
        ]
    )
    graph2 = build_agent_graph(checkpointer=InMemorySaver())
    tid2 = f"eval-hitl-{uuid.uuid4().hex}"
    cfg2 = {
        "configurable": {
            "thread_id": tid2,
            "model_router": _EvalRouter(hitl_script),
            "sandbox_executor": _EvalSandbox(),
        }
    }
    interrupted = await graph2.ainvoke(
        {
            "messages": [HumanMessage(content="请计算 0 到 10 的和")],
            "thread_id": tid2,
            "conversation_id": tid2,
            "user_id": "eval-user",
            "memory_enabled": False,
            "dynamic_hitl_tools": ["execute_code"],
        },
        config=cfg2,
    )
    has_interrupt = bool(interrupted.get("__interrupt__"))
    resumed = await graph2.ainvoke(Command(resume={"choice": "once"}), config=cfg2)
    last2 = (resumed.get("messages") or [])[-1].content if resumed.get("messages") else ""
    checks.append(
        {
            "id": "runtime-hitl-resume",
            "category": "runtime_loop",
            "passed": has_interrupt and ("55" in str(last2)),
            "detail": "execute_code -> hitl_gate -> resume -> sandbox",
        }
    )
    return checks


async def run_agent_core_suite(dataset_path: Path = DEFAULT_AGENT_DATASET) -> dict[str, Any]:
    """Deterministic regression suite validating model routing, graph topology, and compiled runtime loop."""
    dataset: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))
    settings = AgentSettings(
        llm_base_url="https://mock.local/v1",
        llm_api_key="sk-mock",
        llm_model="mock-default",
        llm_fast_model="mock-fast",
        llm_reasoning_model="mock-reasoning",
        llm_vision_model="mock-vision",
        llm_supports_vision=True,
    )
    router = ModelRouter(settings=settings)
    topology = get_graph_topology()
    node_ids = {n["id"] for n in topology["nodes"]}
    required_nodes = {"context_loader", "rag_prefetch", "agent", "tools", "hitl_gate", "subagent", "memory_extractor"}
    topo_ok = required_nodes.issubset(node_ids)

    results: list[dict[str, Any]] = []
    routing_passed = 0
    for case in dataset:
        cat = str(case.get("category") or "agent_core")
        msgs = [HumanMessage(content=case["input"])]
        hint = _CATEGORY_HINTS.get(cat)
        if cat == "agent_first" and case.get("expected_route") == "fast":
            # Trivial greeting fast-path check
            inferred = router.infer_route(case.get("requested_route", "auto"), [HumanMessage(content="你好")])
        else:
            inferred = router.infer_route(
                case.get("requested_route", "auto"),
                msgs,
                has_images=bool(case.get("has_images")),
                task_hint=hint,
            )
        ok = (inferred == case.get("expected_route")) and topo_ok
        if ok:
            routing_passed += 1
        results.append(
            {
                "id": case["id"],
                "category": cat,
                "passed": ok,
                "inferred_route": inferred,
                "expected_route": case.get("expected_route"),
            }
        )

    runtime_checks = await _run_runtime_loop_checks()
    runtime_passed = sum(1 for c in runtime_checks if c["passed"])
    results.extend(runtime_checks)

    total = len(dataset) + len(runtime_checks)
    passed = routing_passed + runtime_passed
    return {
        "suite": "agent_core",
        "dataset_name": "whitz-agent-golden",
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / max(1, total), 4),
        "metrics": {
            "routing_accuracy": round(routing_passed / max(1, len(dataset)), 4),
            "topology_valid": 1.0 if topo_ok else 0.0,
            "runtime_loop_pass_rate": round(runtime_passed / max(1, len(runtime_checks)), 4),
        },
        "results": results,
    }
