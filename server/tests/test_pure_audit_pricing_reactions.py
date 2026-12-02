from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.services import audit, pricing, reactions


def test_audit_hash_chain_and_pii_masking():
    t0 = datetime(2026, 11, 21, 12, 0, 0, tzinfo=timezone.utc)
    uid = uuid.uuid4()
    h1 = audit.compute_record_hash(
        prev_hash=audit.GENESIS_HASH,
        created_at=t0,
        actor_user_id=uid,
        actor_email="alice@example.com",
        action="admin.user_update",
        target_type="user",
        target_id="u-1",
        outcome="success",
        severity="info",
        risk_score=65,
        metadata={"k": 1},
        diff={"before": {"role": "user"}, "after": {"role": "admin"}},
    )
    h1_same = audit.compute_record_hash(
        prev_hash=audit.GENESIS_HASH,
        created_at=t0,
        actor_user_id=uid,
        actor_email="alice@example.com",
        action="admin.user_update",
        target_type="user",
        target_id="u-1",
        outcome="success",
        severity="info",
        risk_score=65,
        metadata={"k": 1},
        diff={"after": {"role": "admin"}, "before": {"role": "user"}},
    )
    assert len(h1) == 64
    assert h1 == h1_same

    h_tampered = audit.compute_record_hash(
        prev_hash=audit.GENESIS_HASH,
        created_at=t0,
        actor_user_id=uid,
        actor_email="alice@example.com",
        action="admin.user_update",
        target_type="user",
        target_id="u-1",
        outcome="failure",
        severity="info",
        risk_score=65,
        metadata={"k": 1},
        diff={"before": {"role": "user"}, "after": {"role": "admin"}},
    )
    assert h_tampered != h1

    assert audit.compute_risk_score("admin.run_force_stop") >= 70
    assert audit.compute_risk_score("auth.login_failed", outcome="failure", severity="warning") >= 55
    assert audit.compute_risk_score("admin.audit_export", metadata={"mask_pii": False}) >= 70
    assert audit.mask_email("alice.wang@example.com") == "al******@example.com"
    assert audit.mask_ip("192.168.10.25") == "192.168.*.*"


