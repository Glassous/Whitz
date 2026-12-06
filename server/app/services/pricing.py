from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ModelPricing, RunTelemetry

_RATES_CACHE_TTL_SECONDS = 60.0
_RATES_CACHE: tuple[float, list[dict[str, Any]]] | None = None


def invalidate_custom_rates_cache() -> None:
    global _RATES_CACHE
    _RATES_CACHE = None

# Fallback USD rates per 1M tokens when no custom DB override exists.
DEFAULT_MODEL_RATES: list[dict[str, Any]] = [
    {"model_pattern": "deepseek-reasoner", "display_name": "DeepSeek Reasoner", "input_usd_per_1m": 0.55, "output_usd_per_1m": 2.19, "pricing_mode": "auto_offpeak", "offpeak_discount_ratio": 0.50},
    {"model_pattern": "deepseek-chat", "display_name": "DeepSeek Chat / V3", "input_usd_per_1m": 0.27, "output_usd_per_1m": 1.10, "pricing_mode": "auto_offpeak", "offpeak_discount_ratio": 0.50},
    {"model_pattern": "qwen-max", "display_name": "Qwen Max", "input_usd_per_1m": 1.60, "output_usd_per_1m": 6.40},
    {"model_pattern": "qwen-plus", "display_name": "Qwen Plus", "input_usd_per_1m": 0.40, "output_usd_per_1m": 1.20},
    {"model_pattern": "qwen-turbo", "display_name": "Qwen Turbo", "input_usd_per_1m": 0.08, "output_usd_per_1m": 0.24},
    {"model_pattern": "gpt-4o-mini", "display_name": "GPT-4o Mini", "input_usd_per_1m": 0.15, "output_usd_per_1m": 0.60},
    {"model_pattern": "gpt-4o", "display_name": "GPT-4o", "input_usd_per_1m": 2.50, "output_usd_per_1m": 10.00},
    {"model_pattern": "o3-mini", "display_name": "OpenAI o3-mini", "input_usd_per_1m": 1.10, "output_usd_per_1m": 4.40},
    {"model_pattern": "claude-3-5-sonnet", "display_name": "Claude 3.5 Sonnet", "input_usd_per_1m": 3.00, "output_usd_per_1m": 15.00},
]

ROUTE_FALLBACK_RATES: dict[str, tuple[float, float]] = {
    "fast": (0.15, 0.60),
    "default": (0.40, 1.50),
    "auto": (0.40, 1.50),
    "vision": (1.20, 4.80),
    "reasoning": (1.50, 6.00),
}


def _normalize_currency(value: str | None) -> str:
    return "CNY" if (value or "").strip().upper() == "CNY" else "USD"


def _normalize_pricing_mode(value: str | None) -> str:
    cleaned = (value or "").strip().lower()
    if cleaned in ("auto_offpeak", "offpeak"):
        return cleaned
    return "standard"


_BJT = timezone(timedelta(hours=8))


def is_deepseek_offpeak_utc(at: datetime | None = None) -> bool:
    """DeepSeek off-peak window (ignoring holidays): BJT Mon-Fri 09:00-12:00 and 14:00-18:00 are peak; all else off-peak."""
    dt = at or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    bjt = dt.astimezone(_BJT)
    if bjt.weekday() >= 5:
        return True
    bjt_minutes = bjt.hour * 60 + bjt.minute
    is_peak = (9 * 60 <= bjt_minutes < 12 * 60) or (14 * 60 <= bjt_minutes < 18 * 60)
    return not is_peak


def _effective_time_factor(
    pricing_mode: str | None,
    offpeak_discount_ratio: float | None,
    occurred_at: datetime | None = None,
) -> float:
    mode = _normalize_pricing_mode(pricing_mode)
    ratio = float(offpeak_discount_ratio if offpeak_discount_ratio is not None else 1.0)
    ratio = max(0.01, min(1.0, ratio))
    if mode == "offpeak":
        return ratio
    if mode == "auto_offpeak" and is_deepseek_offpeak_utc(occurred_at):
        return ratio
    return 1.0


def _effective_cached_rate(in_rate: float, cached_in_rate: float | None) -> float:
    val = float(cached_in_rate or 0.0)
    return val if val > 0.0 else float(in_rate)


