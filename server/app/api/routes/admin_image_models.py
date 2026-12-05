"""Admin endpoints for managing OpenAI-Images compatible image generation models."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db.models import ImageGenerationLog, ImageModel, LlmModel, User
from app.db.session import get_db
from app.services import audit, image_registry, model_registry

router = APIRouter(
    prefix="/api/admin/image-models",
    tags=["admin-image-models"],
    dependencies=[Depends(require_admin)],
)


class AdminImageModelCreateIn(BaseModel):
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
    credits_per_image: float = Field(default=5.0, ge=0.0, le=10000.0)
    currency: Literal["USD", "CNY"] = "USD"
    price_per_image: float = Field(default=0.0, ge=0.0, le=10000.0)
    supported_ratios: list[str] = Field(
        default_factory=lambda: list(image_registry.DEFAULT_RATIOS),
        max_length=12,
    )
    size_map: dict[str, str] = Field(
        default_factory=lambda: dict(image_registry.DEFAULT_SIZE_MAP),
    )
    supports_edits: bool = True
    extra_params: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False
    is_user_selectable: bool = True
    is_enabled: bool = True
    sort_order: int = Field(default=100, ge=0, le=10000)


class AdminImageModelUpdateIn(BaseModel):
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
    credits_per_image: float | None = Field(default=None, ge=0.0, le=10000.0)
    currency: Literal["USD", "CNY"] | None = None
    price_per_image: float | None = Field(default=None, ge=0.0, le=10000.0)
    supported_ratios: list[str] | None = Field(default=None, max_length=12)
    size_map: dict[str, str] | None = None
    supports_edits: bool | None = None
    extra_params: dict[str, Any] | None = None
    is_default: bool | None = None
    is_user_selectable: bool | None = None
    is_enabled: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10000)


class AdminImageModelProbeIn(BaseModel):
    model_id: uuid.UUID | None = None
    copy_api_key_from_model_id: uuid.UUID | None = None
    base_url: str = Field(min_length=1, max_length=512)
    upstream_model: str = Field(min_length=1, max_length=160)
    api_key: str = Field(default="", max_length=1024)


async def _clear_default_from_others(db: AsyncSession, *, exclude_id: uuid.UUID | None = None) -> None:
    stmt = update(ImageModel).values(is_default=False)
    if exclude_id is not None:
        stmt = stmt.where(ImageModel.id != exclude_id)
    await db.execute(stmt)


async def _resolve_copied_api_key(db: AsyncSession, source_id: uuid.UUID | None) -> str:
    if source_id is None:
        return ""
    src_img = await db.get(ImageModel, source_id)
    if src_img and src_img.encrypted_api_key:
        return model_registry.decrypt_secret(src_img.encrypted_api_key)
    src_llm = await db.get(LlmModel, source_id)
    if src_llm and src_llm.encrypted_api_key:
        return model_registry.decrypt_secret(src_llm.encrypted_api_key)
    return ""


@router.get("")
async def list_image_models(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rows = (
        await db.execute(select(ImageModel).order_by(ImageModel.sort_order.asc(), ImageModel.created_at.asc()))
    ).scalars().all()
    items = [image_registry.serialize_admin_image_model(r) for r in rows]
    default_item = next((i for i in items if i["is_default"] and i["is_enabled"]), None)
    return {
        "items": items,
        "default_id": default_item["id"] if default_item else None,
    }


@router.get("/stats")
async def get_image_generation_stats(
    days: int = 30,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    from datetime import datetime, timedelta, timezone

    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))
    rows = (
        await db.execute(
            select(
                ImageGenerationLog.model_slug,
                func.count(ImageGenerationLog.id),
                func.coalesce(func.sum(case((ImageGenerationLog.status == "completed", 1), else_=0)), 0),
                func.coalesce(func.sum(ImageGenerationLog.credits_charged), 0.0),
                func.coalesce(
                    func.sum(case((ImageGenerationLog.cost_currency == "USD", ImageGenerationLog.cost_amount), else_=0.0)),
                    0.0,
                ),
                func.coalesce(
                    func.sum(case((ImageGenerationLog.cost_currency == "CNY", ImageGenerationLog.cost_amount), else_=0.0)),
                    0.0,
                ),
            )
            .where(ImageGenerationLog.created_at >= since)
            .group_by(ImageGenerationLog.model_slug)
        )
    ).all()

    by_model: list[dict[str, Any]] = []
    total_calls = 0
    completed_calls = 0
    total_credits = 0.0
    total_cost_usd = 0.0
    total_cost_cny = 0.0
    for slug, cnt, ok_cnt, cred, usd, cny in rows:
        c = int(cnt or 0)
        ok = int(ok_cnt or 0)
        cr = float(cred or 0.0)
        u = round(float(usd or 0.0), 4)
        y = round(float(cny or 0.0), 4)
        total_calls += c
        completed_calls += ok
        total_credits += cr
        total_cost_usd += u
        total_cost_cny += y
        by_model.append(
            {
                "model_slug": slug,
                "calls": c,
                "completed_calls": ok,
                "credits_charged": round(cr, 2),
                "cost_usd": u,
                "cost_cny": y,
            }
        )
    return {
        "days": days,
        "total_calls": total_calls,
        "completed_calls": completed_calls,
        "failed_calls": max(0, total_calls - completed_calls),
        "total_credits": round(total_credits, 2),
        "total_cost_usd": round(total_cost_usd, 4),
        "total_cost_cny": round(total_cost_cny, 4),
        "by_model": by_model,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_image_model(
    body: AdminImageModelCreateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        slug = model_registry.normalize_slug(body.slug, body.display_name)
        base_url = model_registry.validate_base_url(body.base_url)
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    existing = (await db.execute(select(ImageModel).where(ImageModel.slug == slug))).scalars().first()
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"模型 Slug「{slug}」已存在")

    raw_key = (body.api_key or "").strip()
    if not raw_key and body.copy_api_key_from_model_id:
        raw_key = await _resolve_copied_api_key(db, body.copy_api_key_from_model_id)
    encrypted_key, key_hint = model_registry.encrypt_secret(raw_key)

    row = ImageModel(
        slug=slug,
        display_name=body.display_name.strip(),
        description=body.description.strip(),
        provider_name=body.provider_name.strip(),
        icon=model_registry.normalize_icon(body.icon),
        base_url=base_url,
        upstream_model=body.upstream_model.strip(),
        encrypted_api_key=encrypted_key,
        api_key_hint=key_hint,
        min_tier=model_registry.normalize_min_tier(body.min_tier),
        credits_per_image=float(body.credits_per_image),
        currency=image_registry.normalize_currency(body.currency),
        price_per_image=float(body.price_per_image),
        supported_ratios=image_registry.normalize_ratios(body.supported_ratios),
        size_map=image_registry.normalize_size_map(body.size_map),
        supports_edits=bool(body.supports_edits),
        extra_params=dict(body.extra_params or {}),
        is_default=bool(body.is_default),
        is_user_selectable=bool(body.is_user_selectable),
        is_enabled=bool(body.is_enabled),
        sort_order=int(body.sort_order),
        created_by=admin.id,
        updated_by=admin.id,
    )
    if row.is_default:
        await _clear_default_from_others(db)

    db.add(row)
    await db.commit()
    await db.refresh(row)
    await image_registry.bump_version()
    await audit.log(
        db,
        actor=admin,
        action="admin.image_model.create",
        target_type="image_model",
        target_id=str(row.id),
        detail={"slug": row.slug, "upstream_model": row.upstream_model},
        request=request,
    )
    return image_registry.serialize_admin_image_model(row)


@router.patch("/{model_id}")
async def update_image_model(
    model_id: uuid.UUID,
    body: AdminImageModelUpdateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(ImageModel, model_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "生图模型不存在")

    if body.slug is not None:
        try:
            new_slug = model_registry.normalize_slug(body.slug, body.display_name or row.display_name)
        except model_registry.ModelRegistryError as exc:
            raise HTTPException(exc.status_code, exc.detail) from exc
        if new_slug != row.slug:
            dup = (await db.execute(select(ImageModel).where(ImageModel.slug == new_slug))).scalars().first()
            if dup is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, f"模型 Slug「{new_slug}」已存在")
            row.slug = new_slug

    if body.display_name is not None:
        row.display_name = body.display_name.strip()
    if body.description is not None:
        row.description = body.description.strip()
    if body.provider_name is not None:
        row.provider_name = body.provider_name.strip()
    if body.icon is not None:
        row.icon = model_registry.normalize_icon(body.icon)
    if body.base_url is not None:
        try:
            row.base_url = model_registry.validate_base_url(body.base_url)
        except model_registry.ModelRegistryError as exc:
            raise HTTPException(exc.status_code, exc.detail) from exc
    if body.upstream_model is not None:
        row.upstream_model = body.upstream_model.strip()

    if body.clear_api_key:
        row.encrypted_api_key = None
        row.api_key_hint = None
    elif body.api_key is not None and body.api_key.strip():
        row.encrypted_api_key, row.api_key_hint = model_registry.encrypt_secret(body.api_key.strip())
    elif body.copy_api_key_from_model_id:
        raw_key = await _resolve_copied_api_key(db, body.copy_api_key_from_model_id)
        if raw_key:
            row.encrypted_api_key, row.api_key_hint = model_registry.encrypt_secret(raw_key)

    if body.min_tier is not None:
        row.min_tier = model_registry.normalize_min_tier(body.min_tier)
    if body.credits_per_image is not None:
        row.credits_per_image = float(body.credits_per_image)
    if body.currency is not None:
        row.currency = image_registry.normalize_currency(body.currency)
    if body.price_per_image is not None:
        row.price_per_image = float(body.price_per_image)
    if body.supported_ratios is not None:
        row.supported_ratios = image_registry.normalize_ratios(body.supported_ratios)
    if body.size_map is not None:
        row.size_map = image_registry.normalize_size_map(body.size_map)
    if body.supports_edits is not None:
        row.supports_edits = bool(body.supports_edits)
    if body.extra_params is not None:
        row.extra_params = dict(body.extra_params)
    if body.is_user_selectable is not None:
        row.is_user_selectable = bool(body.is_user_selectable)
    if body.is_enabled is not None:
        row.is_enabled = bool(body.is_enabled)
    if body.sort_order is not None:
        row.sort_order = int(body.sort_order)
    if body.is_default is not None:
        row.is_default = bool(body.is_default)
        if row.is_default:
            await _clear_default_from_others(db, exclude_id=row.id)

    row.updated_by = admin.id
    await db.commit()
    await db.refresh(row)
    await image_registry.bump_version()
    await audit.log(
        db,
        actor=admin,
        action="admin.image_model.update",
        target_type="image_model",
        target_id=str(row.id),
        detail={"slug": row.slug},
        request=request,
    )
    return image_registry.serialize_admin_image_model(row)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_image_model(
    model_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    row = await db.get(ImageModel, model_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "生图模型不存在")
    slug = row.slug
    await db.delete(row)
    await db.commit()
    await image_registry.bump_version()
    await audit.log(
        db,
        actor=admin,
        action="admin.image_model.delete",
        target_type="image_model",
        target_id=str(model_id),
        detail={"slug": slug},
        request=request,
    )


@router.post("/probe")
async def probe_image_model(
    body: AdminImageModelProbeIn,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    api_key = (body.api_key or "").strip()
    if not api_key and body.model_id:
        row = await db.get(ImageModel, body.model_id)
        if row and row.encrypted_api_key:
            api_key = model_registry.decrypt_secret(row.encrypted_api_key)
    if not api_key and body.copy_api_key_from_model_id:
        api_key = await _resolve_copied_api_key(db, body.copy_api_key_from_model_id)
    try:
        return await image_registry.probe_image_model_endpoint(
            base_url=body.base_url,
            upstream_model=body.upstream_model,
            api_key=api_key,
        )
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
