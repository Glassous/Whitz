from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import AuditLog, CreditLedger, LlmModel, UsageDaily, User
from app.services import llm_gateway, membership, model_registry, request_guard, usage


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_tier_models(client, admin_headers: dict) -> dict[str, dict]:
    created: dict[str, dict] = {}
    specs = [
        {
            "slug": f"lite-{uuid.uuid4().hex[:6]}",
            "display_name": "Whitz Lite",
            "base_url": "https://lite.example/v1",
            "upstream_model": "lite-v1",
            "api_key": "sk-lite-secret-1234",
            "min_tier": "free",
            "credit_multiplier": 0.5,
            "system_roles": ["default", "fast"],
            "sort_order": 10,
        },
        {
            "slug": f"plus-{uuid.uuid4().hex[:6]}",
            "display_name": "Whitz Plus",
            "base_url": "https://plus.example/v1",
            "upstream_model": "plus-v1",
            "api_key": "sk-plus-secret-5678",
            "min_tier": "plus",
            "credit_multiplier": 1.5,
            "supports_vision": True,
            "system_roles": ["vision"],
            "sort_order": 20,
        },
        {
            "slug": f"pro-{uuid.uuid4().hex[:6]}",
            "display_name": "Whitz Pro Reasoner",
            "base_url": "https://pro.example/v1",
            "upstream_model": "pro-r1",
            "api_key": "sk-pro-secret-9999",
            "min_tier": "pro",
            "credit_multiplier": 2.5,
            "supports_thinking": True,
            "thinking_param_style": "deepseek",
            "system_roles": ["reasoning"],
            "sort_order": 30,
        },
    ]
    for spec in specs:
        r = await client.post("/api/admin/models", json=spec, headers=admin_headers)
        assert r.status_code == 201, r.text
        data = r.json()
        assert data["has_api_key"] is True
        assert "secret" not in json.dumps(data)
        created[spec["min_tier"]] = data
    return created


async def test_admin_model_crud_and_role_exclusivity(client, admin, register):
    admin_token = admin["access_token"]
    admin_hdrs = auth_header(admin_token)

    models = await _create_tier_models(client, admin_hdrs)
    free_id = models["free"]["id"]
    pro_id = models["pro"]["id"]

    # Non-admin cannot access admin models endpoint
    reg = await register("normal-model-user@example.com")
    r_forbidden = await client.get("/api/admin/models", headers=auth_header(reg["access_token"]))
    assert r_forbidden.status_code == 403

    # Moving "default" role to Pro model clears "default" from Free model
    r_patch = await client.patch(
        f"/api/admin/models/{pro_id}",
        json={"system_roles": ["default", "reasoning"], "credit_multiplier": 3.0, "icon": "DeepSeek"},
        headers=admin_hdrs,
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["credit_multiplier"] == 3.0
    assert r_patch.json()["icon"] == "deepseek"
    assert set(r_patch.json()["system_roles"]) == {"default", "reasoning"}

    # Clone provider config including encrypted API key without exposing plaintext
    r_clone = await client.post(
        "/api/admin/models",
        json={
            "slug": f"pro-clone-{uuid.uuid4().hex[:6]}",
            "display_name": "Whitz Pro Clone",
            "provider_name": "DeepSeek",
            "icon": "deepseek",
            "base_url": "https://pro.example/v1",
            "upstream_model": "pro-chat",
            "copy_api_key_from_model_id": pro_id,
            "min_tier": "pro",
            "credit_multiplier": 1.0,
        },
        headers=admin_hdrs,
    )
    assert r_clone.status_code == 201, r_clone.text
    clone_data = r_clone.json()
    assert clone_data["has_api_key"] is True
    assert clone_data["api_key_hint"] == r_patch.json()["api_key_hint"]
    assert "sk-pro-secret" not in json.dumps(clone_data)

    r_list = await client.get("/api/admin/models", headers=admin_hdrs)
    assert r_list.status_code == 200
    by_id = {m["id"]: m for m in r_list.json()["items"]}
    assert "default" not in by_id[free_id]["system_roles"]
    assert "fast" in by_id[free_id]["system_roles"]

    r_del = await client.delete(f"/api/admin/models/{free_id}", headers=admin_hdrs)
    assert r_del.status_code == 204


async def test_user_models_visibility_and_tier_gating_across_endpoints(client, admin, register, db):
    models = await _create_tier_models(client, auth_header(admin["access_token"]))

    reg = await register("tier-gate@example.com")
    uid = uuid.UUID(reg["user"]["id"])
    hdrs = auth_header(reg["access_token"])

    # Free user lists models -> Plus and Pro shown with locked_reason
    r_models = await client.get("/api/models", headers=hdrs)
    assert r_models.status_code == 200
    items = {m["min_tier"]: m for m in r_models.json()["items"]}
    assert items["free"]["accessible"] is True
    assert items["plus"]["accessible"] is False and items["plus"]["locked_reason"]
    assert items["pro"]["accessible"] is False and items["pro"]["locked_reason"]

    # Create a conversation
    r_conv = await client.post("/api/conversations", json={"title": "Tier Test"}, headers=hdrs)
    assert r_conv.status_code == 201
    conv_id = r_conv.json()["id"]

    # Free user requesting ChatTicket for Plus model -> 403 + AuditLog
    r_ticket_denied = await client.post(
        f"/api/conversations/{conv_id}/tickets",
        json={"action": "send", "nonce": "nonce-12345678", "model_id": models["plus"]["id"]},
        headers=hdrs,
    )
    assert r_ticket_denied.status_code == 403

    # Free user directly sending message body with Pro model_id -> 403
    r_ticket_ok = await client.post(
        f"/api/conversations/{conv_id}/tickets",
        json={"action": "send", "nonce": "nonce-abcdef12", "model_id": models["free"]["id"]},
        headers=hdrs,
    )
    assert r_ticket_ok.status_code == 200
    t_info = r_ticket_ok.json()
    r_send_denied = await client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"content": "hi", "model_id": models["pro"]["id"]},
        headers={**hdrs, "X-Chat-Ticket": t_info["ticket"], "X-Chat-Nonce": "nonce-abcdef12"},
    )
    assert r_send_denied.status_code == 403

    # Free user creating scheduled task with Pro model_id -> 403
    r_sched_denied = await client.post(
        "/api/schedules",
        json={
            "name": "Pro Task",
            "prompt": "Summarize AI news",
            "schedule_type": "daily",
            "schedule_config": {"hour": 9, "minute": 0},
            "model_id": models["pro"]["id"],
        },
        headers=hdrs,
    )
    assert r_sched_denied.status_code == 403

    # Verify AuditLog recorded model.access_denied
    audits = list(
        (
            await db.execute(
                select(AuditLog).where(AuditLog.actor_user_id == uid, AuditLog.action == "model.access_denied")
            )
        )
        .scalars()
        .all()
    )
    assert len(audits) >= 2

    # Upgrade user to Plus -> can create schedule with Plus model, still blocked from Pro
    user_row = await db.get(User, uid)
    user_row.membership_tier = "plus"
    user_row.membership_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    await db.commit()

    r_sched_ok = await client.post(
        "/api/schedules",
        json={
            "name": "Plus Task",
            "prompt": "Daily briefing",
            "schedule_type": "daily",
            "schedule_config": {"hour": 10, "minute": 0},
            "model_id": models["plus"]["id"],
        },
        headers=hdrs,
    )
    assert r_sched_ok.status_code == 201
    assert r_sched_ok.json()["model_id"] == models["plus"]["id"]


