import uuid
from datetime import datetime, timedelta, timezone

from app.db.models import RunTelemetry, UsageDaily
from tests.conftest import auth_header


async def test_quant_summary_models_retention_and_evals(admin, register, client, db):
    headers = auth_header(admin["access_token"])
    now = datetime.now(timezone.utc)
    today = now.date()

    u1 = await register(email="quant1@test.local")
    u1_id = uuid.UUID(u1["user"]["id"])

    db.add(
        UsageDaily(
            user_id=u1_id,
            day=today,
            messages=6,
            tokens=3000,
            runs=3,
        )
    )
    db.add_all(
        [
            RunTelemetry(
                run_id=f"q-1-{uuid.uuid4().hex}",
                user_id=u1_id,
                model_route="fast",
                model_name="gpt-4o-mini",
                status="completed",
                ttft_ms=120,
                duration_ms=1000,
                prompt_tokens=200,
                completion_tokens=100,
                total_tokens=300,
                tool_calls_count=1,
                tool_errors_count=0,
                tools_summary=[{"name": "web_search", "calls": 1, "errors": 0, "total_duration_ms": 400}],
                skills_used=["deep-research"],
                created_at=now,
            ),
            RunTelemetry(
                run_id=f"q-2-{uuid.uuid4().hex}",
                user_id=u1_id,
                model_route="reasoning",
                model_name="o3-mini",
                status="completed",
                ttft_ms=300,
                duration_ms=3000,
                prompt_tokens=600,
                completion_tokens=400,
                total_tokens=1000,
                tool_calls_count=2,
                tool_errors_count=1,
                tools_summary=[{"name": "web_search", "calls": 2, "errors": 1, "total_duration_ms": 1000}],
                skills_used=["data-analysis"],
                created_at=now - timedelta(days=1),
            ),
        ]
    )
    await db.commit()

    sum_resp = await client.get("/api/admin/quant/summary?days=7", headers=headers)
    assert sum_resp.status_code == 200
    s = sum_resp.json()
    assert s["runs"]["total"] == 2
    assert s["runs"]["completed"] == 2
    assert s["runs"]["success_rate_pct"] == 100.0
    assert s["runs"]["total_tokens"] == 1300
    assert s["latency"]["p50_ms"] == 2000.0
    assert len(s["daily_latency"]) == 7

    mt_resp = await client.get("/api/admin/quant/models-tools?days=7", headers=headers)
    assert mt_resp.status_code == 200
    mt = mt_resp.json()
    assert len(mt["routes"]) == 2
    assert mt["tools"][0]["name"] == "web_search"
    assert mt["tools"][0]["calls"] == 3
    assert mt["tools"][0]["errors"] == 1
    assert len(mt["skills"]) == 2

    ret_resp = await client.get("/api/admin/quant/retention?days=14", headers=headers)
    assert ret_resp.status_code == 200
    ret = ret_resp.json()
    assert len(ret["funnel"]) == 4
    assert ret["funnel"][0]["count"] >= 2

    eval_run = await client.post("/api/admin/quant/evals/run", headers=headers)
    assert eval_run.status_code == 201
    assert eval_run.json()["total"] == 5
    assert eval_run.json()["pass_rate"] == 1.0

    eval_list = await client.get("/api/admin/quant/evals", headers=headers)
    assert eval_list.status_code == 200
    assert len(eval_list.json()["items"]) == 1


