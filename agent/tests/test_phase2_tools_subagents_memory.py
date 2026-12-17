from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from app.graph.specialists import SPECIALIST_PROFILES, get_specialist_profile
from app.memory.store import _rrf_fuse_memories
from app.tools.utility_tools import (
    calculate_math,
    csv_analyze,
    datetime_toolkit,
    json_query,
    mermaid_validate,
    regex_extract,
    text_diff,
    unit_convert,
)


@pytest.mark.asyncio
async def test_utility_tools_core_functionality() -> None:
    res_math = json.loads(await calculate_math.ainvoke({"expression": "mean([10, 20, 30]) + sqrt(16)"}))
    assert res_math["result"] == 24.0

    res_unit = json.loads(await unit_convert.ainvoke({"value": 100, "from_unit": "c", "to_unit": "f"}))
    assert res_unit["result"] == 212.0

    res_dt = json.loads(
        await datetime_toolkit.ainvoke(
            {"action": "diff", "dt_str": "2026-12-01T09:00:00", "dt_str_end": "2026-12-08T09:00:00"}
        )
    )
    assert res_dt["days"] == 7
    assert res_dt["business_days"] == 5

    res_json = json.loads(
        await json_query.ainvoke({"json_text": '{"users":[{"name":"Alice"},{"name":"Bob"}]}', "path": "users.*.name"})
    )
    assert res_json["result"] == ["Alice", "Bob"]

    res_csv = json.loads(
        await csv_analyze.ainvoke(
            {"csv_text": "dept,score\nA,10\nA,20\nB,30\n", "group_by": "dept", "metric_column": "score"}
        )
    )
    assert res_csv["row_count"] == 3
    assert res_csv["groups"]["A"]["mean"] == 15.0

    res_diff = json.loads(await text_diff.ainvoke({"old_text": "a\nb\n", "new_text": "a\nc\n"}))
    assert res_diff["added_lines"] == 1
    assert res_diff["removed_lines"] == 1

    res_rx = json.loads(await regex_extract.ainvoke({"pattern": r"\d+", "text": "v1 and v23"}))
    assert res_rx["count"] == 2

    res_mmd = json.loads(await mermaid_validate.ainvoke({"diagram": "flowchart TD\n  A[Start] --> B[End]"}))
    assert res_mmd["valid"] is True


def test_expanded_specialist_roster() -> None:
    for role in ("researcher", "coder", "analyst", "writer", "reviewer", "custom"):
        assert role in SPECIALIST_PROFILES
        prof = get_specialist_profile(role)
        assert prof.role == role
        assert prof.max_iterations >= 6


def test_smart_memory_time_decay_and_expiry_filter() -> None:
    now = datetime.now(timezone.utc)
    fresh = {
        "id": "m-fresh",
        "content": "prefer concise Chinese",
        "importance": 5,
        "updated_at": now.isoformat(),
    }
    stale = {
        "id": "m-stale",
        "content": "old note",
        "importance": 2,
        "updated_at": (now - timedelta(days=180)).isoformat(),
    }
    expired = {
        "id": "m-expired",
        "content": "flight yesterday",
        "importance": 4,
        "expires_at": (now - timedelta(hours=2)).isoformat(),
    }
    fused = _rrf_fuse_memories([[stale, fresh, expired]])
    ids = [r["id"] for r in fused]
    assert "m-expired" not in ids
    assert ids[0] == "m-fresh"
