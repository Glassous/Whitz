from __future__ import annotations

import json
import pytest
from sqlalchemy import select

from app.db.models import User, UserMcpServer
from app.services import external_mcp
from tests.conftest import auth_header


async def test_external_mcp_ssrf_blocks_private_and_loopback(register, client, monkeypatch):
    reg = await register(email="mcp-ssrf@test.local", display_name="McpSsrf")
    headers = auth_header(reg["access_token"])

    for bad_url in (
        "http://127.0.0.1:8080/mcp",
        "http://localhost:3000/mcp",
        "http://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/mcp",
        "ftp://example.com/mcp",
        "https://user:pass@example.com/mcp",
    ):
        resp = await client.post(
            "/api/mcp-servers",
            json={"name": "Bad", "url": bad_url, "sync_on_create": False},
            headers=headers,
        )
        assert resp.status_code == 400, f"expected 400 for {bad_url}, got {resp.status_code}"

    # DNS resolving to private IP must also be blocked
    monkeypatch.setattr(external_mcp, "_resolve_host_ips", lambda host: ["192.168.1.50"])
    resp = await client.post(
        "/api/mcp-servers",
        json={"name": "PrivateDns", "url": "https://evil-internal.example.com/mcp", "sync_on_create": False},
        headers=headers,
    )
    assert resp.status_code == 400


async def test_external_mcp_crud_encryption_sync_and_tenancy(register, client, db, monkeypatch):
    monkeypatch.setattr(external_mcp, "_resolve_host_ips", lambda host: ["93.184.216.34"])

    seen_auth_headers: list[str] = []

    async def _fake_probe(*, url: str, transport: str = "streamable_http", headers=None, timeout_seconds=None):
        seen_auth_headers.append(str((headers or {}).get("Authorization") or ""))
        return [
            {
                "name": "search_issues",
                "description": "Search GitHub issues",
                "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}},
                "read_only_hint": True,
                "destructive_hint": False,
            },
            {
                "name": "create_issue",
                "description": "Create GitHub issue",
                "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}}},
                "read_only_hint": False,
                "destructive_hint": True,
            },
        ]

    monkeypatch.setattr(external_mcp, "probe_remote_mcp", _fake_probe)

    reg_a = await register(email="mcp-a@test.local", display_name="McpA")
    reg_b = await register(email="mcp-b@test.local", display_name="McpB")
    hdr_a = auth_header(reg_a["access_token"])
    hdr_b = auth_header(reg_b["access_token"])

    # Create with bearer token
    created = await client.post(
        "/api/mcp-servers",
        json={
            "name": "GitHub MCP",
            "slug": "github",
            "transport": "streamable_http",
            "url": "https://mcp.example.com/github",
            "auth_type": "bearer",
            "token": "ghp_super_secret_token_9876",
            "hitl_tools": ["create_issue"],
        },
        headers=hdr_a,
    )
    assert created.status_code == 201, created.text
    data = created.json()
    server_id = data["id"]
    assert data["slug"] == "github"
    assert data["has_credentials"] is True
    assert data["credential_hint"] == "Bearer ••••9876"
    assert "ghp_super_secret_token_9876" not in json.dumps(data)
    assert data["last_status"] == "connected"
    assert [t["name"] for t in data["tools"]] == ["search_issues", "create_issue"]
    assert seen_auth_headers[-1] == "Bearer ghp_super_secret_token_9876"

    # Verify DB stores ciphertext, not plaintext secret
    row = await db.get(UserMcpServer, server_id)
    assert row is not None
    assert row.encrypted_credentials is not None
    assert "ghp_super_secret_token_9876" not in row.encrypted_credentials

    # Internal endpoint exposes decrypted headers to trusted agent worker
    user_a = (await db.execute(select(User).where(User.email == "mcp-a@test.local"))).scalar_one()
    internal_resp = await client.get(
        "/api/internal/mcp/external-configs",
        headers={
            "Authorization": f"Bearer {user_a.agent_api_key}",
            "X-Whitz-Namespace": user_a.agent_namespace,
        },
    )
    assert internal_resp.status_code == 200, internal_resp.text
    servers_cfg = internal_resp.json()["servers"]
    assert len(servers_cfg) == 1
    assert servers_cfg[0]["slug"] == "github"
    assert servers_cfg[0]["headers"]["Authorization"] == "Bearer ghp_super_secret_token_9876"
    assert servers_cfg[0]["hitl_tools"] == ["create_issue"]

    # Patch disabled_tools and toggle enabled
    patched = await client.patch(
        f"/api/mcp-servers/{server_id}",
        json={"disabled_tools": ["create_issue"], "enabled": False},
        headers=hdr_a,
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False
    assert patched.json()["disabled_tools"] == ["create_issue"]

    # Disabled servers are omitted from internal runtime configs
    internal_resp2 = await client.get(
        "/api/internal/mcp/external-configs",
        headers={
            "Authorization": f"Bearer {user_a.agent_api_key}",
            "X-Whitz-Namespace": user_a.agent_namespace,
        },
    )
    assert internal_resp2.status_code == 200
    assert internal_resp2.json()["servers"] == []

    # User B cannot access/sync/delete User A's server
    assert (await client.patch(f"/api/mcp-servers/{server_id}", json={"enabled": True}, headers=hdr_b)).status_code == 404
    assert (await client.post(f"/api/mcp-servers/{server_id}/sync", headers=hdr_b)).status_code == 404
    assert (await client.delete(f"/api/mcp-servers/{server_id}", headers=hdr_b)).status_code == 404

    # Sync & delete by User A
    synced = await client.post(f"/api/mcp-servers/{server_id}/sync", headers=hdr_a)
    assert synced.status_code == 200
    assert synced.json()["last_status"] == "connected"

    deleted = await client.delete(f"/api/mcp-servers/{server_id}", headers=hdr_a)
    assert deleted.status_code == 204
    assert (await client.get("/api/mcp-servers", headers=hdr_a)).json() == []
