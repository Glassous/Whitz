from typing import TypedDict

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, StateGraph
from langgraph.types import Command

from app.tools import settings_tool


class State(TypedDict):
    result: dict


@pytest.mark.asyncio
@pytest.mark.parametrize("confirm", [True, False])
async def test_mixed_settings_resume_without_repeating_changes(monkeypatch, confirm):
    applied = set()
    requests = [
        {"setting": "share_sensitive_check_enabled", "value": True},
        {"setting": "theme", "value": "dark"},
        {"setting": "timezone", "value": "Asia/Tokyo"},
    ]

    async def submit(change):
        key = change["setting"]
        if key == "share_sensitive_check_enabled" and not change.get("approved"):
            return {
                "status": "approval_required",
                "reason": "可能消耗额度",
                "target": None,
                "value": True,
            }
        applied.add((key, change["operation_id"]))
        return {"status": "applied", "scope": "account"}

    monkeypatch.setattr(settings_tool, "_submit", submit)

    async def execute(_state):
        result = await settings_tool.execute_setting_changes(
            {"changes": requests}, user_id="user", run_id="run", call_id="call"
        )
        return {"result": result}

    graph = StateGraph(State)
    graph.add_node("settings", execute)
    graph.add_edge(START, "settings")
    compiled = graph.compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "settings"}}

    first = await compiled.ainvoke({"result": {}}, config)
    local = first["__interrupt__"][0].value
    assert local["tool"] == "apply_chat_setting"
    assert local["value"] == "dark"
    assert [key for key, _ in applied] == ["timezone"]

    second = await compiled.ainvoke(
        Command(resume={"choice": "local_applied", "request_id": local["call_id"]}), config
    )
    review = second["__interrupt__"][0].value
    assert review["tool"] == "change_settings"
    assert "可能消耗额度" in review["preview"]
    assert len(applied) == 1

    completed = await compiled.ainvoke(
        Command(resume={"choice": "once" if confirm else "deny", "request_id": review["call_id"]}), config
    )
    results = completed["result"]["results"]
    assert [item["status"] for item in results] == ["applied" if confirm else "cancelled", "applied", "applied"]
    assert sorted(key for key, _ in applied) == (
        ["share_sensitive_check_enabled", "timezone"] if confirm else ["timezone"]
    )
