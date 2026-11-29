"""OpenAI-compatible proxy used by the desktop app's built-in model.

Only the server holds the platform LLM key. Desktop clients authenticate with a
per-device key and every request is metered against the same credit ledger as web
chat, so the desktop shares account quota instead of shipping credentials.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import time
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import DesktopLlmKey, User
from app.db.session import SessionLocal
from app.services import limits, membership, model_registry, usage

logger = logging.getLogger("whitz.desktop_llm")

KEY_PREFIX = "whitz-dk-"

_SHARED_CLIENT: httpx.AsyncClient | None = None


def _get_shared_client() -> httpx.AsyncClient:
    global _SHARED_CLIENT
    if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
        settings = get_settings()
        _SHARED_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.desktop_llm_request_timeout_seconds, connect=15.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=16),
            trust_env=False,
        )
    return _SHARED_CLIENT


async def aclose_shared_client() -> None:
    global _SHARED_CLIENT
    if _SHARED_CLIENT is not None and not _SHARED_CLIENT.is_closed:
        await _SHARED_CLIENT.aclose()
    _SHARED_CLIENT = None


def hash_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def issue_key(db: AsyncSession, user: User, label: str = "desktop") -> tuple[str, str]:
    token = KEY_PREFIX + secrets.token_urlsafe(32)
    signing_secret = secrets.token_urlsafe(32)
    enc_secret, _ = model_registry.encrypt_secret(signing_secret)
    db.add(
        DesktopLlmKey(
            user_id=user.id,
            token_hash=hash_key(token),
            encrypted_signing_secret=enc_secret,
            label=label[:80],
        )
    )
    await db.commit()
    return token, signing_secret


async def revoke_keys(db: AsyncSession, user: User) -> None:
    rows = await db.execute(select(DesktopLlmKey).where(DesktopLlmKey.user_id == user.id, DesktopLlmKey.revoked_at.is_(None)))
    now = datetime.now(timezone.utc)
    for row in rows.scalars():
        row.revoked_at = now
    await db.commit()


async def authenticate_desktop_key(db: AsyncSession, token: str) -> tuple[User, str]:
    if not token or not token.startswith(KEY_PREFIX):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "无效的桌面模型凭证")
    row = (
        await db.execute(
            select(DesktopLlmKey).where(
                DesktopLlmKey.token_hash == hash_key(token),
                DesktopLlmKey.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "桌面模型凭证已失效")
    user = await db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "账号不可用")
    now = datetime.now(timezone.utc)
    if row.last_used_at is None or (now - row.last_used_at).total_seconds() > 300:
        row.last_used_at = now
        await db.commit()
    signing_secret = model_registry.decrypt_secret(row.encrypted_signing_secret)
    return user, signing_secret


async def user_for_key(db: AsyncSession, token: str) -> User:
    user, _ = await authenticate_desktop_key(db, token)
    return user


def upstream_base() -> str:
    settings = get_settings()
    return (settings.desktop_llm_base_url or settings.llm_base_url or "").rstrip("/")


def model_alias() -> str:
    """Model name exposed to desktop clients."""
    return get_settings().desktop_llm_model_alias or get_settings().llm_model or "whitz-default"


def upstream_model() -> str:
    """Real model name sent to the LLM provider (legacy fallback)."""
    settings = get_settings()
    return settings.desktop_llm_upstream_model or settings.llm_model or model_alias()


async def list_models_for_user(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    tier = membership.effective_tier(user)
    all_models = await model_registry.list_runtime_models(db, include_disabled=False)
    desktop_models = [
        m for m in all_models if m.desktop_enabled and model_registry.is_tier_allowed(tier, m.min_tier)
    ]
    default_rm = await model_registry.resolve_role_endpoint(db, "desktop")
    alias = model_alias()
    items: list[dict[str, Any]] = []
    if default_rm and default_rm.desktop_enabled and model_registry.is_tier_allowed(tier, default_rm.min_tier):
        items.append(
            {
                "id": alias,
                "object": "model",
                "owned_by": "whitz",
                "display_name": f"{default_rm.display_name} (默认)",
                "min_tier": default_rm.min_tier,
                "credit_multiplier": default_rm.credit_multiplier,
                "context_window": default_rm.context_window,
                "max_output_tokens": default_rm.max_output_tokens,
                "capabilities": {
                    "reasoning": default_rm.supports_thinking,
                    "vision": default_rm.supports_vision,
                    "tools": default_rm.supports_tools,
                },
            }
        )
    elif not all_models:
        items.append(
            {
                "id": alias,
                "object": "model",
                "owned_by": "whitz",
                "context_window": 128000,
                "max_output_tokens": 16384,
                "capabilities": {"reasoning": True, "vision": True, "tools": True},
            }
        )
    for m in desktop_models:
        if m.slug == alias:
            continue
        items.append(
            {
                "id": m.slug,
                "model_id": str(m.id),
                "object": "model",
                "owned_by": m.provider_name or "whitz",
                "display_name": m.display_name,
                "min_tier": m.min_tier,
                "credit_multiplier": m.credit_multiplier,
                "context_window": m.context_window,
                "max_output_tokens": m.max_output_tokens,
                "capabilities": {
                    "reasoning": m.supports_thinking,
                    "vision": m.supports_vision,
                    "tools": m.supports_tools,
                },
            }
        )
    return items


async def resolve_desktop_model(
    db: AsyncSession,
    user: User,
    requested_model: str | None,
) -> model_registry.RuntimeModel:
    rm, _tier, _pool = await model_registry.resolve_user_model(
        db,
        user,
        requested_model or model_alias(),
        channel="desktop",
    )
    if rm is None:
        rm = await model_registry.resolve_role_endpoint(db, "desktop")
    if rm is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "平台暂未配置可用模型")
    return rm


def _estimate_tokens(payload: Any, output_chars: int = 0) -> int:
    text = json.dumps(payload, ensure_ascii=False) if not isinstance(payload, str) else payload
    return max(0, len(text) // 4 + output_chars // 4)


async def _settle(
    user_id: uuid.UUID,
    tokens: int,
    *,
    model_id: uuid.UUID | None = None,
    model_slug: str | None = None,
    multiplier: float = 1.0,
) -> None:
    if tokens <= 0:
        return
    async with SessionLocal() as session:
        await usage.record_tokens(session, user_id, tokens)
        await membership.settle(
            session,
            user_id,
            tokens,
            multiplier=multiplier,
            model_id=model_id,
            model_slug=model_slug,
        )


async def preflight(db: AsyncSession, user: User) -> membership.Plan:
    plan = membership.plan_for(membership.effective_tier(user))
    if await membership.credit_exhausted(db, user):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "额度已用尽，请稍后或升级套餐")
    if not await limits.allow_chat(user.id, plan.chat_per_minute):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "请求过于频繁，请稍后再试")
    return plan


def sanitize_body(body: dict, rm: model_registry.RuntimeModel | None = None) -> dict:
    settings = get_settings()
    payload = dict(body)
    payload["model"] = rm.upstream_model if rm is not None else upstream_model()
    limit = max(1, int(rm.max_output_tokens if rm is not None else settings.desktop_llm_max_tokens))
    # Newer OpenAI models reject max_tokens; preserve whichever field the client used.
    if "max_completion_tokens" in payload:
        requested = payload.get("max_completion_tokens")
        payload["max_completion_tokens"] = (
            min(int(requested), limit) if isinstance(requested, (int, float)) else limit
        )
        payload.pop("max_tokens", None)
    else:
        requested = payload.get("max_tokens")
        payload["max_tokens"] = min(int(requested), limit) if isinstance(requested, (int, float)) else limit
    return payload


def client() -> httpx.AsyncClient:
    """Return a shared pooled HTTP client (kept as helper for test monkeypatching)."""
    return _get_shared_client()


def _parse_sse_data_line(line: bytes) -> tuple[int, int]:
    """Parse one complete SSE line; return ``(usage_tokens, delta_output_chars)``."""
    stripped = line.strip()
    if not stripped.startswith(b"data:"):
        return 0, 0
    raw = stripped[5:].strip()
    if not raw or raw == b"[DONE]":
        return 0, 0
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return 0, 0
    if not isinstance(parsed, dict):
        return 0, 0

    tok = 0
    if isinstance(parsed.get("usage"), dict):
        tok = usage.tokens_from_usage(parsed["usage"])

    chars = 0
    choices = parsed.get("choices")
    if isinstance(choices, list):
        for ch in choices:
            if not isinstance(ch, dict):
                continue
            delta = ch.get("delta") if isinstance(ch.get("delta"), dict) else {}
            for key in ("content", "reasoning_content", "reasoning"):
                val = delta.get(key)
                if isinstance(val, str):
                    chars += len(val)
            tool_calls = delta.get("tool_calls")
            if isinstance(tool_calls, list):
                for tc in tool_calls:
                    fn = tc.get("function") if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else {}
                    args = fn.get("arguments")
                    if isinstance(args, str):
                        chars += len(args)
    return tok, chars


async def proxy_non_stream(
    user: User,
    body: dict,
    rm: model_registry.RuntimeModel | None = None,
) -> dict:
    payload = sanitize_body(body, rm)
    base = rm.base_url if rm is not None else upstream_base()
    api_key = rm.api_key if rm is not None else get_settings().llm_api_key
    started = time.monotonic()
    http = client()
    try:
        resp = await http.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
    except httpx.HTTPError as exc:
        logger.warning("desktop llm upstream unreachable: %s", exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "模型服务暂不可用") from exc
    if resp.status_code >= 400:
        raise HTTPException(resp.status_code, resp.text[:400])
    data = resp.json()
    tokens = usage.tokens_from_usage(data.get("usage")) or _estimate_tokens(payload) + _estimate_tokens(
        data.get("choices") or []
    )
    if rm is not None:
        await _settle(
            user.id,
            tokens,
            model_id=rm.id,
            model_slug=rm.slug,
            multiplier=rm.credit_multiplier,
        )
    else:
        await _settle(user.id, tokens)
    logger.info(
        "desktop llm done user=%s model=%s mult=%s tokens=%s ms=%s",
        user.id,
        rm.slug if rm else payload.get("model"),
        rm.credit_multiplier if rm else 1.0,
        tokens,
        int((time.monotonic() - started) * 1000),
    )
    return data


async def proxy_stream(
    user: User,
    body: dict,
    rm: model_registry.RuntimeModel | None = None,
) -> AsyncIterator[bytes]:
    payload = sanitize_body(body, rm)
    base = rm.base_url if rm is not None else upstream_base()
    api_key = rm.api_key if rm is not None else get_settings().llm_api_key
    payload["stream"] = True
    options = payload.get("stream_options") if isinstance(payload.get("stream_options"), dict) else {}
    payload["stream_options"] = {**options, "include_usage": True}
    tokens = 0
    output_chars = 0
    upstream_ok = False
    line_buf = b""
    try:
        http = client()
        async with http.stream(
            "POST",
            f"{base}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "text/event-stream",
                "Accept-Encoding": "identity",
            },
            json=payload,
        ) as resp:
            if resp.status_code >= 400:
                detail = (await resp.aread()).decode("utf-8", "ignore")[:400]
                raise HTTPException(resp.status_code, detail)
            upstream_ok = True
            async for chunk in resp.aiter_bytes():
                yield chunk
                line_buf += chunk
                while b"\n" in line_buf:
                    line, line_buf = line_buf.split(b"\n", 1)
                    tok, ch = _parse_sse_data_line(line)
                    if tok > 0:
                        tokens = max(tokens, tok)
                    output_chars += ch
            if line_buf.strip():
                tok, ch = _parse_sse_data_line(line_buf)
                if tok > 0:
                    tokens = max(tokens, tok)
                output_chars += ch
    except httpx.HTTPError as exc:
        logger.warning("desktop llm stream unreachable: %s", exc)
        yield b'data: {"error":{"message":"model_unavailable"}}\n\n'
    finally:
        if upstream_ok:
            billed = tokens or (_estimate_tokens(payload, output_chars) if output_chars > 0 else 0)
            if billed > 0:
                if rm is not None:
                    await _settle(
                        user.id,
                        billed,
                        model_id=rm.id,
                        model_slug=rm.slug,
                        multiplier=rm.credit_multiplier,
                    )
                else:
                    await _settle(user.id, billed)


def _extract_usage(chunk: bytes) -> int:
    """Backward-compatible helper for extracting usage tokens from an SSE byte chunk."""
    best = 0
    for line in chunk.split(b"\n"):
        tok, _ = _parse_sse_data_line(line)
        if tok > best:
            best = tok
    return best
