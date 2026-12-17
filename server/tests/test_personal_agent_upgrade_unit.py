from __future__ import annotations

from datetime import datetime

import pytest

from app.services import canvas_service, mcp_notify, mcp_templates, proactive_service


def test_mcp_json_snippet_parser() -> None:
    snippet = """
    {
      "mcpServers": {
        "context7": {
          "url": "https://mcp.context7.com/mcp"
        },
        "github": {
          "url": "https://api.githubcopilot.com/mcp/",
          "headers": {
            "Authorization": "Bearer ghp_testtoken123456"
          }
        }
      }
    }
    """
    parsed = mcp_templates.parse_mcp_json_snippet(snippet)
    assert len(parsed) == 2
    by_slug = {x["slug"]: x for x in parsed}
    assert by_slug["context7"]["auth_type"] == "none"
    assert by_slug["context7"]["transport"] == "streamable_http"
    assert by_slug["github"]["auth_type"] == "bearer"
    assert by_slug["github"]["token"] == "ghp_testtoken123456"

    with pytest.raises(ValueError, match="stdio"):
        mcp_templates.parse_mcp_json_snippet('{"mcpServers": {"local": {"command": "npx", "args": ["foo"]}}}')


def test_proactive_quiet_hours_overnight_and_daytime() -> None:
    # Overnight 23:00 - 08:00
    assert proactive_service.is_in_quiet_hours(datetime(2026, 12, 17, 23, 30), "23:00", "08:00") is True
    assert proactive_service.is_in_quiet_hours(datetime(2026, 12, 17, 3, 15), "23:00", "08:00") is True
    assert proactive_service.is_in_quiet_hours(datetime(2026, 12, 17, 14, 0), "23:00", "08:00") is False
    # Daytime 12:00 - 14:00
    assert proactive_service.is_in_quiet_hours(datetime(2026, 12, 17, 13, 0), "12:00", "14:00") is True
    assert proactive_service.is_in_quiet_hours(datetime(2026, 12, 17, 15, 0), "12:00", "14:00") is False


def test_notify_channel_config_encryption_roundtrip() -> None:
    enc, hint = mcp_notify.encrypt_channel_config({"url": "https://api.day.app/mysecretkey1234567890"})
    assert "mysecretkey1234567890" not in enc
    assert "•••" in hint
    dec = mcp_notify.decrypt_channel_config(enc)
    assert dec["url"] == "https://api.day.app/mysecretkey1234567890"


def test_canvas_valid_kinds() -> None:
    assert {"markdown", "html", "code", "mermaid", "svg", "json", "csv"}.issubset(canvas_service.VALID_CANVAS_KINDS)
