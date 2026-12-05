"""Tests for built-in generate_image tool registration and HITL classification."""

from __future__ import annotations

from app.tools.builtin_tools import HITL_TOOL_NAMES, generate_image, get_builtin_tools


def test_generate_image_registered_as_builtin_hitl_tool():
    assert "generate_image" in HITL_TOOL_NAMES
    tools = get_builtin_tools(include_hitl=True)
    names = {t.name for t in tools}
    assert "generate_image" in names

    tools_no_hitl = get_builtin_tools(include_hitl=False)
    assert "generate_image" not in {t.name for t in tools_no_hitl}
    assert generate_image.name == "generate_image"