async def test_multiplier_billing_ledger_and_desktop_proxy(client, admin, register, db, engine, monkeypatch):
    monkeypatch.setattr(llm_gateway, "SessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    models = await _create_tier_models(client, auth_header(admin["access_token"]))

    reg = await register("billing-mult@example.com")
    uid = uuid.UUID(reg["user"]["id"])
    user_token = reg["access_token"]
    user_row = await db.get(User, uid)
    user_row.membership_tier = "pro"
    user_row.membership_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    await db.commit()

    # 1. Direct membership.settle with 2.5x multiplier vs UsageDaily raw tokens
    pro_id = uuid.UUID(models["pro"]["id"])
    ok = await membership.settle(
        db,
        uid,
        100,
        source_ref="run:test-mult-1",
        multiplier=2.5,
        model_id=pro_id,
        model_slug=models["pro"]["slug"],
    )
    assert ok is True
    await usage.record_tokens(db, uid, 100)

    ledger_row = (
        await db.execute(select(CreditLedger).where(CreditLedger.user_id == uid, CreditLedger.source_ref == "run:test-mult-1"))
    ).scalar_one()
    assert ledger_row.raw_tokens == 100
    assert ledger_row.multiplier == 2.5
    assert ledger_row.tokens == -250
    assert ledger_row.model_slug == models["pro"]["slug"]

    today_row = (await db.execute(select(UsageDaily).where(UsageDaily.user_id == uid))).scalar_one()
    assert today_row.tokens == 100  # Raw tokens remain unmultiplied in UsageDaily

    # Verify /api/users/me/credits/ledger exposes raw_tokens, multiplier, model_slug
    r_ledger = await client.get("/api/users/me/credits/ledger", headers=auth_header(user_token))
    assert r_ledger.status_code == 200
    first_item = r_ledger.json()[0]
    assert first_item["raw_tokens"] == 100
    assert first_item["multiplier"] == 2.5
    assert first_item["tokens"] == -250

    # 2. Desktop LLM proxy with Lite 0.5x multiplier model + Free/Pro enforcement
    def upstream_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "choices": [{"message": {"role": "assistant", "content": "hi"}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200},
            },
        )

    monkeypatch.setattr(llm_gateway, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(upstream_handler)))

    r_dk = await client.post("/api/desktop/llm-key", headers=auth_header(user_token))
    assert r_dk.status_code in (200, 201)
    dk_data = r_dk.json()
    assert dk_data["key"].startswith("whitz-dk-")
    assert len(dk_data["signing_secret"]) >= 20

    # Pro user calls Lite (0.5x) via desktop gateway -> billed 200 * 0.5 = 100 tokens
    lite_slug = models["lite" if "lite" in models else "free"]["slug"]
    r_proxy = await client.post(
        "/api/desktop/llm/v1/chat/completions",
        json={"model": lite_slug, "messages": [{"role": "user", "content": "hello"}]},
        headers={"Authorization": f"Bearer {dk_data['key']}"},
    )
    assert r_proxy.status_code == 200
    dk_ledger = (
        await db.execute(
            select(CreditLedger).where(
                CreditLedger.user_id == uid,
                CreditLedger.model_slug == lite_slug,
            )
        )
    ).scalar_one()
    assert dk_ledger.raw_tokens == 200
    assert dk_ledger.multiplier == 0.5
    assert dk_ledger.tokens == -100


