"""OpenAI-Images compatible generation & edit gateway with workspace persistence and billing."""

from __future__ import annotations

import base64
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Conversation, ConversationFile, ImageGenerationLog, User
from app.services import cos, file_chunks, file_parser, file_types, membership, realtime_bus
from app.services.image_registry import (
    RuntimeImageModel,
    build_openai_images_url,
    resolve_size_for_ratio,
    resolve_user_image_model,
)
from app.services.model_registry import _extract_error_detail

logger = logging.getLogger("whitz.image_gateway")


class ImageGatewayError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _detect_image_format(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp", "image/webp"
    if raw.startswith((b"GIF87a", b"GIF89a")):
        return ".gif", "image/gif"
    return ".png", "image/png"


async def resolve_source_image_file(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    source_file_id: str | None,
) -> ConversationFile | None:
    raw_ref = (source_file_id or "").strip()
    if not raw_ref:
        return None
    if raw_ref.lower() == "latest":
        stmt = (
            select(ConversationFile)
            .where(
                ConversationFile.conversation_id == conversation_id,
                ConversationFile.user_id == user_id,
                ConversationFile.category == "image",
                ConversationFile.status == "ready",
            )
            .order_by(ConversationFile.created_at.desc())
            .limit(1)
        )
        return (await db.execute(stmt)).scalars().first()

    try:
        fid = uuid.UUID(raw_ref)
    except ValueError as exc:
        raise ImageGatewayError(422, f"无效的源图片 ID: {raw_ref}") from exc

    row = await db.get(ConversationFile, fid)
    if row is None or row.user_id != user_id or row.status != "ready":
        raise ImageGatewayError(404, "指定的源图片不存在或无权访问")
    if row.category != "image":
        raise ImageGatewayError(422, "指定的文件不是图片类型，无法用于图像编辑")
    return row


async def preflight_image_request(
    db: AsyncSession,
    *,
    user: User,
    conversation_id: uuid.UUID,
    aspect_ratio: str | None = None,
    source_file_id: str | None = None,
    requested_model_id: str | None = None,
) -> dict[str, Any]:
    model = await resolve_user_image_model(db, user, requested_model_id=requested_model_id)
    eff_ratio, eff_size = resolve_size_for_ratio(model, aspect_ratio)

    source_row: ConversationFile | None = None
    if source_file_id:
        source_row = await resolve_source_image_file(
            db,
            user_id=user.id,
            conversation_id=conversation_id,
            source_file_id=source_file_id,
        )
        if source_row is None and source_file_id.strip().lower() == "latest":
            raise ImageGatewayError(404, "当前对话工作区中还没有可修改的图片")
        if source_row is not None and not model.supports_edits:
            raise ImageGatewayError(
                422,
                f"当前生图模型「{model.display_name}」未开启图像编辑（/images/edits）能力",
            )

    credit_info = await membership.status(db, user)
    remaining = float(credit_info.get("remaining") or 0.0)
    if model.credits_per_image > 0 and remaining < model.credits_per_image:
        raise ImageGatewayError(
            402,
            f"积分不足：本次生图需要 {model.credits_per_image:g} 积分，当前剩余 {remaining:g} 积分",
        )

    return {
        "model_id": str(model.id),
        "model_slug": model.slug,
        "model_name": model.display_name,
        "provider_name": model.provider_name,
        "credits_per_image": model.credits_per_image,
        "aspect_ratio": eff_ratio,
        "size": eff_size,
        "supported_ratios": list(model.supported_ratios),
        "supports_edits": model.supports_edits,
        "mode": "edit" if source_row is not None else "generate",
        "source_file_id": str(source_row.id) if source_row is not None else None,
        "source_filename": source_row.filename if source_row is not None else None,
        "remaining_credits": remaining,
    }


async def _extract_image_bytes(
    body: Any,
    *,
    timeout_seconds: float = 45.0,
) -> bytes:
    data_items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data_items, list) or not data_items:
        raise ImageGatewayError(502, "生图接口未返回有效图片数据")
    first = data_items[0]
    if not isinstance(first, dict):
        raise ImageGatewayError(502, "生图接口返回格式异常")

    b64 = first.get("b64_json")
    if isinstance(b64, str) and b64.strip():
        try:
            return base64.b64decode(b64.strip())
        except Exception as exc:
            raise ImageGatewayError(502, f"生图结果 Base64 解码失败: {exc}") from exc

    img_url = first.get("url")
    if isinstance(img_url, str) and img_url.strip().startswith(("http://", "https://")):
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True, trust_env=False) as client:
                dl = await client.get(img_url.strip())
                dl.raise_for_status()
                if len(dl.content) > 25 * 1024 * 1024:
                    raise ImageGatewayError(502, "生成的图片体积超过 25MB 上限")
                return dl.content
        except ImageGatewayError:
            raise
        except Exception as exc:
            raise ImageGatewayError(502, f"下载生成图片失败: {exc}") from exc

    raise ImageGatewayError(502, "生图接口未返回 b64_json 或可下载的图片 URL")