def _compute_three_part_cost(
    *,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    in_rate: float,
    out_rate: float,
    cached_in_rate: float | None = None,
    pricing_mode: str | None = "standard",
    offpeak_discount_ratio: float | None = 1.0,
    occurred_at: datetime | None = None,
) -> float:
    safe_prompt = max(0, int(prompt_tokens))
    safe_cached = min(safe_prompt, max(0, int(cached_tokens)))
    uncached_prompt = safe_prompt - safe_cached
    eff_cached = _effective_cached_rate(in_rate, cached_in_rate)
    time_factor = _effective_time_factor(pricing_mode, offpeak_discount_ratio, occurred_at)
    cost = (
        (
            uncached_prompt * float(in_rate)
            + safe_cached * eff_cached
            + max(0, int(completion_tokens)) * float(out_rate)
        )
        * time_factor
    ) / 1_000_000.0
    return round(cost, 6)


def match_rate_config(
    model_name: str | None,
    model_route: str | None,
    custom_rates: list[dict[str, Any]] | None = None,
) -> tuple[float, float, float, str, str, float]:
    """Resolve ``(in_rate, out_rate, cached_in_rate, currency, pricing_mode, offpeak_discount_ratio)``."""
    cleaned_model = (model_name or "").strip().lower()
    cleaned_route = (model_route or "auto").strip().lower() or "auto"

    candidates = [*(custom_rates or []), *DEFAULT_MODEL_RATES]
    if cleaned_model:
        # Exact match first, then longest prefix/substring match
        for item in candidates:
            if not item.get("is_active", True):
                continue
            pat = str(item.get("model_pattern") or "").strip().lower()
            if pat and cleaned_model == pat:
                return (
                    float(item["input_usd_per_1m"]),
                    float(item["output_usd_per_1m"]),
                    float(item.get("cached_input_usd_per_1m") or 0.0),
                    _normalize_currency(item.get("currency")),
                    _normalize_pricing_mode(item.get("pricing_mode")),
                    float(item.get("offpeak_discount_ratio") or 1.0),
                )
        best_match: tuple[int, float, float, float, str, str, float] | None = None
        for item in candidates:
            if not item.get("is_active", True):
                continue
            pat = str(item.get("model_pattern") or "").strip().lower()
            if pat and pat in cleaned_model:
                score = len(pat)
                if best_match is None or score > best_match[0]:
                    best_match = (
                        score,
                        float(item["input_usd_per_1m"]),
                        float(item["output_usd_per_1m"]),
                        float(item.get("cached_input_usd_per_1m") or 0.0),
                        _normalize_currency(item.get("currency")),
                        _normalize_pricing_mode(item.get("pricing_mode")),
                        float(item.get("offpeak_discount_ratio") or 1.0),
                    )
        if best_match is not None:
            return best_match[1], best_match[2], best_match[3], best_match[4], best_match[5], best_match[6]

    in_r, out_r = ROUTE_FALLBACK_RATES.get(cleaned_route, ROUTE_FALLBACK_RATES["default"])
    return in_r, out_r, 0.0, "USD", "standard", 1.0


def match_rates(
    model_name: str | None,
    model_route: str | None,
    custom_rates: list[dict[str, Any]] | None = None,
) -> tuple[float, float, float, str]:
    """Resolve ``(input_per_1m, output_per_1m, cached_input_per_1m, currency)``."""
    in_r, out_r, cached_r, cur, _, _ = match_rate_config(model_name, model_route, custom_rates)
    return in_r, out_r, cached_r, cur


def match_rate(
    model_name: str | None,
    model_route: str | None,
    custom_rates: list[dict[str, Any]] | None = None,
) -> tuple[float, float]:
    """Resolve ``(input_usd_per_1m, output_usd_per_1m)`` by DB pricing table, defaults, then route."""
    in_r, out_r, _, _ = match_rates(model_name, model_route, custom_rates)
    return in_r, out_r


def calculate_cost_with_currency(
    *,
    model_name: str | None,
    model_route: str | None,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    custom_rates: list[dict[str, Any]] | None = None,
    occurred_at: datetime | None = None,
) -> tuple[float, str]:
    in_rate, out_rate, cached_in_rate, currency, pricing_mode, offpeak_ratio = match_rate_config(
        model_name, model_route, custom_rates
    )
    cost = _compute_three_part_cost(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cached_tokens=cached_tokens,
        in_rate=in_rate,
        out_rate=out_rate,
        cached_in_rate=cached_in_rate,
        pricing_mode=pricing_mode,
        offpeak_discount_ratio=offpeak_ratio,
        occurred_at=occurred_at,
    )
    return cost, currency