async def test_anti_curl_hmac_ua_and_ticket_model_binding(client, admin, register, engine, monkeypatch):
    monkeypatch.setattr(llm_gateway, "SessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    models = await _create_tier_models(client, auth_header(admin["access_token"]))

    login_data = await register("anticurl@example.com")
    token = login_data["access_token"]
    session_secret = login_data["session_secret"]
    assert session_secret

    r_conv = await client.post("/api/conversations", json={"title": "Security Test"}, headers=auth_header(token))
    conv_id = r_conv.json()["id"]

    # Enable strict anti-curl mode and CLI UA blocking for this test
    strict_settings = SimpleNamespace(
        anti_curl_strict_mode=True,
        block_cli_user_agents=True,
        request_signature_skew_seconds=60,
        cors_origins="http://testserver",
        desktop_origins="",
        jwt_refresh_ttl_days=30,
    )
    monkeypatch.setattr(request_guard, "get_settings", lambda: strict_settings)

    def _sign(method: str, path: str, body: bytes, nonce: str | None = None) -> dict[str, str]:
        ts = str(int(time.time()))
        n = nonce or uuid.uuid4().hex
        sig = request_guard.compute_hmac_signature(
            session_secret,
            method=method,
            path=path,
            timestamp=ts,
            nonce=n,
            body_bytes=body,
        )
        return {
            "Authorization": f"Bearer {token}",
            "Origin": "http://testserver",
            "User-Agent": "Mozilla/5.0",
            "X-Whitz-Client": "web",
            "X-Whitz-Timestamp": ts,
            "X-Whitz-Nonce": n,
            "X-Whitz-Signature": sig,
            "Content-Type": "application/json",
        }

    # 1. Blocked if CLI User-Agent even with Bearer token
    ticket_path = f"/api/conversations/{conv_id}/tickets"
    ticket_body = json.dumps({"action": "send", "nonce": "n12345678", "model_id": models["free"]["id"]}).encode()
    r_curl = await client.post(
        ticket_path,
        content=ticket_body,
        headers={**_sign("POST", ticket_path, ticket_body), "User-Agent": "curl/8.5.0"},
    )
    assert r_curl.status_code == 403

    # 2. Blocked if missing X-Whitz-Signature
    r_nosig = await client.post(
        ticket_path,
        content=ticket_body,
        headers={"Authorization": f"Bearer {token}", "Origin": "http://testserver", "User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
    )
    assert r_nosig.status_code == 403

    # 3. Valid HMAC succeeds
    fixed_nonce = uuid.uuid4().hex
    valid_hdrs = _sign("POST", ticket_path, ticket_body, nonce=fixed_nonce)
    r_ok = await client.post(ticket_path, content=ticket_body, headers=valid_hdrs)
    assert r_ok.status_code == 200
    ticket_info = r_ok.json()

    # 4. Replay of same nonce is blocked
    r_replay = await client.post(ticket_path, content=ticket_body, headers=valid_hdrs)
    assert r_replay.status_code == 403

    # 5. Tampering model_id vs issued ChatTicket is blocked even with valid HMAC
    msg_path = f"/api/conversations/{conv_id}/messages"
    tampered_body = json.dumps({"content": "hi", "model_id": models["plus"]["id"]}).encode()
    r_tamper = await client.post(
        msg_path,
        content=tampered_body,
        headers={**_sign("POST", msg_path, tampered_body), "X-Chat-Ticket": ticket_info["ticket"], "X-Chat-Nonce": "n12345678"},
    )
    assert r_tamper.status_code == 403

    # 6. Desktop LLM key strict HMAC verification
    dk_req_path = "/api/desktop/llm-key"
    dk_hdrs = _sign("POST", dk_req_path, b"")
    r_dk = await client.post(dk_req_path, headers=dk_hdrs)
    assert r_dk.status_code in (200, 201)
    dk_key = r_dk.json()["key"]
    dk_secret = r_dk.json()["signing_secret"]

    llm_path = "/api/desktop/llm/v1/chat/completions"
    llm_body = json.dumps({"model": models["free"]["slug"], "messages": [{"role": "user", "content": "hi"}]}).encode()
    # Missing desktop HMAC -> 403
    r_dk_nosig = await client.post(
        llm_path,
        content=llm_body,
        headers={"Authorization": f"Bearer {dk_key}", "User-Agent": "WhitzDesktop/1.0", "Content-Type": "application/json"},
    )
    assert r_dk_nosig.status_code == 403

    # Valid desktop HMAC + mocked upstream -> 200
    monkeypatch.setattr(
        llm_gateway,
        "client",
        lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}], "usage": {"total_tokens": 10}})
            )
        ),
    )
    ts_dk = str(int(time.time()))
    n_dk = uuid.uuid4().hex
    sig_dk = request_guard.compute_hmac_signature(dk_secret, method="POST", path=llm_path, timestamp=ts_dk, nonce=n_dk, body_bytes=llm_body)
    r_dk_ok = await client.post(
        llm_path,
        content=llm_body,
        headers={
            "Authorization": f"Bearer {dk_key}",
            "User-Agent": "WhitzDesktop/1.0",
            "X-Desktop-Timestamp": ts_dk,
            "X-Desktop-Nonce": n_dk,
            "X-Desktop-Signature": sig_dk,
            "Content-Type": "application/json",
        },
    )
    assert r_dk_ok.status_code == 200


