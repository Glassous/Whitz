"""Admin endpoints for managing LLM models, credit multipliers, tier gating, and system roles."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db.models import LlmModel, User
from app.db.session import get_db
from app.services import audit, model_registry

router = APIRouter(prefix="/api/admin/models", tags=["admin-models"], dependencies=[Depends(require_admin)])

ThinkingParamStyleLiteral = Literal[
    "auto",
    "deepseek",
    "qwen",
    "openai",
    "anthropic",
    "gemini",
    "gemini_config",
    "openrouter",
    "doubao",
    "glm",
    "kimi",
    "minimax",
    "none",
]


class AdminModelCreateIn(BaseModel):
    slug: str | None = Field(default=None, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=300)
    provider_name: str = Field(default="", max_length=80)
    icon: str = Field(default="", max_length=64)
    base_url: str = Field(min_length=1, max_length=512)
    upstream_model: str = Field(min_length=1, max_length=160)
    api_key: str = Field(default="", max_length=1024)
    copy_api_key_from_model_id: uuid.UUID | None = None
    min_tier: Literal["free", "plus", "pro"] = "free"
    credit_multiplier: float = Field(default=1.0, gt=0.0, le=100.0)
    currency: Literal["USD", "CNY"] = "USD"
    input_usd_per_1m: float = Field(default=0.0, ge=0.0, le=10000.0)
    cached_input_usd_per_1m: float = Field(default=0.0, ge=0.0, le=10000.0)
    output_usd_per_1m: float = Field(default=0.0, ge=0.0, le=10000.0)
    pricing_mode: Literal["standard", "auto_offpeak", "offpeak"] = "standard"
    offpeak_discount_ratio: float = Field(default=1.0, ge=0.01, le=1.0)
    supports_vision: bool = False
    supports_thinking: bool = False
    thinking_param_style: ThinkingParamStyleLiteral = "auto"
    supports_native_pdf: bool = False
    supports_tools: bool = True
    context_window: int = Field(default=128000, ge=1024, le=4000000)
    max_output_tokens: int = Field(default=8192, ge=256, le=262144)
    system_roles: list[str] = Field(default_factory=list, max_length=5)
    is_user_selectable: bool = True
    desktop_enabled: bool = True
    is_enabled: bool = True
    sort_order: int = Field(default=100, ge=0, le=10000)


class AdminModelUpdateIn(BaseModel):
    slug: str | None = Field(default=None, max_length=64)
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    provider_name: str | None = Field(default=None, max_length=80)
    icon: str | None = Field(default=None, max_length=64)
    base_url: str | None = Field(default=None, min_length=1, max_length=512)
    upstream_model: str | None = Field(default=None, min_length=1, max_length=160)
    api_key: str | None = Field(default=None, max_length=1024)
    copy_api_key_from_model_id: uuid.UUID | None = None
    clear_api_key: bool = False
    min_tier: Literal["free", "plus", "pro"] | None = None
    credit_multiplier: float | None = Field(default=None, gt=0.0, le=100.0)
    currency: Literal["USD", "CNY"] | None = None
    input_usd_per_1m: float | None = Field(default=None, ge=0.0, le=10000.0)
    cached_input_usd_per_1m: float | None = Field(default=None, ge=0.0, le=10000.0)
    output_usd_per_1m: float | None = Field(default=None, ge=0.0, le=10000.0)
    pricing_mode: Literal["standard", "auto_offpeak", "offpeak"] | None = None
    offpeak_discount_ratio: float | None = Field(default=None, ge=0.01, le=1.0)
    supports_vision: bool | None = None
    supports_thinking: bool | None = None
    thinking_param_style: ThinkingParamStyleLiteral | None = None
    supports_native_pdf: bool | None = None
    supports_tools: bool | None = None
    context_window: int | None = Field(default=None, ge=1024, le=4000000)
    max_output_tokens: int | None = Field(default=None, ge=256, le=262144)
    system_roles: list[str] | None = Field(default=None, max_length=5)
    is_user_selectable: bool | None = None
    desktop_enabled: bool | None = None
    is_enabled: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10000)


class AdminModelProbeIn(BaseModel):
    base_url: str = Field(min_length=1, max_length=512)
    upstream_model: str = Field(min_length=1, max_length=160)
    api_key: str = Field(default="", max_length=1024)
    model_id: uuid.UUID | None = None


class AdminModelSortNormalizeIn(BaseModel):
    """按给定顺序把排序权重规整为 10 的整数倍；不传则使用当前排序。"""

    ordered_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)


@router.get("")
async def list_admin_models(db: AsyncSession = Depends(get_db)) -> dict:
    rows = list(
        (
            await db.execute(
                select(LlmModel).order_by(LlmModel.sort_order.asc(), LlmModel.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    items = [model_registry.serialize_admin_model(r) for r in rows]
    role_map: dict[str, dict | None] = {role: None for role in model_registry.VALID_SYSTEM_ROLES}
    for item in items:
        if not item["is_enabled"]:
            continue
        for role in item["system_roles"]:
            if role in role_map and role_map[role] is None:
                role_map[role] = {
                    "id": item["id"],
                    "slug": item["slug"],
                    "display_name": item["display_name"],
                    "min_tier": item["min_tier"],
                }
    return {"items": items, "roles": role_map}


@router.post("/normalize-sort")
async def normalize_model_sort_order(
    body: AdminModelSortNormalizeIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """按当前展示顺序把 sort_order 规整为 10、20、30…，便于后续手工插入。"""
    rows = list(
        (
            await db.execute(
                select(LlmModel).order_by(LlmModel.sort_order.asc(), LlmModel.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    pending = {row.id: row for row in rows}
    ordered: list[LlmModel] = []
    for model_id in body.ordered_ids:
        row = pending.pop(model_id, None)
        if row is not None:
            ordered.append(row)
    # 未出现在 ordered_ids 里的模型保持原有相对顺序，排在最后
    ordered.extend(row for row in rows if row.id in pending)

    before: dict[str, int] = {}
    after: dict[str, int] = {}
    changed = 0
    for index, row in enumerate(ordered, start=1):
        target = index * 10
        current = int(row.sort_order or 0)
        before[str(row.id)] = current
        after[str(row.id)] = target
        if current != target:
            row.sort_order = target
            changed += 1
    # 顺序本身发生变化（例如前端按当前展示顺序提交）时也要落库
    order_changed = [row.id for row in ordered] != [row.id for row in rows]
    if changed or order_changed:
        await db.commit()
        await model_registry.bump_version()
        await audit.record(
            "admin.model_sort_normalize",
            actor=admin,
            target_type="llm_model",
            target_id="bulk",
            request=request,
            metadata={"total": len(ordered), "changed": changed},
            diff={"before": before, "after": after},
        )
    return {
        "ok": True,
        "total": len(ordered),
        "changed": changed,
        "items": [
            {"id": str(row.id), "slug": row.slug, "sort_order": int(row.sort_order or 0)}
            for row in ordered
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_admin_model(
    body: AdminModelCreateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        clean_slug = model_registry.normalize_slug(body.slug, body.display_name)
        safe_base = model_registry.validate_base_url(body.base_url)
        roles = model_registry.normalize_roles(body.system_roles)
        tier = model_registry.normalize_min_tier(body.min_tier)
        t_style = model_registry.normalize_thinking_style(body.thinking_param_style)
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    dup = await db.scalar(select(LlmModel.id).where(LlmModel.slug == clean_slug))
    if dup is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"模型标识 `{clean_slug}` 已存在")

    # If this is the first enabled model and no default role was explicitly picked, make it default
    existing_count = len(
        (await db.execute(select(LlmModel.id))).scalars().all()
    )
    if existing_count == 0 and body.is_enabled and "default" not in roles:
        roles = ["default", *roles]

    await model_registry.clear_roles_from_others(db, roles)
    enc_key, key_hint = model_registry.encrypt_secret(body.api_key)
    if not enc_key and body.copy_api_key_from_model_id is not None:
        src_row = await db.get(LlmModel, body.copy_api_key_from_model_id)
        if src_row is not None and src_row.encrypted_api_key:
            enc_key = src_row.encrypted_api_key
            key_hint = src_row.api_key_hint

    row = LlmModel(
        slug=clean_slug,
        display_name=body.display_name.strip()[:120],
        description=body.description.strip()[:300],
        provider_name=body.provider_name.strip()[:80],
        icon=model_registry.normalize_icon(body.icon),
        base_url=safe_base,
        upstream_model=body.upstream_model.strip()[:160],
        encrypted_api_key=enc_key,
        api_key_hint=key_hint,
        min_tier=tier,
        credit_multiplier=round(max(0.01, float(body.credit_multiplier)), 4),
        currency=body.currency,
        input_usd_per_1m=max(0.0, float(body.input_usd_per_1m)),
        cached_input_usd_per_1m=max(0.0, float(body.cached_input_usd_per_1m)),
        output_usd_per_1m=max(0.0, float(body.output_usd_per_1m)),
        pricing_mode=body.pricing_mode,
        offpeak_discount_ratio=max(0.01, min(1.0, float(body.offpeak_discount_ratio))),
        supports_vision=bool(body.supports_vision),
        supports_thinking=bool(body.supports_thinking),
        thinking_param_style=t_style,
        supports_native_pdf=bool(body.supports_native_pdf),
        supports_tools=bool(body.supports_tools),
        context_window=int(body.context_window),
        max_output_tokens=int(body.max_output_tokens),
        system_roles=roles,
        is_user_selectable=bool(body.is_user_selectable),
        desktop_enabled=bool(body.desktop_enabled),
        is_enabled=bool(body.is_enabled),
        sort_order=int(body.sort_order),
        created_by=admin.id,
        updated_by=admin.id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    await model_registry.bump_version()

    data = model_registry.serialize_admin_model(row)
    await audit.record(
        "admin.model_create",
        actor=admin,
        target_type="llm_model",
        target_id=str(row.id),
        request=request,
        metadata={
            "slug": row.slug,
            "min_tier": row.min_tier,
            "credit_multiplier": row.credit_multiplier,
            "system_roles": row.system_roles,
        },
    )
    return data


@router.patch("/{model_id}")
async def update_admin_model(
    model_id: uuid.UUID,
    body: AdminModelUpdateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.get(LlmModel, model_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "模型不存在")

    before = {
        "slug": row.slug,
        "min_tier": row.min_tier,
        "credit_multiplier": float(row.credit_multiplier or 1.0),
        "is_enabled": bool(row.is_enabled),
        "system_roles": list(row.system_roles or []),
    }

    try:
        if body.slug is not None:
            clean_slug = model_registry.normalize_slug(body.slug, body.display_name or row.display_name)
            if clean_slug != row.slug:
                dup = await db.scalar(
                    select(LlmModel.id).where(LlmModel.slug == clean_slug, LlmModel.id != row.id)
                )
                if dup is not None:
                    raise HTTPException(status.HTTP_409_CONFLICT, f"模型标识 `{clean_slug}` 已存在")
                row.slug = clean_slug
        if body.display_name is not None:
            row.display_name = body.display_name.strip()[:120]
        if body.description is not None:
            row.description = body.description.strip()[:300]
        if body.provider_name is not None:
            row.provider_name = body.provider_name.strip()[:80]
        if body.icon is not None:
            row.icon = model_registry.normalize_icon(body.icon)
        if body.base_url is not None:
            row.base_url = model_registry.validate_base_url(body.base_url)
        if body.upstream_model is not None:
            row.upstream_model = body.upstream_model.strip()[:160]
        if body.clear_api_key:
            row.encrypted_api_key = None
            row.api_key_hint = None
        elif body.api_key is not None and body.api_key.strip():
            enc_key, key_hint = model_registry.encrypt_secret(body.api_key)
            row.encrypted_api_key = enc_key
            row.api_key_hint = key_hint
        elif body.copy_api_key_from_model_id is not None and body.copy_api_key_from_model_id != row.id:
            src_row = await db.get(LlmModel, body.copy_api_key_from_model_id)
            if src_row is not None and src_row.encrypted_api_key:
                row.encrypted_api_key = src_row.encrypted_api_key
                row.api_key_hint = src_row.api_key_hint
        if body.min_tier is not None:
            row.min_tier = model_registry.normalize_min_tier(body.min_tier)
        if body.credit_multiplier is not None:
            row.credit_multiplier = round(max(0.01, float(body.credit_multiplier)), 4)
        if body.currency is not None:
            row.currency = body.currency
        if body.input_usd_per_1m is not None:
            row.input_usd_per_1m = max(0.0, float(body.input_usd_per_1m))
        if body.cached_input_usd_per_1m is not None:
            row.cached_input_usd_per_1m = max(0.0, float(body.cached_input_usd_per_1m))
        if body.output_usd_per_1m is not None:
            row.output_usd_per_1m = max(0.0, float(body.output_usd_per_1m))
        if body.pricing_mode is not None:
            row.pricing_mode = body.pricing_mode
        if body.offpeak_discount_ratio is not None:
            row.offpeak_discount_ratio = max(0.01, min(1.0, float(body.offpeak_discount_ratio)))
        if body.supports_vision is not None:
            row.supports_vision = bool(body.supports_vision)
        if body.supports_thinking is not None:
            row.supports_thinking = bool(body.supports_thinking)
        if body.thinking_param_style is not None:
            row.thinking_param_style = model_registry.normalize_thinking_style(body.thinking_param_style)
        if body.supports_native_pdf is not None:
            row.supports_native_pdf = bool(body.supports_native_pdf)
        if body.supports_tools is not None:
            row.supports_tools = bool(body.supports_tools)
        if body.context_window is not None:
            row.context_window = int(body.context_window)
        if body.max_output_tokens is not None:
            row.max_output_tokens = int(body.max_output_tokens)
        if body.system_roles is not None:
            roles = model_registry.normalize_roles(body.system_roles)
            await model_registry.clear_roles_from_others(db, roles, exclude_id=row.id)
            row.system_roles = roles
        if body.is_user_selectable is not None:
            row.is_user_selectable = bool(body.is_user_selectable)
        if body.desktop_enabled is not None:
            row.desktop_enabled = bool(body.desktop_enabled)
        if body.is_enabled is not None:
            row.is_enabled = bool(body.is_enabled)
        if body.sort_order is not None:
            row.sort_order = int(body.sort_order)
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    row.updated_by = admin.id
    await db.commit()
    await db.refresh(row)
    await model_registry.bump_version()

    data = model_registry.serialize_admin_model(row)
    after = {
        "slug": row.slug,
        "min_tier": row.min_tier,
        "credit_multiplier": float(row.credit_multiplier or 1.0),
        "is_enabled": bool(row.is_enabled),
        "system_roles": list(row.system_roles or []),
    }
    await audit.record(
        "admin.model_update",
        actor=admin,
        target_type="llm_model",
        target_id=str(row.id),
        request=request,
        metadata={"slug": row.slug},
        diff={"before": before, "after": after},
    )
    return data


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_admin_model(
    model_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    row = await db.get(LlmModel, model_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "模型不存在")
    slug = row.slug
    await db.delete(row)
    await db.commit()
    await model_registry.bump_version()
    await audit.record(
        "admin.model_delete",
        actor=admin,
        target_type="llm_model",
        target_id=str(model_id),
        request=request,
        metadata={"slug": slug},
    )


@router.post("/test-draft")
async def test_draft_model(
    body: AdminModelProbeIn,
    db: AsyncSession = Depends(get_db),
) -> dict:
    api_key = body.api_key.strip()
    if not api_key and body.model_id is not None:
        existing = await db.get(LlmModel, body.model_id)
        if existing is not None:
            api_key = model_registry.decrypt_secret(existing.encrypted_api_key)
    try:
        result = await model_registry.probe_model_endpoint(
            base_url=body.base_url,
            api_key=api_key,
            upstream_model=body.upstream_model,
        )
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    if not result.get("ok"):
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            str(result.get("detail") or "连通性测试失败：上游没有返回有效回复"),
        )
    return result


@router.post("/{model_id}/test")
async def test_saved_model(
    model_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.get(LlmModel, model_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "模型不存在")
    api_key = model_registry.decrypt_secret(row.encrypted_api_key)
    try:
        result = await model_registry.probe_model_endpoint(
            base_url=row.base_url,
            api_key=api_key,
            upstream_model=row.upstream_model,
        )
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    if not result.get("ok"):
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            str(result.get("detail") or "连通性测试失败：上游没有返回有效回复"),
        )
    return result