def build_runtime_model_map(runtime_models: list[Any] | None) -> dict[str, Any]:
    """Index runtime LlmModel entries by lowercased upstream_model and slug."""
    model_map: dict[str, Any] = {}
    for m in runtime_models or []:
        up = str(getattr(m, "upstream_model", "") or "").strip().lower()
        sl = str(getattr(m, "slug", "") or "").strip().lower()
        if up:
            model_map[up] = m
        if sl:
            model_map[sl] = m
    return model_map


def resolve_model_pricing_profile(
    model_name: str | None,
    model_route: str | None,
    *,
    custom_rates: list[dict[str, Any]] | None = None,
    runtime_model_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve effective rate config and display metadata for a telemetry model_name."""
    cleaned = (model_name or "").strip().lower()
    rm = (runtime_model_map or {}).get(cleaned) if cleaned else None
    if rm is not None and (
        float(getattr(rm, "input_usd_per_1m", 0.0) or 0.0) > 0.0
        or float(getattr(rm, "output_usd_per_1m", 0.0) or 0.0) > 0.0
        or float(getattr(rm, "cached_input_usd_per_1m", 0.0) or 0.0) > 0.0
    ):
        return {
            "in_rate": float(rm.input_usd_per_1m),
            "out_rate": float(rm.output_usd_per_1m),
            "cached_in_rate": float(getattr(rm, "cached_input_usd_per_1m", 0.0) or 0.0),
            "currency": _normalize_currency(getattr(rm, "currency", None)),
            "pricing_mode": _normalize_pricing_mode(getattr(rm, "pricing_mode", None)),
            "offpeak_discount_ratio": float(getattr(rm, "offpeak_discount_ratio", 1.0) or 1.0),
            "display_name": str(getattr(rm, "display_name", "") or model_name or ""),
            "provider_name": str(getattr(rm, "provider_name", "") or ""),
            "icon": str(getattr(rm, "icon", "") or ""),
        }
    in_r, out_r, cached_r, cur, mode, ratio = match_rate_config(model_name, model_route, custom_rates)
    display = str(getattr(rm, "display_name", "") or "") if rm is not None else ""
    provider = str(getattr(rm, "provider_name", "") or "") if rm is not None else ""
    icon = str(getattr(rm, "icon", "") or "") if rm is not None else ""
    if not display and cleaned:
        for item in [*(custom_rates or []), *DEFAULT_MODEL_RATES]:
            pat = str(item.get("model_pattern") or "").strip().lower()
            if pat and (cleaned == pat or pat in cleaned):
                display = str(item.get("display_name") or "")
                break
    return {
        "in_rate": in_r,
        "out_rate": out_r,
        "cached_in_rate": cached_r,
        "currency": cur,
        "pricing_mode": mode,
        "offpeak_discount_ratio": ratio,
        "display_name": display or str(model_name or model_route or "unknown"),
        "provider_name": provider,
        "icon": icon,
    }


def compute_row_billing_breakdown(
    *,
    model_name: str | None,
    model_route: str | None,
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
    stored_cost: float | None,
    stored_currency: str | None,
    occurred_at: datetime | None,
    custom_rates: list[dict[str, Any]] | None = None,
    runtime_model_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute effective cost, currency, off-peak flag, and off-peak savings for a RunTelemetry row."""
    profile = resolve_model_pricing_profile(
        model_name,
        model_route,
        custom_rates=custom_rates,
        runtime_model_map=runtime_model_map,
    )
    cost = float(stored_cost or 0.0)
    has_tokens = (max(0, int(prompt_tokens)) + max(0, int(completion_tokens))) > 0
    if cost <= 0.0 and has_tokens:
        cost = _compute_three_part_cost(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            in_rate=profile["in_rate"],
            out_rate=profile["out_rate"],
            cached_in_rate=profile["cached_in_rate"],
            pricing_mode=profile["pricing_mode"],
            offpeak_discount_ratio=profile["offpeak_discount_ratio"],
            occurred_at=occurred_at,
        )
        currency = profile["currency"]
    else:
        currency = _normalize_currency(stored_currency) if stored_cost and float(stored_cost) > 0 else profile["currency"]

    mode = profile["pricing_mode"]
    time_factor = _effective_time_factor(mode, profile["offpeak_discount_ratio"], occurred_at)
    is_offpeak = mode == "offpeak" or (mode == "auto_offpeak" and is_deepseek_offpeak_utc(occurred_at))
    offpeak_savings = 0.0
    if is_offpeak and 0.0 < time_factor < 1.0 and cost > 0.0:
        offpeak_savings = round((cost / time_factor) - cost, 6)

    safe_cached = min(max(0, int(prompt_tokens)), max(0, int(cached_tokens)))
    eff_cached = _effective_cached_rate(profile["in_rate"], profile["cached_in_rate"])
    cache_savings = round(
        max(0.0, (float(profile["in_rate"]) - eff_cached) * (safe_cached / 1_000_000.0) * time_factor),
        6,
    )

    return {
        "cost": cost,
        "currency": currency,
        "pricing_mode": mode,
        "offpeak_discount_ratio": profile["offpeak_discount_ratio"],
        "is_offpeak": is_offpeak,
        "offpeak_savings": offpeak_savings,
        "cache_savings": cache_savings,
        "display_name": profile["display_name"],
        "provider_name": profile["provider_name"],
        "icon": profile["icon"],
    }


def calculate_cost_usd(
    *,
    model_name: str | None,
    model_route: str | None,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    custom_rates: list[dict[str, Any]] | None = None,
    occurred_at: datetime | None = None,
) -> float:
    cost, _ = calculate_cost_with_currency(
        model_name=model_name,
        model_route=model_route,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cached_tokens=cached_tokens,
        custom_rates=custom_rates,
        occurred_at=occurred_at,
    )
    return cost


def calculate_reasoning_baseline_cost_usd(
    *,
    prompt_tokens: int,
    completion_tokens: int,
    custom_rates: list[dict[str, Any]] | None = None,
) -> float:
    """Estimate baseline USD cost if every run had used the reasoning tier without smart routing."""
    in_rate, out_rate = match_rate("__route:reasoning__", "reasoning", custom_rates)
    for item in custom_rates or []:
        if item.get("is_active", True) and str(item.get("model_pattern") or "").lower() == "route:reasoning":
            in_rate = float(item["input_usd_per_1m"])
            out_rate = float(item["output_usd_per_1m"])
            break
    cost = (max(0, int(prompt_tokens)) * in_rate + max(0, int(completion_tokens)) * out_rate) / 1_000_000.0
    return round(cost, 6)


async def list_custom_rates(db: AsyncSession, *, use_cache: bool = True) -> list[dict[str, Any]]:
    global _RATES_CACHE
    now = time.monotonic()
    if use_cache and _RATES_CACHE is not None and (now - _RATES_CACHE[0]) < _RATES_CACHE_TTL_SECONDS:
        return [dict(item) for item in _RATES_CACHE[1]]
    rows = (await db.execute(select(ModelPricing).order_by(ModelPricing.model_pattern.asc()))).scalars().all()
    rates = [
        {
            "id": str(r.id),
            "model_pattern": r.model_pattern,
            "display_name": r.display_name,
            "currency": _normalize_currency(getattr(r, "currency", None)),
            "input_usd_per_1m": float(r.input_usd_per_1m),
            "cached_input_usd_per_1m": float(getattr(r, "cached_input_usd_per_1m", 0.0) or 0.0),
            "output_usd_per_1m": float(r.output_usd_per_1m),
            "pricing_mode": _normalize_pricing_mode(getattr(r, "pricing_mode", None)),
            "offpeak_discount_ratio": float(getattr(r, "offpeak_discount_ratio", 1.0) or 1.0),
            "is_active": bool(r.is_active),
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]
    _RATES_CACHE = (now, rates)
    return [dict(item) for item in rates]


async def resolve_and_calculate_cost_with_currency(
    db: AsyncSession,
    *,
    model_name: str | None,
    model_route: str | None,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    occurred_at: datetime | None = None,
) -> tuple[float, str]:
    from app.services import model_registry

    try:
        rates = await list_custom_rates(db)
    except Exception:
        rates = []
    # Prefer Admin-configured per-model pricing in llm_models when non-zero.
    cleaned_model = (model_name or "").strip().lower()
    if cleaned_model:
        try:
            models = await model_registry.list_runtime_models(db, include_disabled=True)
            for m in models:
                if (m.upstream_model.lower() == cleaned_model or m.slug.lower() == cleaned_model) and (
                    m.input_usd_per_1m > 0.0
                    or m.output_usd_per_1m > 0.0
                    or getattr(m, "cached_input_usd_per_1m", 0.0) > 0.0
                ):
                    cost = _compute_three_part_cost(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        cached_tokens=cached_tokens,
                        in_rate=m.input_usd_per_1m,
                        out_rate=m.output_usd_per_1m,
                        cached_in_rate=getattr(m, "cached_input_usd_per_1m", 0.0),
                        pricing_mode=getattr(m, "pricing_mode", "standard"),
                        offpeak_discount_ratio=getattr(m, "offpeak_discount_ratio", 1.0),
                        occurred_at=occurred_at,
                    )
                    return cost, _normalize_currency(getattr(m, "currency", None))
        except Exception:
            pass
    return calculate_cost_with_currency(
        model_name=model_name,
        model_route=model_route,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cached_tokens=cached_tokens,
        custom_rates=rates,
        occurred_at=occurred_at,
    )


async def resolve_and_calculate_cost(
    db: AsyncSession,
    *,
    model_name: str | None,
    model_route: str | None,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    occurred_at: datetime | None = None,
) -> float:
    cost, _ = await resolve_and_calculate_cost_with_currency(
        db,
        model_name=model_name,
        model_route=model_route,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cached_tokens=cached_tokens,
        occurred_at=occurred_at,
    )
    return cost


async def upsert_model_pricing(
    db: AsyncSession,
    *,
    model_pattern: str,
    display_name: str,
    currency: str = "USD",
    input_usd_per_1m: float,
    cached_input_usd_per_1m: float = 0.0,
    output_usd_per_1m: float,
    pricing_mode: str = "standard",
    offpeak_discount_ratio: float = 1.0,
    is_active: bool = True,
    actor_id: uuid.UUID | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    pattern = model_pattern.strip()
    norm_currency = _normalize_currency(currency)
    norm_mode = _normalize_pricing_mode(pricing_mode)
    norm_ratio = max(0.01, min(1.0, float(offpeak_discount_ratio or 1.0)))
    existing = (
        await db.execute(select(ModelPricing).where(ModelPricing.model_pattern == pattern))
    ).scalar_one_or_none()
    before = (
        {
            "model_pattern": existing.model_pattern,
            "display_name": existing.display_name,
            "currency": _normalize_currency(existing.currency),
            "input_usd_per_1m": float(existing.input_usd_per_1m),
            "cached_input_usd_per_1m": float(existing.cached_input_usd_per_1m or 0.0),
            "output_usd_per_1m": float(existing.output_usd_per_1m),
            "pricing_mode": _normalize_pricing_mode(getattr(existing, "pricing_mode", None)),
            "offpeak_discount_ratio": float(getattr(existing, "offpeak_discount_ratio", 1.0) or 1.0),
            "is_active": bool(existing.is_active),
        }
        if existing
        else None
    )
    if existing is None:
        existing = ModelPricing(
            model_pattern=pattern,
            display_name=display_name.strip() or pattern,
            currency=norm_currency,
            input_usd_per_1m=max(0.0, float(input_usd_per_1m)),
            cached_input_usd_per_1m=max(0.0, float(cached_input_usd_per_1m)),
            output_usd_per_1m=max(0.0, float(output_usd_per_1m)),
            pricing_mode=norm_mode,
            offpeak_discount_ratio=norm_ratio,
            is_active=bool(is_active),
            updated_by=actor_id,
        )
        db.add(existing)
    else:
        existing.display_name = display_name.strip() or existing.display_name or pattern
        existing.currency = norm_currency
        existing.input_usd_per_1m = max(0.0, float(input_usd_per_1m))
        existing.cached_input_usd_per_1m = max(0.0, float(cached_input_usd_per_1m))
        existing.output_usd_per_1m = max(0.0, float(output_usd_per_1m))
        existing.pricing_mode = norm_mode
        existing.offpeak_discount_ratio = norm_ratio
        existing.is_active = bool(is_active)
        existing.updated_by = actor_id
    await db.commit()
    await db.refresh(existing)
    invalidate_custom_rates_cache()
    after = {
        "id": str(existing.id),
        "model_pattern": existing.model_pattern,
        "display_name": existing.display_name,
        "currency": _normalize_currency(existing.currency),
        "input_usd_per_1m": float(existing.input_usd_per_1m),
        "cached_input_usd_per_1m": float(existing.cached_input_usd_per_1m or 0.0),
        "output_usd_per_1m": float(existing.output_usd_per_1m),
        "pricing_mode": _normalize_pricing_mode(existing.pricing_mode),
        "offpeak_discount_ratio": float(existing.offpeak_discount_ratio or 1.0),
        "is_active": bool(existing.is_active),
        "updated_at": existing.updated_at.isoformat() if existing.updated_at else None,
    }
    return after, {"before": before, "after": after}


async def recalculate_telemetry_costs(db: AsyncSession, *, days: int = 30, batch_size: int = 1000) -> int:
    from app.services import model_registry

    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(int(days), 365)))
    rates = await list_custom_rates(db, use_cache=False)
    try:
        runtime_models = await model_registry.list_runtime_models(db, include_disabled=True)
    except Exception:
        runtime_models = []
    model_map: dict[str, Any] = {}
    for m in runtime_models:
        if (
            m.input_usd_per_1m > 0.0
            or m.output_usd_per_1m > 0.0
            or getattr(m, "cached_input_usd_per_1m", 0.0) > 0.0
        ):
            model_map[m.upstream_model.lower()] = m
            model_map[m.slug.lower()] = m

    updated = 0
    last_id: uuid.UUID | None = None
    chunk_limit = max(100, min(int(batch_size or 1000), 5000))
    while True:
        stmt = (
            select(RunTelemetry)
            .where(RunTelemetry.created_at >= since)
            .order_by(RunTelemetry.id.asc())
            .limit(chunk_limit)
        )
        if last_id is not None:
            stmt = stmt.where(RunTelemetry.id > last_id)
        rows = list((await db.execute(stmt)).scalars().all())
        if not rows:
            break
        batch_updated = 0
        for row in rows:
            last_id = row.id
            cleaned_model = (row.model_name or "").strip().lower()
            rm = model_map.get(cleaned_model) if cleaned_model else None
            if rm is not None:
                new_cost = _compute_three_part_cost(
                    prompt_tokens=row.prompt_tokens,
                    completion_tokens=row.completion_tokens,
                    cached_tokens=int(getattr(row, "cached_tokens", 0) or 0),
                    in_rate=rm.input_usd_per_1m,
                    out_rate=rm.output_usd_per_1m,
                    cached_in_rate=getattr(rm, "cached_input_usd_per_1m", 0.0),
                    pricing_mode=getattr(rm, "pricing_mode", "standard"),
                    offpeak_discount_ratio=getattr(rm, "offpeak_discount_ratio", 1.0),
                    occurred_at=row.created_at,
                )
                new_currency = _normalize_currency(getattr(rm, "currency", None))
            else:
                new_cost, new_currency = calculate_cost_with_currency(
                    model_name=row.model_name,
                    model_route=row.model_route,
                    prompt_tokens=row.prompt_tokens,
                    completion_tokens=row.completion_tokens,
                    cached_tokens=int(getattr(row, "cached_tokens", 0) or 0),
                    custom_rates=rates,
                    occurred_at=row.created_at,
                )
            new_usd = new_cost if new_currency == "USD" else 0.0
            if (
                abs(float(row.estimated_cost or 0.0) - new_cost) > 1e-7
                or abs(float(row.estimated_cost_usd or 0.0) - new_usd) > 1e-7
                or _normalize_currency(getattr(row, "cost_currency", None)) != new_currency
            ):
                row.estimated_cost = new_cost
                row.cost_currency = new_currency
                row.estimated_cost_usd = new_usd
                batch_updated += 1
        if batch_updated > 0:
            await db.commit()
            updated += batch_updated
        if len(rows) < chunk_limit:
            break
    return updated
