import pytest

from tests.conftest import auth_header


@pytest.mark.asyncio
async def test_chat_settings_validate_confirm_and_deduplicate(client, register):
    account = await register(email="chat-settings@test.local")
    auth = auth_header(account["access_token"])
    me = (await client.get("/api/users/me", headers=auth)).json()
    path = "/api/internal/settings/change"
    internal = {"x-agent-token": "test-agent-token"}
    timezone = {
        "user_id": me["id"],
        "operation_id": "timezone-1",
        "setting": "timezone",
        "value": "Asia/Tokyo",
    }

    unauthorized = await client.post(path, json=timezone, headers=auth)
    assert unauthorized.status_code == 401
    changed = await client.post(path, json=timezone, headers=internal)
    assert changed.json()["status"] == "applied"
    assert (await client.get("/api/users/me", headers=auth)).json()["timezone"] == "Asia/Tokyo"
    invalid = await client.post(
        path, json={**timezone, "operation_id": "invalid", "value": "invalid-zone"}, headers=internal
    )
    assert invalid.status_code == 422

    newer = await client.post(
        path, json={**timezone, "operation_id": "timezone-2", "value": "UTC"}, headers=internal
    )
    assert newer.json()["status"] == "applied"
    replay = await client.post(path, json=timezone, headers=internal)
    assert replay.json() == changed.json()
    assert (await client.get("/api/users/me", headers=auth)).json()["timezone"] == "UTC"

    consent = {
        "user_id": me["id"],
        "operation_id": "share-check-1",
        "setting": "share_sensitive_check_enabled",
        "value": True,
    }
    pending = await client.post(path, json=consent, headers=internal)
    assert pending.json()["status"] == "approval_required"
    assert (await client.get("/api/users/me", headers=auth)).json()["share_sensitive_check_enabled"] == (
        me["share_sensitive_check_enabled"]
    )
    approved = await client.post(path, json={**consent, "approved": True}, headers=internal)
    assert approved.json()["status"] == "applied"
    assert (await client.get("/api/users/me", headers=auth)).json()["share_sensitive_check_enabled"] is True