async def test_preferred_model_persistence_and_realtime_sync(client, admin, register):
    from contextlib import aclosing
    from app.services import realtime_bus

    admin_hdrs = auth_header(admin["access_token"])
    models = await _create_tier_models(client, admin_hdrs)
    free_id = models["free"]["id"]
    pro_id = models["pro"]["id"]

    reg = await register()
    user_id = reg["user"]["id"]
    user_hdrs = auth_header(reg["access_token"])

    # Default preferred_model_id is None
    r_me0 = await client.get("/api/users/me", headers=user_hdrs)
    assert r_me0.status_code == 200
    assert r_me0.json()["preferred_model_id"] is None

    r_list0 = await client.get("/api/models", headers=user_hdrs)
    assert r_list0.status_code == 200
    assert r_list0.json()["preferred_model_id"] is None

    # Tier-locked model is rejected
    r_locked = await client.patch(
        "/api/users/me",
        json={"preferred_model_id": pro_id},
        headers=user_hdrs,
    )
    assert r_locked.status_code == 403

    # Unknown model UUID is rejected
    r_missing = await client.patch(
        "/api/users/me",
        json={"preferred_model_id": str(uuid.uuid4())},
        headers=user_hdrs,
    )
    assert r_missing.status_code == 404

    # Subscribe to realtime_bus for this user and verify update + clear events
    import asyncio

    received: list[tuple[str, dict]] = []

    async def _collect():
        async with aclosing(realtime_bus.subscribe_user_events(user_id)) as stream:
            async for ev_name, payload in stream:
                received.append((ev_name, payload))
                if len(received) >= 2:
                    return

    sub_task = asyncio.create_task(_collect())
    await asyncio.sleep(0.05)
    try:
        r_set = await client.patch(
            "/api/users/me",
            json={"preferred_model_id": free_id},
            headers=user_hdrs,
        )
        assert r_set.status_code == 200, r_set.text
        assert r_set.json()["preferred_model_id"] == free_id

        r_list1 = await client.get("/api/models", headers=user_hdrs)
        assert r_list1.status_code == 200
        assert r_list1.json()["preferred_model_id"] == free_id

        # Clear back to Auto (None)
        r_clear = await client.patch(
            "/api/users/me",
            json={"preferred_model_id": None},
            headers=user_hdrs,
        )
        assert r_clear.status_code == 200, r_clear.text
        assert r_clear.json()["preferred_model_id"] is None

        await asyncio.wait_for(sub_task, timeout=3.0)
    finally:
        if not sub_task.done():
            sub_task.cancel()

    assert received == [
        ("user.preferences_updated", {"preferred_model_id": free_id, "preferred_image_model_id": None}),
        ("user.preferences_updated", {"preferred_model_id": None, "preferred_image_model_id": None}),
    ]