def test_pricing_finops_and_routing_savings():
    fast_cost = pricing.calculate_cost_usd(
        model_name="gpt-4o-mini",
        model_route="fast",
        prompt_tokens=100_000,
        completion_tokens=50_000,
    )
    reasoning_baseline = pricing.calculate_reasoning_baseline_cost_usd(
        prompt_tokens=100_000,
        completion_tokens=50_000,
    )
    assert fast_cost > 0.0
    assert reasoning_baseline > fast_cost

    custom_rates = [
        {
            "model_pattern": "my-custom-model",
            "input_usd_per_1m": 2.0,
            "output_usd_per_1m": 8.0,
            "is_active": True,
        }
    ]
    custom_cost = pricing.calculate_cost_usd(
        model_name="my-custom-model-v2",
        model_route="default",
        prompt_tokens=500_000,
        completion_tokens=250_000,
        custom_rates=custom_rates,
    )
    assert custom_cost == pytest.approx(3.0, abs=1e-6)

    # Three-part pricing with cached input & CNY currency
    cny_rates = [
        {
            "model_pattern": "qwen-plus",
            "currency": "CNY",
            "input_usd_per_1m": 4.0,
            "cached_input_usd_per_1m": 1.0,
            "output_usd_per_1m": 12.0,
            "is_active": True,
        },
        {
            "model_pattern": "no-cache-discount",
            "currency": "USD",
            "input_usd_per_1m": 2.0,
            "cached_input_usd_per_1m": 0.0,
            "output_usd_per_1m": 6.0,
            "is_active": True,
        },
    ]
    cny_cost, cny_cur = pricing.calculate_cost_with_currency(
        model_name="qwen-plus",
        model_route="default",
        prompt_tokens=1_000_000,
        cached_tokens=600_000,
        completion_tokens=500_000,
        custom_rates=cny_rates,
    )
    # 400k uncached * 4.0 + 600k cached * 1.0 + 500k out * 12.0 = 1.6 + 0.6 + 6.0 = 8.2 CNY
    assert cny_cur == "CNY"
    assert cny_cost == pytest.approx(8.2, abs=1e-6)

    # When cached_input_usd_per_1m == 0, fallback to input_usd_per_1m (no discount)
    usd_cost, usd_cur = pricing.calculate_cost_with_currency(
        model_name="no-cache-discount",
        model_route="default",
        prompt_tokens=1_000_000,
        cached_tokens=500_000,
        completion_tokens=0,
        custom_rates=cny_rates,
    )
    assert usd_cur == "USD"
    assert usd_cost == pytest.approx(2.0, abs=1e-6)

    # DeepSeek peak vs off-peak window (BJT Mon-Fri 09:00-12:00 & 14:00-18:00 peak; else off-peak)
    from datetime import datetime, timedelta, timezone

    bjt = timezone(timedelta(hours=8))
    peak_dt = datetime(2026, 12, 2, 10, 0, tzinfo=bjt)          # Wed 10:00 BJT (peak)
    peak_pm_dt = datetime(2026, 12, 2, 15, 0, tzinfo=bjt)       # Wed 15:00 BJT (peak)
    lunch_dt = datetime(2026, 12, 2, 13, 0, tzinfo=bjt)         # Wed 13:00 BJT (off-peak)
    offpeak_dt = datetime(2026, 12, 2, 20, 0, tzinfo=bjt)       # Wed 20:00 BJT (off-peak)
    weekend_dt = datetime(2026, 12, 5, 10, 0, tzinfo=bjt)       # Sat 10:00 BJT (off-peak)
    assert pricing.is_deepseek_offpeak_utc(peak_dt) is False
    assert pricing.is_deepseek_offpeak_utc(peak_pm_dt) is False
    assert pricing.is_deepseek_offpeak_utc(lunch_dt) is True
    assert pricing.is_deepseek_offpeak_utc(offpeak_dt) is True
    assert pricing.is_deepseek_offpeak_utc(weekend_dt) is True

    ds_rates = [
        {
            "model_pattern": "deepseek-chat",
            "currency": "CNY",
            "input_usd_per_1m": 2.0,
            "cached_input_usd_per_1m": 0.5,
            "output_usd_per_1m": 8.0,
            "pricing_mode": "auto_offpeak",
            "offpeak_discount_ratio": 0.5,
            "is_active": True,
        },
        {
            "model_pattern": "deepseek-forced-offpeak",
            "currency": "CNY",
            "input_usd_per_1m": 2.0,
            "cached_input_usd_per_1m": 0.5,
            "output_usd_per_1m": 8.0,
            "pricing_mode": "offpeak",
            "offpeak_discount_ratio": 0.25,
            "is_active": True,
        },
    ]
    # Peak: 1M uncached * 2 + 0 + 0.5M * 8 = 6.0 CNY
    peak_cost, _ = pricing.calculate_cost_with_currency(
        model_name="deepseek-chat",
        model_route="default",
        prompt_tokens=1_000_000,
        completion_tokens=500_000,
        custom_rates=ds_rates,
        occurred_at=peak_dt,
    )
    assert peak_cost == pytest.approx(6.0, abs=1e-6)

    # Off-peak: 6.0 * 0.5 = 3.0 CNY
    offpeak_cost, _ = pricing.calculate_cost_with_currency(
        model_name="deepseek-chat",
        model_route="default",
        prompt_tokens=1_000_000,
        completion_tokens=500_000,
        custom_rates=ds_rates,
        occurred_at=offpeak_dt,
    )
    assert offpeak_cost == pytest.approx(3.0, abs=1e-6)

    # Forced off-peak ignores peak timestamp: 6.0 * 0.25 = 1.5 CNY
    forced_cost, _ = pricing.calculate_cost_with_currency(
        model_name="deepseek-forced-offpeak",
        model_route="default",
        prompt_tokens=1_000_000,
        completion_tokens=500_000,
        custom_rates=ds_rates,
        occurred_at=peak_dt,
    )
    assert forced_cost == pytest.approx(1.5, abs=1e-6)


def test_reactions_positive_only_enforcement_for_ai():
    for r in ("like", "love", "insightful", "celebrate", "dislike"):
        assert reactions.validate_reaction(author_type="user", reaction=r) == r

    for r in ("like", "love", "sparkle", "insightful"):
        assert reactions.validate_reaction(author_type="assistant", reaction=r) == r

    with pytest.raises(ValueError, match="ai_reaction_must_be_positive"):
        reactions.validate_reaction(author_type="assistant", reaction="dislike")

    with pytest.raises(ValueError, match="unsupported_reaction"):
        reactions.validate_reaction(author_type="user", reaction="angry")
