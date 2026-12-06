from __future__ import annotations

from datetime import datetime, timezone

from app.services import pricing


def test_compute_row_billing_breakdown_includes_cache_savings() -> None:
    rates = [
        {
            "model_pattern": "deepseek-chat",
            "input_usd_per_1m": 2.0,
            "output_usd_per_1m": 3.0,
            "cached_input_usd_per_1m": 0.2,
            "currency": "CNY",
        }
    ]
    bd = pricing.compute_row_billing_breakdown(
        model_name="deepseek-chat",
        model_route="default",
        prompt_tokens=1_000_000,
        cached_tokens=800_000,
        completion_tokens=100_000,
        stored_cost=None,
        stored_currency=None,
        occurred_at=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
        custom_rates=rates,
    )
    assert bd["cache_savings"] > 0.0
    assert bd["cost"] > 0.0

    bd_no_cache = pricing.compute_row_billing_breakdown(
        model_name="deepseek-chat",
        model_route="default",
        prompt_tokens=1_000_000,
        cached_tokens=0,
        completion_tokens=100_000,
        stored_cost=None,
        stored_currency=None,
        occurred_at=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
        custom_rates=rates,
    )
    assert bd_no_cache["cache_savings"] == 0.0
    assert round(bd_no_cache["cost"] - bd["cost"], 4) == round(bd["cache_savings"], 4)
