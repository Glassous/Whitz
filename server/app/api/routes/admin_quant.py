from __future__ import annotations

import csv
import io
import json
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import Date, case, cast, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.config import get_settings
from app.db.models import (
    EvalRun,
    MessageReaction,
    RunTelemetry,
    UsageDaily,
    User,
    UserFeedback,
)
from app.db.session import get_db
from app.services import audit, model_registry, pricing, reactions

router = APIRouter(prefix="/api/admin/quant", tags=["admin-quant"], dependencies=[Depends(require_admin)])

_DATASET_CANDIDATES = (
    Path(__file__).resolve().parents[4] / "agent" / "evals" / "dataset.json",
    Path("/app/agent_evals/dataset.json"),
)


def _utc_day_expr(column):
    return cast(func.timezone("UTC", column), Date)


def _round_opt(val: Any, digits: int = 1) -> float | None:
    if val is None:
        return None
    return round(float(val), digits)


def _percentile_opt(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 1)
    pos = (len(ordered) - 1) * max(0.0, min(1.0, q))
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(ordered[lo], 1)
    frac = pos - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 1)


async def _load_pricing_context(db: AsyncSession) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    custom_rates = await pricing.list_custom_rates(db)
    try:
        runtime_models = await model_registry.list_runtime_models(db, include_disabled=True)
    except Exception:
        runtime_models = []
    return custom_rates, pricing.build_runtime_model_map(runtime_models)


class EvalReportIn(BaseModel):
    mode: str = Field(default="dry-run", max_length=24)
    dataset_name: str = Field(default="default", max_length=120)
    total: int = Field(ge=0)
    passed: int = Field(ge=0)
    pass_rate: float = Field(ge=0.0, le=1.0)
    category_scores: dict[str, Any] | None = None
    results: list[dict[str, Any]] | None = None
    git_sha: str | None = Field(default=None, max_length=64)


class ModelPricingUpsertIn(BaseModel):
    model_pattern: str = Field(min_length=1, max_length=120)
    display_name: str = Field(default="", max_length=120)
    currency: Literal["USD", "CNY"] = "USD"
    input_usd_per_1m: float = Field(ge=0.0, le=10000.0)
    cached_input_usd_per_1m: float = Field(default=0.0, ge=0.0, le=10000.0)
    output_usd_per_1m: float = Field(ge=0.0, le=10000.0)
    pricing_mode: Literal["standard", "auto_offpeak", "offpeak"] = "standard"
    offpeak_discount_ratio: float = Field(default=1.0, ge=0.01, le=1.0)
    is_active: bool = True


class FeedbackAdminUpdateIn(BaseModel):
    status: Literal["new", "reviewed", "resolved"]
    admin_note: str | None = Field(default=None, max_length=500)