async def test_quant_multimodel_multicurrency_and_deepseek_offpeak(admin, register, client, db):
    headers = auth_header(admin["access_token"])
    # Use a deterministic weekday BJT peak (10:00 BJT = 02:00 UTC) and off-peak (22:00 BJT = 14:00 UTC)
    # Pick a recent Wednesday within the 7-day window.
    now = datetime.now(timezone.utc)
    base_day = now.date()
    while base_day.weekday() >= 5:
        base_day -= timedelta(days=1)
    peak_utc = datetime(base_day.year, base_day.month, base_day.day, 2, 0, tzinfo=timezone.utc)
    offpeak_utc = datetime(base_day.year, base_day.month, base_day.day, 14, 0, tzinfo=timezone.utc)
    if offpeak_utc > now:
        base_day -= timedelta(days=1)
        while base_day.weekday() >= 5:
            base_day -= timedelta(days=1)
        peak_utc = datetime(base_day.year, base_day.month, base_day.day, 2, 0, tzinfo=timezone.utc)
        offpeak_utc = datetime(base_day.year, base_day.month, base_day.day, 14, 0, tzinfo=timezone.utc)

    # Configure DeepSeek in CNY with auto_offpeak (0.5x)
    put_resp = await client.put(
        "/api/admin/quant/pricing",
        headers=headers,
        json={
            "model_pattern": "deepseek-chat",
            "display_name": "DeepSeek V3",
            "currency": "CNY",
            "input_usd_per_1m": 2.0,
            "cached_input_usd_per_1m": 0.2,
            "output_usd_per_1m": 8.0,
            "pricing_mode": "auto_offpeak",
            "offpeak_discount_ratio": 0.5,
            "is_active": True,
        },
    )
    assert put_resp.status_code == 200

    u1 = await register(email="quant_multi@test.local")
    u1_id = uuid.UUID(u1["user"]["id"])

    # Peak DeepSeek CNY: 1M prompt (0.5M cached -> 0.5M*2 + 0.5M*0.2 = 1.1 CNY), 0.5M output (*8 = 4.0 CNY) => 5.1 CNY
    # Offpeak DeepSeek CNY: same tokens * 0.5 => 2.55 CNY (savings = 2.55 CNY)
    # Standard GPT-4o USD: 1M prompt (*2.5 = 2.5 USD), 0.5M output (*10 = 5.0 USD) => 7.5 USD
    db.add_all(
        [
            RunTelemetry(
                run_id=f"ds-peak-{uuid.uuid4().hex}",
                user_id=u1_id,
                model_route="default",
                model_name="deepseek-chat",
                status="completed",
                duration_ms=900,
                prompt_tokens=1_000_000,
                cached_tokens=500_000,
                completion_tokens=500_000,
                total_tokens=1_500_000,
                cost_currency="CNY",
                estimated_cost=5.1,
                estimated_cost_usd=0.0,
                created_at=peak_utc,
            ),
            RunTelemetry(
                run_id=f"ds-offpeak-{uuid.uuid4().hex}",
                user_id=u1_id,
                model_route="default",
                model_name="deepseek-chat",
                status="completed",
                duration_ms=700,
                prompt_tokens=1_000_000,
                cached_tokens=500_000,
                completion_tokens=500_000,
                total_tokens=1_500_000,
                cost_currency="CNY",
                estimated_cost=2.55,
                estimated_cost_usd=0.0,
                created_at=offpeak_utc,
            ),
            RunTelemetry(
                run_id=f"gpt4o-{uuid.uuid4().hex}",
                user_id=u1_id,
                model_route="reasoning",
                model_name="gpt-4o",
                status="completed",
                duration_ms=1500,
                prompt_tokens=1_000_000,
                cached_tokens=0,
                completion_tokens=500_000,
                total_tokens=1_500_000,
                cost_currency="USD",
                estimated_cost=7.5,
                estimated_cost_usd=7.5,
                created_at=now,
            ),
        ]
    )
    await db.commit()

    sum_resp = await client.get("/api/admin/quant/summary?days=7", headers=headers)
    assert sum_resp.status_code == 200
    fin = sum_resp.json()["finops"]
    assert fin["total_cost_usd"] == 7.5
    assert fin["total_cost_cny"] == 7.65
    assert fin["offpeak_runs"] == 1
    assert fin["peak_runs"] == 2
    assert fin["offpeak_savings_cny"] == 2.55

    mt_resp = await client.get("/api/admin/quant/models-tools?days=7", headers=headers)
    assert mt_resp.status_code == 200
    mt = mt_resp.json()
    by_model = {m["model"]: m for m in mt["models"]}
    ds = by_model["deepseek-chat"]
    assert ds["currency"] == "CNY"
    assert ds["pricing_mode"] == "auto_offpeak"
    assert ds["prompt_tokens"] == 2_000_000
    assert ds["cached_tokens"] == 1_000_000
    assert ds["completion_tokens"] == 1_000_000
    assert ds["cache_hit_rate_pct"] == 50.0
    assert ds["cost_cny"] == 7.65
    assert ds["peak_runs"] == 1
    assert ds["offpeak_runs"] == 1
    assert ds["offpeak_savings_cny"] == 2.55
    assert by_model["gpt-4o"]["cost_usd"] == 7.5
    assert len(mt["daily_models"]) == 7

    export_resp = await client.get("/api/admin/quant/export?days=7&scope=models", headers=headers)
    assert export_resp.status_code == 200
    assert "deepseek-chat" in export_resp.text
    assert "offpeak_savings_cny" in export_resp.text

    ov_resp = await client.get("/api/admin/overview", headers=headers)
    assert ov_resp.status_code == 200
    assert ov_resp.json()["cost_today"]["total_cost_usd"] == 7.5

    an_resp = await client.get("/api/admin/analytics?days=7", headers=headers)
    assert an_resp.status_code == 200
    an = an_resp.json()
    assert an["summary"]["total_cost_usd"] == 7.5
    assert an["summary"]["total_cost_cny"] == 7.65
    assert len(an["model_breakdown"]) == 2

    slo_resp = await client.get("/api/admin/ops/slo", headers=headers)
    assert slo_resp.status_code == 200
    assert slo_resp.json()["slo"]["cost_7d_cny"] == 7.65