async def generate_and_persist_image(
    db: AsyncSession,
    *,
    user: User,
    conversation_id: uuid.UUID,
    prompt: str,
    aspect_ratio: str | None = None,
    source_file_id: str | None = None,
    source_image_bytes: tuple[bytes, str, str] | None = None,
    requested_model_id: str | None = None,
    call_id: str | None = None,
    bill_credits: bool = True,
    skip_user_credit_check: bool = False,
    filename_prefix: str = "image",
    timeout_seconds: float = 120.0,
) -> dict[str, Any]:
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise ImageGatewayError(422, "生图提示词不能为空")

    settings = get_settings()
    if not settings.cos_configured:
        raise ImageGatewayError(503, "文件存储服务（COS）尚未配置，无法保存生成图片")

    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise ImageGatewayError(404, "对话不存在")

    model: RuntimeImageModel = await resolve_user_image_model(
        db, user, requested_model_id=requested_model_id
    )
    eff_ratio, eff_size = resolve_size_for_ratio(model, aspect_ratio)

    source_row: ConversationFile | None = None
    if source_image_bytes is not None:
        if not model.supports_edits:
            raise ImageGatewayError(
                422,
                f"当前生图模型「{model.display_name}」未开启图像编辑（/images/edits）能力",
            )
    elif source_file_id:
        source_row = await resolve_source_image_file(
            db,
            user_id=user.id,
            conversation_id=conversation_id,
            source_file_id=source_file_id,
        )
        if source_row is None and source_file_id.strip().lower() == "latest":
            raise ImageGatewayError(404, "当前对话工作区中还没有可修改的图片")
        if source_row is not None and not model.supports_edits:
            raise ImageGatewayError(
                422,
                f"当前生图模型「{model.display_name}」未开启图像编辑（/images/edits）能力",
            )

    if not skip_user_credit_check:
        credit_info = await membership.status(db, user)
        remaining = float(credit_info.get("remaining") or 0.0)
        if model.credits_per_image > 0 and remaining < model.credits_per_image:
            raise ImageGatewayError(
                402,
                f"积分不足：本次生图需要 {model.credits_per_image:g} 积分，当前剩余 {remaining:g} 积分",
            )

    has_source = source_image_bytes is not None or source_row is not None
    mode = "edit" if has_source else "generate"
    headers: dict[str, str] = {}
    if model.api_key:
        headers["Authorization"] = f"Bearer {model.api_key}"

    started = time.perf_counter()
    raw_bytes: bytes
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, trust_env=False) as client:
            if has_source:
                if source_image_bytes is not None:
                    src_bytes, src_filename, src_mime = source_image_bytes
                else:
                    assert source_row is not None
                    src_bytes = await cos.get_object_bytes(source_row.storage_key, settings=settings)
                    src_filename = source_row.filename or "source.png"
                    src_mime = source_row.mime_type or "image/png"
                endpoint = build_openai_images_url(model.base_url, "edits")
                form_data: dict[str, str] = {
                    "model": model.upstream_model,
                    "prompt": clean_prompt,
                    "n": "1",
                    "size": eff_size,
                }
                for ek, ev in (model.extra_params or {}).items():
                    if ev is not None:
                        form_data[str(ek)] = str(ev)
                files = {
                    "image": (
                        src_filename,
                        src_bytes,
                        src_mime,
                    )
                }
                resp = await client.post(endpoint, headers=headers, data=form_data, files=files)
            else:
                endpoint = build_openai_images_url(model.base_url, "generations")
                payload: dict[str, Any] = {
                    "model": model.upstream_model,
                    "prompt": clean_prompt,
                    "n": 1,
                    "size": eff_size,
                }
                for ek, ev in (model.extra_params or {}).items():
                    if ev is not None:
                        payload[str(ek)] = ev
                resp = await client.post(
                    endpoint,
                    headers={**headers, "Content-Type": "application/json"},
                    json=payload,
                )

        try:
            body = resp.json()
        except Exception:
            body = None

        if resp.status_code >= 400:
            detail = _extract_error_detail(body, resp.text)
            raise ImageGatewayError(502, f"上游生图服务返回错误（{resp.status_code}）: {detail}")

        raw_bytes = await _extract_image_bytes(body)
    except ImageGatewayError as exc:
        duration_ms = round((time.perf_counter() - started) * 1000)
        db.add(
            ImageGenerationLog(
                user_id=user.id,
                conversation_id=conv.id,
                image_model_id=model.id,
                model_slug=model.slug,
                mode=mode,
                prompt=clean_prompt,
                aspect_ratio=eff_ratio,
                size=eff_size,
                credits_charged=0.0,
                cost_currency=model.currency,
                cost_amount=0.0,
                status="failed",
                duration_ms=duration_ms,
                error_message=exc.detail[:500],
            )
        )
        await db.commit()
        raise
    except Exception as exc:
        duration_ms = round((time.perf_counter() - started) * 1000)
        db.add(
            ImageGenerationLog(
                user_id=user.id,
                conversation_id=conv.id,
                image_model_id=model.id,
                model_slug=model.slug,
                mode=mode,
                prompt=clean_prompt,
                aspect_ratio=eff_ratio,
                size=eff_size,
                credits_charged=0.0,
                cost_currency=model.currency,
                cost_amount=0.0,
                status="failed",
                duration_ms=duration_ms,
                error_message=str(exc)[:500],
            )
        )
        await db.commit()
        raise ImageGatewayError(502, f"生图请求异常: {exc}") from exc

    ext, mime_type = _detect_image_format(raw_bytes)
    magic_err = file_parser.sniff_file_header(raw_bytes[:32], ext=ext, category="image")
    if magic_err:
        raise ImageGatewayError(502, f"生成图片格式校验失败: {magic_err}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    suffix = uuid.uuid4().hex[:6]
    safe_prefix = "".join(ch for ch in (filename_prefix or "image") if ch.isalnum() or ch in ("_", "-"))[:32] or "image"
    filename = f"{safe_prefix}_{stamp}_{suffix}{ext}"
    file_types.validate_upload_request(filename, mime_type, len(raw_bytes), settings.max_file_size_bytes)

    file_id = uuid.uuid4()
    storage_key = cos.build_storage_key(user.id, conv.id, file_id, filename, settings=settings)
    etag = await cos.put_object_bytes(storage_key, raw_bytes, mime_type, settings=settings)

    file_row = ConversationFile(
        id=file_id,
        conversation_id=conv.id,
        user_id=user.id,
        filename=filename,
        ext=ext,
        mime_type=mime_type,
        category="image",
        size_bytes=len(raw_bytes),
        storage_key=storage_key,
        etag=etag,
        status="ready",
        source="assistant",
        last_edited_by="assistant",
        is_global=True,
        index_status="ready",
    )
    db.add(file_row)

    # Settle credits (1 credit = tokens_per_credit tokens) unless subsidized (e.g. proactive gift)
    charged_credits = float(model.credits_per_image or 0.0) if bill_credits else 0.0
    if bill_credits and charged_credits > 0:
        tpc = max(1, int(settings.tokens_per_credit))
        billed_tokens = max(1, round(charged_credits * tpc))
        src_ref = f"img:{call_id or uuid.uuid4().hex}"
        await membership.settle(
            db,
            user.id,
            billed_tokens,
            conversation_id=conv.id,
            source_ref=src_ref,
            multiplier=1.0,
            model_id=model.id,
            model_slug=model.slug,
        )

    duration_ms = round((time.perf_counter() - started) * 1000)
    db.add(
        ImageGenerationLog(
            user_id=user.id,
            conversation_id=conv.id,
            image_model_id=model.id,
            file_id=file_row.id,
            model_slug=model.slug,
            mode=mode,
            prompt=clean_prompt,
            aspect_ratio=eff_ratio,
            size=eff_size,
            credits_charged=charged_credits,
            cost_currency=model.currency,
            cost_amount=float(model.price_per_image or 0.0),
            status="completed",
            duration_ms=duration_ms,
        )
    )
    await db.commit()
    await db.refresh(file_row)

    file_chunks.schedule_file_indexing(file_row.id, user.id)
    await realtime_bus.publish_user_event(
        user.id,
        "library.updated",
        {"action": "added", "file_id": str(file_row.id), "conversation_id": str(conv.id)},
    )

    preview_url: str | None = None
    thumb_url: str | None = None
    preview_expires_at: str | None = None
    try:
        urls = cos.presign_preview_urls(
            file_row.storage_key,
            file_row.filename,
            file_row.category,
            settings=settings,
        )
        preview_url = urls["preview_url"]
        thumb_url = urls["thumb_url"]
        from datetime import timedelta

        preview_expires_at = (datetime.now(timezone.utc) + timedelta(seconds=urls["expires_in"])).isoformat()
    except cos.CosError:
        pass

    return {
        "file_id": str(file_row.id),
        "filename": file_row.filename,
        "ext": file_row.ext,
        "mime_type": file_row.mime_type,
        "category": file_row.category,
        "size_bytes": file_row.size_bytes,
        "preview_url": preview_url,
        "thumb_url": thumb_url,
        "preview_expires_at": preview_expires_at,
        "aspect_ratio": eff_ratio,
        "size": eff_size,
        "mode": mode,
        "model_id": str(model.id),
        "model_slug": model.slug,
        "model_name": model.display_name,
        "credits_charged": charged_credits,
        "duration_ms": duration_ms,
        "source_file_id": str(source_row.id) if source_row is not None else None,
        "source_filename": source_row.filename if source_row is not None else None,
    }