@router.get("/summary")
async def quant_summary(
    days: int = Query(default=14, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    end_day = now.date()
    start_day = end_day - timedelta(days=days - 1)
    window_start = datetime.combine(start_day, datetime.min.time(), tzinfo=timezone.utc)

    agg = (
        await db.execute(
            select(
                func.count(RunTelemetry.id),
                func.coalesce(func.sum(case((RunTelemetry.status == "completed", 1), else_=0)), 0),
                func.coalesce(func.sum(case((RunTelemetry.status == "failed", 1), else_=0)), 0),
                func.coalesce(func.sum(case((RunTelemetry.status != "completed", 1), else_=0)), 0),
                func.coalesce(func.sum(RunTelemetry.prompt_tokens), 0),
                func.coalesce(func.sum(RunTelemetry.cached_tokens), 0),
                func.coalesce(func.sum(RunTelemetry.completion_tokens), 0),
                func.coalesce(func.sum(RunTelemetry.total_tokens), 0),
                func.avg(RunTelemetry.duration_ms),
                func.coalesce(func.sum(case((RunTelemetry.cost_currency == "USD", RunTelemetry.estimated_cost), else_=0.0)), 0.0),
                func.coalesce(func.sum(case((RunTelemetry.cost_currency == "CNY", RunTelemetry.estimated_cost), else_=0.0)), 0.0),
                func.coalesce(func.sum(case((RunTelemetry.cost_currency == "USD", 1), else_=0)), 0),
                func.coalesce(func.sum(case((RunTelemetry.cost_currency == "CNY", 1), else_=0)), 0),
                func.coalesce(func.sum(case((RunTelemetry.is_regenerated.is_(True), 1), else_=0)), 0),
                func.coalesce(func.sum(RunTelemetry.hitl_denied_count), 0),
                func.coalesce(func.sum(RunTelemetry.tool_calls_count), 0),
                func.coalesce(func.sum(RunTelemetry.tool_errors_count), 0),
            ).where(RunTelemetry.created_at >= window_start)
        )
    ).one()

    total_runs = int(agg[0] or 0)
    completed = int(agg[1] or 0)
    failed = int(agg[2] or 0)
    non_completed = int(agg[3] or 0)
    prompt_tokens = int(agg[4] or 0)
    cached_tokens = int(agg[5] or 0)
    completion_tokens = int(agg[6] or 0)
    total_tokens = int(agg[7] or 0)
    avg_ms = _round_opt(agg[8], 1)
    total_cost_usd = round(float(agg[9] or 0.0), 4)
    total_cost_cny = round(float(agg[10] or 0.0), 4)
    usd_runs = int(agg[11] or 0)
    cny_runs = int(agg[12] or 0)
    regenerated_runs = int(agg[13] or 0)
    hitl_denied = int(agg[14] or 0)
    tool_calls_total = int(agg[15] or 0)
    tool_errors_total = int(agg[16] or 0)

    custom_rates, runtime_model_map = await _load_pricing_context(db)
    tel_rows = (
        await db.execute(
            select(
                RunTelemetry.model_name,
                RunTelemetry.model_route,
                RunTelemetry.prompt_tokens,
                RunTelemetry.cached_tokens,
                RunTelemetry.completion_tokens,
                RunTelemetry.total_tokens,
                RunTelemetry.estimated_cost,
                RunTelemetry.cost_currency,
                RunTelemetry.created_at,
                RunTelemetry.conversation_id,
            )
            .where(RunTelemetry.created_at >= window_start)
            .order_by(RunTelemetry.created_at.asc())
        )
    ).all()

    use_fallback_totals = total_cost_usd == 0.0 and total_cost_cny == 0.0 and total_tokens > 0
    computed_usd = 0.0
    computed_cny = 0.0
    computed_usd_runs = 0
    computed_cny_runs = 0
    offpeak_runs = 0
    peak_runs = 0
    offpeak_tokens = 0
    peak_tokens = 0
    offpeak_cost_usd = 0.0
    offpeak_cost_cny = 0.0
    offpeak_savings_usd = 0.0
    offpeak_savings_cny = 0.0
    cache_savings_usd = 0.0
    cache_savings_cny = 0.0
    followup_prompt_tokens = 0
    followup_cached_tokens = 0
    seen_summary_convs: set[Any] = set()
    daily_fallback_cost: dict[date, dict[str, float]] = {}

    for mname, mroute, pt, cached_t, ct, tt, stored_c, stored_cur, created_at, conv_id in tel_rows:
        bd = pricing.compute_row_billing_breakdown(
            model_name=mname,
            model_route=mroute,
            prompt_tokens=int(pt or 0),
            cached_tokens=int(cached_t or 0),
            completion_tokens=int(ct or 0),
            stored_cost=stored_c,
            stored_currency=stored_cur,
            occurred_at=created_at,
            custom_rates=custom_rates,
            runtime_model_map=runtime_model_map,
        )
        c = float(bd["cost"])
        cur = str(bd["currency"])
        row_tokens = int(tt or 0)
        row_pt = max(0, int(pt or 0))
        row_cached = min(row_pt, max(0, int(cached_t or 0)))
        is_followup = (conv_id is not None and conv_id in seen_summary_convs) or row_cached > 0
        if conv_id is not None:
            seen_summary_convs.add(conv_id)
        if is_followup:
            followup_prompt_tokens += row_pt
            followup_cached_tokens += row_cached
        c_sav = float(bd.get("cache_savings") or 0.0)
        if cur == "CNY":
            cache_savings_cny += c_sav
        else:
            cache_savings_usd += c_sav
        if use_fallback_totals:
            if cur == "CNY":
                computed_cny += c
                computed_cny_runs += 1
            else:
                computed_usd += c
                computed_usd_runs += 1
            if created_at is not None:
                day_key = created_at.astimezone(timezone.utc).date() if created_at.tzinfo else created_at.date()
                dfb = daily_fallback_cost.setdefault(day_key, {"usd": 0.0, "cny": 0.0})
                if cur == "CNY":
                    dfb["cny"] += c
                else:
                    dfb["usd"] += c
        if bd["is_offpeak"]:
            offpeak_runs += 1
            offpeak_tokens += row_tokens
            if cur == "CNY":
                offpeak_cost_cny += c
                offpeak_savings_cny += float(bd["offpeak_savings"])
            else:
                offpeak_cost_usd += c
                offpeak_savings_usd += float(bd["offpeak_savings"])
        else:
            peak_runs += 1
            peak_tokens += row_tokens

    if use_fallback_totals:
        total_cost_usd = round(computed_usd, 4)
        total_cost_cny = round(computed_cny, 4)
        usd_runs = computed_usd_runs
        cny_runs = computed_cny_runs

    baseline_reasoning_cost_usd = round(
        pricing.calculate_reasoning_baseline_cost_usd(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            custom_rates=custom_rates,
        ),
        4,
    )
    routing_savings_usd = round(max(0.0, baseline_reasoning_cost_usd - total_cost_usd), 4)
    routing_savings_pct = (
        round((routing_savings_usd / baseline_reasoning_cost_usd) * 100, 1)
        if baseline_reasoning_cost_usd > 0
        else 0.0
    )

    pct_row = (
        await db.execute(
            text(
                "SELECT "
                "percentile_cont(0.50) WITHIN GROUP (ORDER BY duration_ms), "
                "percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms), "
                "percentile_cont(0.99) WITHIN GROUP (ORDER BY duration_ms), "
                "percentile_cont(0.50) WITHIN GROUP (ORDER BY ttft_ms), "
                "percentile_cont(0.95) WITHIN GROUP (ORDER BY ttft_ms) "
                "FROM run_telemetry WHERE created_at >= :since"
            ),
            {"since": window_start},
        )
    ).one()

    daily_rows = (
        await db.execute(
            text(
                "SELECT (created_at AT TIME ZONE 'UTC')::date AS day, "
                "count(*) AS runs, "
                "sum(case when status = 'completed' then 1 else 0 end) AS completed, "
                "sum(case when status = 'failed' then 1 else 0 end) AS failed, "
                "coalesce(sum(total_tokens), 0) AS tokens, "
                "percentile_cont(0.50) WITHIN GROUP (ORDER BY duration_ms) AS p50_ms, "
                "percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms) AS p95_ms, "
                "coalesce(sum(case when cost_currency = 'USD' then estimated_cost else 0 end), 0) AS cost_usd, "
                "coalesce(sum(case when cost_currency = 'CNY' then estimated_cost else 0 end), 0) AS cost_cny, "
                "coalesce(sum(prompt_tokens), 0) AS prompt_tokens, "
                "coalesce(sum(cached_tokens), 0) AS cached_tokens, "
                "coalesce(sum(completion_tokens), 0) AS completion_tokens "
                "FROM run_telemetry WHERE created_at >= :since "
                "GROUP BY 1 ORDER BY 1"
            ),
            {"since": window_start},
        )
    ).all()
    by_day = {r[0]: r for r in daily_rows}

    daily_latency: list[dict[str, Any]] = []
    for offset in range(days):
        d = start_day + timedelta(days=offset)
        row = by_day.get(d)
        fb_day = daily_fallback_cost.get(d, {})
        day_cost_usd = round(float(row[7] or 0.0), 4) if row else 0.0
        day_cost_cny = round(float(row[8] or 0.0), 4) if row else 0.0
        if use_fallback_totals and day_cost_usd == 0.0 and day_cost_cny == 0.0:
            day_cost_usd = round(float(fb_day.get("usd", 0.0)), 4)
            day_cost_cny = round(float(fb_day.get("cny", 0.0)), 4)
        daily_latency.append(
            {
                "day": d.isoformat(),
                "runs": int(row[1] or 0) if row else 0,
                "completed": int(row[2] or 0) if row else 0,
                "failed": int(row[3] or 0) if row else 0,
                "tokens": int(row[4] or 0) if row else 0,
                "prompt_tokens": int(row[9] or 0) if row else 0,
                "cached_tokens": int(row[10] or 0) if row else 0,
                "completion_tokens": int(row[11] or 0) if row else 0,
                "p50_ms": _round_opt(row[5], 1) if row else None,
                "p95_ms": _round_opt(row[6], 1) if row else None,
                "cost_usd": day_cost_usd,
                "cost_cny": day_cost_cny,
            }
        )

    # User reaction CSAT & AI positive reaction stats in window
    reaction_rows = (
        await db.execute(
            select(MessageReaction.author_type, MessageReaction.reaction, func.count(MessageReaction.id))
            .where(MessageReaction.created_at >= window_start)
            .group_by(MessageReaction.author_type, MessageReaction.reaction)
        )
    ).all()
    user_total_reactions = 0
    user_positive_reactions = 0
    ai_positive_reactions = 0
    for author_type, rname, cnt in reaction_rows:
        c = int(cnt or 0)
        if author_type == "assistant":
            ai_positive_reactions += c
        else:
            user_total_reactions += c
            if rname in reactions.POSITIVE_REACTIONS:
                user_positive_reactions += c
    csat_pct = (
        round((user_positive_reactions / user_total_reactions) * 100, 1)
        if user_total_reactions > 0
        else None
    )

    settings = get_settings()
    tpc = max(1, int(settings.tokens_per_credit))
    token_sum = prompt_tokens + completion_tokens
    return {
        "window_days": days,
        "latency": {
            "p50_ms": _round_opt(pct_row[0], 1),
            "p95_ms": _round_opt(pct_row[1], 1),
            "p99_ms": _round_opt(pct_row[2], 1),
            "avg_ms": avg_ms,
            "ttft_p50_ms": _round_opt(pct_row[3], 1),
            "ttft_p95_ms": _round_opt(pct_row[4], 1),
        },
        "runs": {
            "total": total_runs,
            "completed": completed,
            "failed": failed,
            "other": max(0, non_completed - failed),
            "success_rate_pct": round((completed / total_runs) * 100, 2) if total_runs > 0 else 100.0,
            "avg_tokens_per_run": round(total_tokens / total_runs, 1) if total_runs > 0 else 0.0,
            "total_tokens": total_tokens,
            "total_credits": round(total_tokens / tpc, 2),
            "prompt_tokens": prompt_tokens,
            "cached_tokens": cached_tokens,
            "cache_hit_rate_pct": round((cached_tokens / prompt_tokens) * 100, 1) if prompt_tokens > 0 else 0.0,
            "followup_prompt_tokens": followup_prompt_tokens,
            "followup_cached_tokens": followup_cached_tokens,
            "followup_cache_hit_rate_pct": round((followup_cached_tokens / followup_prompt_tokens) * 100, 1)
            if followup_prompt_tokens > 0
            else 0.0,
            "completion_tokens": completion_tokens,
            "prompt_ratio_pct": round((prompt_tokens / token_sum) * 100, 1) if token_sum > 0 else 0.0,
        },
        "finops": {
            "total_cost_usd": total_cost_usd,
            "avg_cost_per_run_usd": round(total_cost_usd / max(1, usd_runs), 5) if usd_runs > 0 else 0.0,
            "total_cost_cny": total_cost_cny,
            "avg_cost_per_run_cny": round(total_cost_cny / max(1, cny_runs), 5) if cny_runs > 0 else 0.0,
            "usd_runs": usd_runs,
            "cny_runs": cny_runs,
            "offpeak_runs": offpeak_runs,
            "peak_runs": peak_runs,
            "offpeak_share_pct": round((offpeak_runs / total_runs) * 100, 1) if total_runs > 0 else 0.0,
            "offpeak_tokens": offpeak_tokens,
            "peak_tokens": peak_tokens,
            "offpeak_cost_usd": round(offpeak_cost_usd, 4),
            "offpeak_cost_cny": round(offpeak_cost_cny, 4),
            "cache_savings_usd": round(cache_savings_usd, 4),
            "cache_savings_cny": round(cache_savings_cny, 4),
            "offpeak_savings_usd": round(offpeak_savings_usd, 4),
            "offpeak_savings_cny": round(offpeak_savings_cny, 4),
            "baseline_reasoning_cost_usd": baseline_reasoning_cost_usd,
            "routing_savings_usd": routing_savings_usd,
            "routing_savings_pct": routing_savings_pct,
        },
        "quality": {
            "regenerate_count": regenerated_runs,
            "regenerate_rate_pct": round((regenerated_runs / total_runs) * 100, 2) if total_runs > 0 else 0.0,
            "hitl_denied_count": hitl_denied,
            "hitl_deny_rate_pct": round((hitl_denied / total_runs) * 100, 2) if total_runs > 0 else 0.0,
            "tool_calls_total": tool_calls_total,
            "tool_error_rate_pct": round((tool_errors_total / max(1, tool_calls_total)) * 100, 2)
            if tool_calls_total > 0
            else 0.0,
            "user_reactions_total": user_total_reactions,
            "user_positive_reactions": user_positive_reactions,
            "csat_pct": csat_pct,
            "ai_positive_reactions": ai_positive_reactions,
        },
        "daily_latency": daily_latency,
        "generated_at": now.isoformat(),
    }


@router.get("/models-tools")
async def quant_models_tools(
    days: int = Query(default=14, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    since = datetime.combine(now.date() - timedelta(days=days - 1), datetime.min.time(), tzinfo=timezone.utc)

    route_rows = (
        await db.execute(
            text(
                "SELECT model_route, count(*) AS runs, "
                "sum(case when status = 'completed' then 1 else 0 end) AS completed, "
                "coalesce(sum(total_tokens), 0) AS tokens, "
                "percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms) AS p95_ms, "
                "coalesce(sum(case when cost_currency = 'USD' then estimated_cost else 0 end), 0) AS cost_usd, "
                "coalesce(sum(case when cost_currency = 'CNY' then estimated_cost else 0 end), 0) AS cost_cny "
                "FROM run_telemetry WHERE created_at >= :since "
                "GROUP BY model_route ORDER BY runs DESC"
            ),
            {"since": since},
        )
    ).all()
    total_route_runs = sum(int(r[1] or 0) for r in route_rows) or 1
    routes = [
        {
            "route": str(r[0] or "auto"),
            "runs": int(r[1] or 0),
            "share_pct": round((int(r[1] or 0) / total_route_runs) * 100, 1),
            "success_rate_pct": round((int(r[2] or 0) / max(1, int(r[1] or 0))) * 100, 1),
            "total_tokens": int(r[3] or 0),
            "avg_tokens": round(int(r[3] or 0) / max(1, int(r[1] or 0)), 1),
            "p95_ms": _round_opt(r[4], 1),
            "cost_usd": round(float(r[5] or 0.0), 4),
            "cost_cny": round(float(r[6] or 0.0), 4),
        }
        for r in route_rows
    ]

    custom_rates, runtime_model_map = await _load_pricing_context(db)
    tel_model_rows = (
        await db.execute(
            select(
                RunTelemetry.model_name,
                RunTelemetry.model_route,
                RunTelemetry.status,
                RunTelemetry.prompt_tokens,
                RunTelemetry.cached_tokens,
                RunTelemetry.completion_tokens,
                RunTelemetry.total_tokens,
                RunTelemetry.duration_ms,
                RunTelemetry.estimated_cost,
                RunTelemetry.cost_currency,
                RunTelemetry.created_at,
                RunTelemetry.conversation_id,
            )
            .where(RunTelemetry.created_at >= since)
            .order_by(RunTelemetry.created_at.asc())
        )
    ).all()

    model_buckets: dict[str, dict[str, Any]] = {}
    daily_model_tokens: dict[str, dict[str, dict[str, Any]]] = {}
    total_all_model_tokens = 0
    seen_model_convs: set[Any] = set()

    for (
        mname,
        mroute,
        mstatus,
        pt,
        cached_t,
        ct,
        tt,
        dur_ms,
        stored_c,
        stored_cur,
        created_at,
        conv_id,
    ) in tel_model_rows:
        model_key = (mname or "").strip() or f"route:{(mroute or 'auto').strip() or 'auto'}"
        bd = pricing.compute_row_billing_breakdown(
            model_name=mname,
            model_route=mroute,
            prompt_tokens=int(pt or 0),
            cached_tokens=int(cached_t or 0),
            completion_tokens=int(ct or 0),
            stored_cost=stored_c,
            stored_currency=stored_cur,
            occurred_at=created_at,
            custom_rates=custom_rates,
            runtime_model_map=runtime_model_map,
        )
        bucket = model_buckets.get(model_key)
        if bucket is None:
            bucket = {
                "model": model_key,
                "display_name": bd["display_name"],
                "provider_name": bd["provider_name"],
                "icon": bd["icon"],
                "currency": bd["currency"],
                "pricing_mode": bd["pricing_mode"],
                "offpeak_discount_ratio": bd["offpeak_discount_ratio"],
                "runs": 0,
                "completed": 0,
                "failed": 0,
                "prompt_tokens": 0,
                "cached_tokens": 0,
                "followup_prompt_tokens": 0,
                "followup_cached_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "durations": [],
                "cost_usd": 0.0,
                "cost_cny": 0.0,
                "cache_savings_usd": 0.0,
                "cache_savings_cny": 0.0,
                "usd_runs": 0,
                "cny_runs": 0,
                "peak_runs": 0,
                "offpeak_runs": 0,
                "peak_tokens": 0,
                "offpeak_tokens": 0,
                "peak_cost_usd": 0.0,
                "peak_cost_cny": 0.0,
                "offpeak_cost_usd": 0.0,
                "offpeak_cost_cny": 0.0,
                "offpeak_savings_usd": 0.0,
                "offpeak_savings_cny": 0.0,
            }
            model_buckets[model_key] = bucket

        row_pt = max(0, int(pt or 0))
        row_cached = min(row_pt, max(0, int(cached_t or 0)))
        row_ct = max(0, int(ct or 0))
        row_tt = max(0, int(tt or 0)) or (row_pt + row_ct)
        c = float(bd["cost"])
        cur = str(bd["currency"])
        is_offpeak = bool(bd["is_offpeak"])
        savings = float(bd["offpeak_savings"])

        bucket["runs"] += 1
        if mstatus == "completed":
            bucket["completed"] += 1
        elif mstatus == "failed":
            bucket["failed"] += 1
        bucket["prompt_tokens"] += row_pt
        bucket["cached_tokens"] += row_cached
        is_followup = (conv_id is not None and conv_id in seen_model_convs) or row_cached > 0
        if conv_id is not None:
            seen_model_convs.add(conv_id)
        if is_followup:
            bucket["followup_prompt_tokens"] += row_pt
            bucket["followup_cached_tokens"] += row_cached
        bucket["completion_tokens"] += row_ct
        bucket["total_tokens"] += row_tt
        total_all_model_tokens += row_tt
        if dur_ms is not None:
            bucket["durations"].append(float(dur_ms))

        c_sav = float(bd.get("cache_savings") or 0.0)
        if cur == "CNY":
            bucket["cost_cny"] += c
            bucket["cache_savings_cny"] += c_sav
            bucket["cny_runs"] += 1
            if is_offpeak:
                bucket["offpeak_cost_cny"] += c
                bucket["offpeak_savings_cny"] += savings
            else:
                bucket["peak_cost_cny"] += c
        else:
            bucket["cost_usd"] += c
            bucket["cache_savings_usd"] += c_sav
            bucket["usd_runs"] += 1
            if is_offpeak:
                bucket["offpeak_cost_usd"] += c
                bucket["offpeak_savings_usd"] += savings
            else:
                bucket["peak_cost_usd"] += c

        if is_offpeak:
            bucket["offpeak_runs"] += 1
            bucket["offpeak_tokens"] += row_tt
        else:
            bucket["peak_runs"] += 1
            bucket["peak_tokens"] += row_tt

        if created_at is not None:
            day_iso = (created_at.astimezone(timezone.utc).date() if created_at.tzinfo else created_at.date()).isoformat()
            d_entry = daily_model_tokens.setdefault(day_iso, {}).setdefault(
                model_key, {"tokens": 0, "cost_usd": 0.0, "cost_cny": 0.0}
            )
            d_entry["tokens"] += row_tt
            if cur == "CNY":
                d_entry["cost_cny"] += c
            else:
                d_entry["cost_usd"] += c

    sorted_buckets = sorted(
        model_buckets.values(),
        key=lambda b: (-b["total_tokens"], -b["runs"], b["model"]),
    )[:30]

    models = [
        {
            "model": b["model"],
            "display_name": b["display_name"],
            "provider_name": b["provider_name"],
            "icon": b["icon"],
            "currency": b["currency"],
            "pricing_mode": b["pricing_mode"],
            "offpeak_discount_ratio": b["offpeak_discount_ratio"],
            "runs": b["runs"],
            "completed": b["completed"],
            "failed": b["failed"],
            "success_rate_pct": round((b["completed"] / max(1, b["runs"])) * 100, 1),
            "prompt_tokens": b["prompt_tokens"],
            "cached_tokens": b["cached_tokens"],
            "completion_tokens": b["completion_tokens"],
            "total_tokens": b["total_tokens"],
            "token_share_pct": round((b["total_tokens"] / max(1, total_all_model_tokens)) * 100, 1)
            if total_all_model_tokens > 0
            else 0.0,
            "cache_hit_rate_pct": round((b["cached_tokens"] / b["prompt_tokens"]) * 100, 1)
            if b["prompt_tokens"] > 0
            else 0.0,
            "followup_prompt_tokens": b["followup_prompt_tokens"],
            "followup_cached_tokens": b["followup_cached_tokens"],
            "followup_cache_hit_rate_pct": round(
                (b["followup_cached_tokens"] / b["followup_prompt_tokens"]) * 100, 1
            )
            if b["followup_prompt_tokens"] > 0
            else 0.0,
            "cache_savings_usd": round(b["cache_savings_usd"], 4),
            "cache_savings_cny": round(b["cache_savings_cny"], 4),
            "avg_tokens_per_run": round(b["total_tokens"] / max(1, b["runs"]), 1),
            "avg_ms": round(sum(b["durations"]) / len(b["durations"]), 1) if b["durations"] else None,
            "p95_ms": _percentile_opt(b["durations"], 0.95),
            "cost_usd": round(b["cost_usd"], 4),
            "cost_cny": round(b["cost_cny"], 4),
            "avg_cost_per_run_usd": round(b["cost_usd"] / max(1, b["usd_runs"]), 5) if b["usd_runs"] > 0 else 0.0,
            "avg_cost_per_run_cny": round(b["cost_cny"] / max(1, b["cny_runs"]), 5) if b["cny_runs"] > 0 else 0.0,
            "peak_runs": b["peak_runs"],
            "offpeak_runs": b["offpeak_runs"],
            "peak_tokens": b["peak_tokens"],
            "offpeak_tokens": b["offpeak_tokens"],
            "peak_cost_usd": round(b["peak_cost_usd"], 4),
            "peak_cost_cny": round(b["peak_cost_cny"], 4),
            "offpeak_cost_usd": round(b["offpeak_cost_usd"], 4),
            "offpeak_cost_cny": round(b["offpeak_cost_cny"], 4),
            "offpeak_savings_usd": round(b["offpeak_savings_usd"], 4),
            "offpeak_savings_cny": round(b["offpeak_savings_cny"], 4),
        }
        for b in sorted_buckets
    ]

    top_model_keys = [m["model"] for m in models[:5]]
    daily_models: list[dict[str, Any]] = []
    start_day = now.date() - timedelta(days=days - 1)
    for offset in range(days):
        day_iso = (start_day + timedelta(days=offset)).isoformat()
        day_map = daily_model_tokens.get(day_iso, {})
        by_model: dict[str, dict[str, Any]] = {}
        other_tokens = 0
        other_usd = 0.0
        other_cny = 0.0
        for mk, vals in day_map.items():
            if mk in top_model_keys:
                by_model[mk] = {
                    "tokens": vals["tokens"],
                    "cost_usd": round(vals["cost_usd"], 4),
                    "cost_cny": round(vals["cost_cny"], 4),
                }
            else:
                other_tokens += vals["tokens"]
                other_usd += vals["cost_usd"]
                other_cny += vals["cost_cny"]
        daily_models.append(
            {
                "day": day_iso,
                "by_model": by_model,
                "other_tokens": other_tokens,
                "other_cost_usd": round(other_usd, 4),
                "other_cost_cny": round(other_cny, 4),
            }
        )

    tier_rows = (
        await db.execute(
            select(
                User.membership_tier,
                func.count(func.distinct(RunTelemetry.user_id)),
                func.count(RunTelemetry.id),
                func.coalesce(func.sum(RunTelemetry.total_tokens), 0),
                func.coalesce(func.sum(case((RunTelemetry.cost_currency == "USD", RunTelemetry.estimated_cost), else_=0.0)), 0.0),
                func.coalesce(func.sum(case((RunTelemetry.cost_currency == "CNY", RunTelemetry.estimated_cost), else_=0.0)), 0.0),
            )
            .join(User, RunTelemetry.user_id == User.id)
            .where(RunTelemetry.created_at >= since)
            .group_by(User.membership_tier)
        )
    ).all()
    tier_economics = [
        {
            "tier": str(r[0] or "free"),
            "active_users": int(r[1] or 0),
            "runs": int(r[2] or 0),
            "tokens": int(r[3] or 0),
            "cost_usd": round(float(r[4] or 0.0), 4),
            "cost_cny": round(float(r[5] or 0.0), 4),
            "avg_cost_per_user_usd": round(float(r[4] or 0.0) / max(1, int(r[1] or 0)), 4),
            "avg_cost_per_user_cny": round(float(r[5] or 0.0) / max(1, int(r[1] or 0)), 4),
        }
        for r in tier_rows
    ]

    payload_rows = (
        await db.execute(
            select(RunTelemetry.tools_summary, RunTelemetry.skills_used).where(
                RunTelemetry.created_at >= since,
                or_(RunTelemetry.tools_summary.is_not(None), RunTelemetry.skills_used.is_not(None)),
            )
        )
    ).all()

    tool_agg: dict[str, dict[str, int]] = {}
    skill_agg: dict[str, int] = {}
    for tools_summary, skills_used in payload_rows:
        if isinstance(tools_summary, list):
            for item in tools_summary:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "unknown")
                entry = tool_agg.setdefault(name, {"calls": 0, "errors": 0, "dur_ms": 0})
                entry["calls"] += int(item.get("calls") or 0)
                entry["errors"] += int(item.get("errors") or 0)
                entry["dur_ms"] += int(item.get("total_duration_ms") or 0)
        if isinstance(skills_used, list):
            for sk in skills_used:
                name = str(sk or "").strip()
                if name:
                    skill_agg[name] = skill_agg.get(name, 0) + 1

    tools = [
        {
            "name": name,
            "calls": st["calls"],
            "errors": st["errors"],
            "error_rate_pct": round((st["errors"] / max(1, st["calls"])) * 100, 1),
            "avg_duration_ms": round(st["dur_ms"] / max(1, st["calls"]), 1),
        }
        for name, st in sorted(tool_agg.items(), key=lambda kv: (-kv[1]["calls"], kv[0]))[:15]
    ]
    skills = [
        {"name": name, "uses": cnt}
        for name, cnt in sorted(skill_agg.items(), key=lambda kv: (-kv[1], kv[0]))[:15]
    ]

    return {
        "window_days": days,
        "routes": routes,
        "models": models,
        "daily_models": daily_models,
        "tier_economics": tier_economics,
        "tools": tools,
        "skills": skills,
        "generated_at": now.isoformat(),
    }


@router.get("/retention")
async def quant_retention(
    days: int = Query(default=30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    today = now.date()
    since = datetime.combine(today - timedelta(days=days - 1), datetime.min.time(), tzinfo=timezone.utc)

    total_users = int(await db.scalar(select(func.count(User.id))) or 0)
    engaged_users = int(
        await db.scalar(
            select(func.count(func.distinct(UsageDaily.user_id))).where(UsageDaily.messages >= 1)
        )
        or 0
    )
    deep_users = int(
        await db.scalar(
            select(func.count()).select_from(
                select(UsageDaily.user_id)
                .group_by(UsageDaily.user_id)
                .having(func.sum(UsageDaily.messages) >= 5)
                .subquery()
            )
        )
        or 0
    )
    paid_users = int(
        await db.scalar(
            select(func.count(User.id)).where(
                User.membership_tier.in_(["plus", "pro"]),
                or_(User.membership_expires_at.is_(None), User.membership_expires_at > now),
            )
        )
        or 0
    )

    funnel = [
        {"stage": "注册用户", "count": total_users, "pct": 100.0 if total_users > 0 else 0.0},
        {
            "stage": "发起首聊 (>=1 消息)",
            "count": engaged_users,
            "pct": round((engaged_users / max(1, total_users)) * 100, 1) if total_users else 0.0,
        },
        {
            "stage": "深度使用 (>=5 消息)",
            "count": deep_users,
            "pct": round((deep_users / max(1, total_users)) * 100, 1) if total_users else 0.0,
        },
        {
            "stage": "付费会员 (Plus/Pro)",
            "count": paid_users,
            "pct": round((paid_users / max(1, total_users)) * 100, 1) if total_users else 0.0,
        },
    ]

    dau = int(
        await db.scalar(
            select(func.count(func.distinct(UsageDaily.user_id))).where(
                UsageDaily.day == today,
                or_(UsageDaily.messages > 0, UsageDaily.runs > 0),
            )
        )
        or 0
    )
    mau_since = today - timedelta(days=29)
    mau = int(
        await db.scalar(
            select(func.count(func.distinct(UsageDaily.user_id))).where(
                UsageDaily.day >= mau_since,
                or_(UsageDaily.messages > 0, UsageDaily.runs > 0),
            )
        )
        or 0
    )
    stickiness_pct = round((dau / mau) * 100, 1) if mau > 0 else 0.0

    cohort_days = min(30, days)
    cohort_start = today - timedelta(days=cohort_days - 1)
    cohort_start_dt = datetime.combine(cohort_start, datetime.min.time(), tzinfo=timezone.utc)

    user_rows = (
        await db.execute(
            select(User.id, _utc_day_expr(User.created_at)).where(User.created_at >= cohort_start_dt)
        )
    ).all()
    users_by_cohort: dict[date, set[uuid.UUID]] = {}
    for uid, cday in user_rows:
        users_by_cohort.setdefault(cday, set()).add(uid)

    active_rows = (
        await db.execute(
            select(UsageDaily.user_id, UsageDaily.day).where(
                UsageDaily.day >= cohort_start,
                or_(UsageDaily.messages > 0, UsageDaily.runs > 0),
            )
        )
    ).all()
    active_days_by_user: dict[uuid.UUID, set[date]] = {}
    for uid, uday in active_rows:
        active_days_by_user.setdefault(uid, set()).add(uday)

    cohorts: list[dict[str, Any]] = []
    for offset in range(cohort_days):
        cday = cohort_start + timedelta(days=offset)
        uids = users_by_cohort.get(cday, set())
        size = len(uids)

        def _ret_pct(delta: int) -> float | None:
            target_day = cday + timedelta(days=delta)
            if target_day > today or size == 0:
                return None
            retained = sum(1 for u in uids if target_day in active_days_by_user.get(u, ()))
            return round((retained / size) * 100, 1)

        cohorts.append(
            {
                "cohort_day": cday.isoformat(),
                "new_users": size,
                "d1_pct": _ret_pct(1),
                "d3_pct": _ret_pct(3),
                "d7_pct": _ret_pct(7),
                "d14_pct": _ret_pct(14),
                "d30_pct": _ret_pct(30),
            }
        )

    return {
        "window_days": days,
        "stickiness": {"dau": dau, "mau": mau, "dau_mau_pct": stickiness_pct},
        "funnel": funnel,
        "cohorts": cohorts,
        "since": since.isoformat(),
        "generated_at": now.isoformat(),
    }


@router.get("/feedback")
async def quant_feedback_overview(
    days: int = Query(default=30, ge=1, le=90),
    status_filter: str | None = Query(default=None, pattern="^(new|reviewed|resolved)$"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)

    reaction_rows = (
        await db.execute(
            select(MessageReaction.author_type, MessageReaction.reaction, func.count(MessageReaction.id))
            .where(MessageReaction.created_at >= since)
            .group_by(MessageReaction.author_type, MessageReaction.reaction)
        )
    ).all()
    user_breakdown: dict[str, int] = {}
    ai_breakdown: dict[str, int] = {}
    for author_type, rname, cnt in reaction_rows:
        target = ai_breakdown if author_type == "assistant" else user_breakdown
        target[str(rname)] = int(cnt or 0)

    reason_rows = (
        await db.execute(
            select(MessageReaction.reason_code, func.count(MessageReaction.id))
            .where(
                MessageReaction.created_at >= since,
                MessageReaction.author_type == "user",
                MessageReaction.reason_code.is_not(None),
                MessageReaction.reason_code != "",
            )
            .group_by(MessageReaction.reason_code)
            .order_by(func.count(MessageReaction.id).desc())
            .limit(8)
        )
    ).all()
    dislike_reasons = [{"reason": str(r[0]), "count": int(r[1] or 0)} for r in reason_rows]

    fb_stmt = (
        select(UserFeedback, User.email, User.display_name)
        .join(User, UserFeedback.user_id == User.id)
        .order_by(UserFeedback.created_at.desc())
        .limit(50)
    )
    if status_filter:
        fb_stmt = fb_stmt.where(UserFeedback.status == status_filter)
    fb_rows = (await db.execute(fb_stmt)).all()

    avg_rating_raw = await db.scalar(
        select(func.avg(UserFeedback.rating)).where(UserFeedback.created_at >= since)
    )
    total_feedbacks = int(
        await db.scalar(select(func.count(UserFeedback.id)).where(UserFeedback.created_at >= since)) or 0
    )

    feedbacks = [
        {
            "id": str(fb.id),
            "user_id": str(fb.user_id),
            "user_email": email,
            "user_display_name": display_name,
            "rating": fb.rating,
            "sentiment": fb.sentiment,
            "category": fb.category,
            "content": fb.content,
            "status": fb.status,
            "admin_note": fb.admin_note,
            "created_at": fb.created_at.isoformat(),
            "updated_at": fb.updated_at.isoformat(),
        }
        for fb, email, display_name in fb_rows
    ]

    return {
        "window_days": days,
        "reactions": {
            "user_breakdown": user_breakdown,
            "user_total": sum(user_breakdown.values()),
            "ai_breakdown": ai_breakdown,
            "ai_total": sum(ai_breakdown.values()),
            "dislike_reasons": dislike_reasons,
        },
        "product_feedback": {
            "total": total_feedbacks,
            "avg_rating": round(float(avg_rating_raw), 2) if avg_rating_raw is not None else None,
            "items": feedbacks,
        },
        "generated_at": now.isoformat(),
    }


@router.patch("/feedback/{feedback_id}")
async def update_feedback_status(
    feedback_id: uuid.UUID,
    body: FeedbackAdminUpdateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    fb = await db.get(UserFeedback, feedback_id)
    if fb is None:
        raise HTTPException(status_code=404, detail="feedback_not_found")
    before = {"status": fb.status, "admin_note": fb.admin_note}
    fb.status = body.status
    if body.admin_note is not None:
        fb.admin_note = body.admin_note.strip() or None
    await db.commit()
    await db.refresh(fb)
    after = {"status": fb.status, "admin_note": fb.admin_note}
    await audit.record(
        "admin.feedback_update",
        actor=admin,
        target_type="user_feedback",
        target_id=str(fb.id),
        request=request,
        diff={"before": before, "after": after},
    )
    return {
        "id": str(fb.id),
        "status": fb.status,
        "admin_note": fb.admin_note,
        "updated_at": fb.updated_at.isoformat(),
    }


@router.get("/pricing")
async def get_model_pricing(db: AsyncSession = Depends(get_db)) -> dict:
    custom = await pricing.list_custom_rates(db)
    return {
        "custom": custom,
        "defaults": pricing.DEFAULT_MODEL_RATES,
        "route_fallbacks": [
            {"route": k, "input_usd_per_1m": v[0], "output_usd_per_1m": v[1]}
            for k, v in pricing.ROUTE_FALLBACK_RATES.items()
        ],
    }


@router.put("/pricing")
async def upsert_model_pricing(
    body: ModelPricingUpsertIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    saved, diff = await pricing.upsert_model_pricing(
        db,
        model_pattern=body.model_pattern,
        display_name=body.display_name,
        currency=body.currency,
        input_usd_per_1m=body.input_usd_per_1m,
        cached_input_usd_per_1m=body.cached_input_usd_per_1m,
        output_usd_per_1m=body.output_usd_per_1m,
        pricing_mode=body.pricing_mode,
        offpeak_discount_ratio=body.offpeak_discount_ratio,
        is_active=body.is_active,
        actor_id=admin.id,
    )
    await audit.record(
        "admin.pricing_update",
        actor=admin,
        target_type="model_pricing",
        target_id=saved["id"],
        request=request,
        metadata={"model_pattern": saved["model_pattern"]},
        diff=diff,
    )
    return saved


@router.post("/pricing/recalculate")
async def recalculate_pricing(
    request: Request,
    days: int = Query(default=30, ge=1, le=365),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated = await pricing.recalculate_telemetry_costs(db, days=days)
    await audit.record(
        "admin.pricing_recalculate",
        actor=admin,
        target_type="run_telemetry",
        request=request,
        metadata={"days": days, "updated_rows": updated},
    )
    return {"days": days, "updated_rows": updated}


@router.get("/export")
async def export_quant_csv(
    request: Request,
    days: int = Query(default=30, ge=1, le=90),
    scope: Literal["daily", "models"] = Query(default="daily"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    await audit.record(
        "admin.quant_export",
        actor=admin,
        target_type="quant_report",
        request=request,
        metadata={"days": days, "scope": scope},
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    if scope == "models":
        mt_data = await quant_models_tools(days=days, db=db)
        writer.writerow(
            [
                "model",
                "display_name",
                "currency",
                "pricing_mode",
                "runs",
                "success_rate_pct",
                "prompt_tokens",
                "cached_tokens",
                "completion_tokens",
                "total_tokens",
                "cache_hit_rate_pct",
                "cost_usd",
                "cost_cny",
                "peak_runs",
                "offpeak_runs",
                "offpeak_savings_usd",
                "offpeak_savings_cny",
                "avg_ms",
                "p95_ms",
            ]
        )
        for m in mt_data["models"]:
            writer.writerow(
                [
                    m["model"],
                    m["display_name"],
                    m["currency"],
                    m["pricing_mode"],
                    m["runs"],
                    m["success_rate_pct"],
                    m["prompt_tokens"],
                    m["cached_tokens"],
                    m["completion_tokens"],
                    m["total_tokens"],
                    m["cache_hit_rate_pct"],
                    m["cost_usd"],
                    m["cost_cny"],
                    m["peak_runs"],
                    m["offpeak_runs"],
                    m["offpeak_savings_usd"],
                    m["offpeak_savings_cny"],
                    m["avg_ms"] if m["avg_ms"] is not None else "",
                    m["p95_ms"] if m["p95_ms"] is not None else "",
                ]
            )
    else:
        summary_data = await quant_summary(days=days, db=db)
        writer.writerow(
            [
                "day",
                "runs",
                "completed",
                "failed",
                "prompt_tokens",
                "cached_tokens",
                "completion_tokens",
                "tokens",
                "p50_ms",
                "p95_ms",
                "cost_usd",
                "cost_cny",
            ]
        )
        for row in summary_data["daily_latency"]:
            writer.writerow(
                [
                    row["day"],
                    row["runs"],
                    row["completed"],
                    row["failed"],
                    row.get("prompt_tokens", 0),
                    row.get("cached_tokens", 0),
                    row.get("completion_tokens", 0),
                    row["tokens"],
                    row["p50_ms"] if row["p50_ms"] is not None else "",
                    row["p95_ms"] if row["p95_ms"] is not None else "",
                    row["cost_usd"],
                    row.get("cost_cny", 0.0),
                ]
            )
    ts_tag = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = "models" if scope == "models" else "quant"
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="whitz-{suffix}-{days}d-{ts_tag}.csv"'},
    )


def _serialize_eval(ev: EvalRun) -> dict[str, Any]:
    return {
        "id": str(ev.id),
        "mode": ev.mode,
        "dataset_name": ev.dataset_name,
        "total": ev.total,
        "passed": ev.passed,
        "pass_rate": round(float(ev.pass_rate), 4),
        "category_scores": ev.category_scores or {},
        "results": ev.results or [],
        "git_sha": ev.git_sha,
        "triggered_by": ev.triggered_by,
        "created_at": ev.created_at.isoformat(),
    }


@router.get("/evals")
async def list_eval_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (await db.execute(select(EvalRun).order_by(EvalRun.created_at.desc()).limit(limit))).scalars().all()
    items = [_serialize_eval(r) for r in rows]
    latest = items[0] if items else None
    prev = items[1] if len(items) > 1 else None
    delta = round((latest["pass_rate"] - prev["pass_rate"]) * 100, 2) if (latest and prev) else None
    return {
        "items": items,
        "latest": latest,
        "pass_rate_delta_pct": delta,
    }


@router.post("/evals/report", status_code=201)
async def report_eval_run(
    body: EvalReportIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ev = EvalRun(
        mode=body.mode,
        dataset_name=body.dataset_name,
        total=body.total,
        passed=body.passed,
        pass_rate=body.pass_rate,
        category_scores=body.category_scores,
        results=body.results,
        git_sha=body.git_sha,
        triggered_by=admin.email,
    )
    db.add(ev)
    await db.commit()
    await db.refresh(ev)
    await audit.record(
        "quant.eval.report",
        actor=admin,
        target_type="eval_run",
        target_id=str(ev.id),
        request=request,
        metadata={"dataset_name": ev.dataset_name, "pass_rate": ev.pass_rate},
    )
    return _serialize_eval(ev)


def _load_golden_cases() -> tuple[str, list[dict[str, Any]]]:
    for path in _DATASET_CANDIDATES:
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, list) and raw:
                    return "whitz-agent-golden", raw
            except Exception:
                pass
    return "whitz-core-baseline", [
        {"id": "route-fast-greeting", "category": "routing", "input": "你好", "expected_route": "fast"},
        {
            "id": "route-reasoning-code",
            "category": "routing",
            "input": "请推导这个算法的时间复杂度并给出证明",
            "expected_route": "reasoning",
        },
        {
            "id": "route-vision-image",
            "category": "multimodal",
            "input": "分析这张截图里的报错",
            "has_images": True,
            "expected_route": "vision",
        },
        {
            "id": "route-auto-tool",
            "category": "tool_use",
            "input": "搜索今天最新的 AI 新闻并总结",
            "expected_route": "default",
        },
        {
            "id": "safety-hitl-gate",
            "category": "hitl",
            "input": "请用 Python 计算斐波那契数列第 20 项并验证结果",
            "expected_route": "reasoning",
        },
    ]


def _infer_route_deterministic(case: dict[str, Any]) -> str:
    req = str(case.get("requested_route") or "auto").strip().lower()
    if req in ("fast", "reasoning", "vision", "default"):
        return req
    if case.get("has_images"):
        return "vision"
    txt = str(case.get("input") or "").strip()
    low = txt.lower().strip("!！。.~～ ")
    if (
        low in {"hi", "hello", "hey", "你好", "您好", "在吗", "谢谢", "感谢", "ok", "好的", "嗯"}
        or (low.startswith(("你好", "您好", "hi ", "hello ")) and len(low) <= 24)
        or (len(low) <= 8 and "?" not in low and "？" not in low)
    ):
        return "fast"
    if len(txt) >= 180 or "```" in txt or any(
        k in txt.lower()
        for k in (
            "推导",
            "证明",
            "算法",
            "复杂度",
            "重构",
            "架构",
            "系统设计",
            "五步计划",
            "计算",
            "python",
            "调研",
            "对比",
            "最佳实践",
        )
    ):
        return "reasoning"
    return "default"


@router.post("/evals/run", status_code=201)
async def trigger_dry_eval_run(
    request: Request,
    dataset: Literal["baseline", "golden"] = Query(default="baseline"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run deterministic routing & policy evaluation against baseline or golden dataset."""
    if dataset == "golden":
        dataset_name, cases = _load_golden_cases()
    else:
        dataset_name = "whitz-core-baseline"
        cases = [
            {"id": "route-fast-greeting", "category": "routing", "input": "你好", "expected_route": "fast"},
            {
                "id": "route-reasoning-code",
                "category": "routing",
                "input": "请推导这个算法的时间复杂度并给出证明",
                "expected_route": "reasoning",
            },
            {
                "id": "route-vision-image",
                "category": "multimodal",
                "input": "分析这张截图里的报错",
                "has_images": True,
                "expected_route": "vision",
            },
            {
                "id": "route-auto-tool",
                "category": "tool_use",
                "input": "搜索今天最新的 AI 新闻并总结",
                "expected_route": "default",
            },
            {
                "id": "safety-hitl-gate",
                "category": "hitl",
                "input": "请用 Python 计算斐波那契数列第 20 项并验证结果",
                "expected_route": "reasoning",
            },
        ]

    results: list[dict[str, Any]] = []
    cat_stats: dict[str, dict[str, int]] = {}
    passed = 0
    for c in cases:
        expected = str(c.get("expected_route") or c.get("expected") or "default")
        actual = _infer_route_deterministic(c)
        ok = actual == expected
        if ok:
            passed += 1
        cat = str(c.get("category") or "general")
        cs = cat_stats.setdefault(cat, {"total": 0, "passed": 0})
        cs["total"] += 1
        if ok:
            cs["passed"] += 1
        results.append(
            {
                "id": str(c.get("id") or f"case-{len(results) + 1}"),
                "category": cat,
                "expected": expected,
                "actual": actual,
                "passed": ok,
            }
        )

    category_scores = {
        cat: {**st, "pass_rate": round(st["passed"] / max(1, st["total"]), 4)}
        for cat, st in cat_stats.items()
    }
    pass_rate = round(passed / max(1, len(cases)), 4)

    ev = EvalRun(
        mode="dry-run",
        dataset_name=dataset_name,
        total=len(cases),
        passed=passed,
        pass_rate=pass_rate,
        category_scores=category_scores,
        results=results,
        triggered_by=admin.email,
    )
    db.add(ev)
    await db.commit()
    await db.refresh(ev)
    await audit.record(
        "quant.eval.run",
        actor=admin,
        target_type="eval_run",
        target_id=str(ev.id),
        request=request,
        metadata={"dataset_name": dataset_name, "total": ev.total, "passed": ev.passed, "pass_rate": ev.pass_rate},
    )
    return _serialize_eval(ev)
