"""Anti-curl request integrity, per-session HMAC signature, origin, and UA validation."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
import uuid
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.models import RefreshToken, User
from app.services import audit, model_registry

logger = logging.getLogger("whitz.request_guard")

VALID_CLIENT_TYPES = frozenset({"web", "desktop", "android"})
_CLI_UA_TOKENS = (
    "curl/",
    "libcurl/",
    "wget/",
    "httpie/",
    "python-requests/",
    "python-httpx/",
    "aiohttp/",
    "go-http-client/",
    "postmanruntime/",
    "insomnia/",
    "powershell/",
    "java/",
)


def ua_fingerprint(request: Request | None) -> str:
    if request is None:
        return ""
    ua = (request.headers.get("user-agent") or "").strip()
    if not ua:
        return ""
    return hashlib.sha256(ua.encode("utf-8")).hexdigest()[:16]


def is_cli_user_agent(ua: str | None) -> bool:
    low = (ua or "").strip().lower()
    if not low:
        return False
    return any(tok in low for tok in _CLI_UA_TOKENS)


def _allowed_web_origins(request: Request) -> set[str]:
    settings = get_settings()
    allowed: set[str] = set()
    for raw in f"{settings.cors_origins},{settings.desktop_origins}".split(","):
        cleaned = raw.strip().rstrip("/")
        if not cleaned:
            continue
        parsed = urlsplit(cleaned)
        if parsed.scheme and parsed.netloc:
            allowed.add(f"{parsed.scheme.lower()}://{parsed.netloc.lower()}")
    req_host = (request.headers.get("host") or request.url.netloc or "").strip().lower()
    if req_host:
        scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip().lower()
        allowed.add(f"{scheme}://{req_host}")
        allowed.add(f"https://{req_host}")
        allowed.add(f"http://{req_host}")
    return allowed


def _origin_of(url_value: str) -> str:
    parsed = urlsplit(url_value.strip())
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    return ""


def _session_secret_redis_key(session_id: uuid.UUID | str) -> str:
    return f"sess_sec:{session_id}"


async def issue_session_secret(session_id: uuid.UUID) -> tuple[str, str | None]:
    """Create and cache a per-session HMAC signing secret; returns ``(plain, encrypted)``."""
    settings = get_settings()
    plain = secrets.token_urlsafe(32)
    encrypted, _ = model_registry.encrypt_secret(plain)
    ttl = max(3600, int(settings.jwt_refresh_ttl_days) * 86400)
    try:
        await get_redis().set(_session_secret_redis_key(session_id), plain, ex=ttl)
    except Exception:
        logger.debug("Redis unavailable while caching session_secret", exc_info=True)
    return plain, encrypted


async def get_session_secret(db: AsyncSession, session_id: uuid.UUID | None) -> str | None:
    if session_id is None:
        return None
    rkey = _session_secret_redis_key(session_id)
    try:
        cached = await get_redis().get(rkey)
        if isinstance(cached, bytes):
            cached = cached.decode("utf-8", "ignore")
        if isinstance(cached, str) and cached:
            return cached
    except Exception:
        pass

    row = (
        await db.execute(
            select(RefreshToken.encrypted_session_secret)
            .where(
                RefreshToken.session_id == session_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.encrypted_session_secret.is_not(None),
            )
            .order_by(RefreshToken.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not row:
        return None
    plain = model_registry.decrypt_secret(row)
    if not plain:
        return None
    ttl = max(3600, int(get_settings().jwt_refresh_ttl_days) * 86400)
    try:
        await get_redis().set(rkey, plain, ex=ttl)
    except Exception:
        pass
    return plain


def compute_hmac_signature(
    secret: str,
    *,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    body_bytes: bytes,
) -> str:
    body_hash = hashlib.sha256(body_bytes).hexdigest()
    canonical = f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{body_hash}"
    return hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


async def _block(
    request: Request,
    *,
    user: User | None,
    reason: str,
    detail: str,
    risk_score: int = 75,
    extra: dict | None = None,
) -> None:
    logger.warning("Blocked request reason=%s path=%s user=%s", reason, request.url.path, user.id if user else None)
    await audit.record(
        "security.request_blocked",
        actor=user,
        outcome="failure",
        severity="warning" if risk_score < 85 else "critical",
        risk_score=risk_score,
        request=request,
        metadata={"reason": reason, "path": request.url.path, **(extra or {})},
    )
    raise HTTPException(status.HTTP_403_FORBIDDEN, detail)


async def _check_nonce_and_timestamp(
    request: Request,
    *,
    user: User,
    scope: str,
    ts_raw: str | None,
    nonce_raw: str | None,
) -> tuple[str, str]:
    settings = get_settings()
    ts_str = (ts_raw or "").strip()
    nonce = (nonce_raw or "").strip()
    if not ts_str or not nonce or len(nonce) < 8 or len(nonce) > 128:
        await _block(request, user=user, reason="missing_sig_metadata", detail="请求签名参数缺失或格式无效")
    try:
        ts_val = int(ts_str)
    except ValueError:
        await _block(request, user=user, reason="invalid_timestamp", detail="请求时间戳无效")
        raise

    skew = max(15, int(settings.request_signature_skew_seconds or 60))
    now_sec = int(time.time())
    if abs(now_sec - ts_val) > skew:
        await _block(
            request,
            user=user,
            reason="timestamp_expired",
            detail="请求已过期，请校准系统时间后重试",
            extra={"delta_s": now_sec - ts_val},
        )

    nonce_key = f"req_nonce:{scope}:{user.id}:{nonce}"
    try:
        ok = await get_redis().set(nonce_key, "1", ex=skew * 2, nx=True)
    except Exception:
        await _block(request, user=user, reason="nonce_backend_unavailable", detail="安全校验服务暂不可用", risk_score=50)
        raise
    if not ok:
        await _block(
            request,
            user=user,
            reason="replay_nonce",
            detail="检测到重复请求签名，已被安全拦截",
            risk_score=85,
        )
    return ts_str, nonce


async def verify_user_request(
    request: Request,
    user: User,
    db: AsyncSession,
    *,
    body_bytes: bytes | None = None,
) -> None:
    """Enforce anti-curl protections (CLI UA block, origin check, per-session HMAC) on user endpoints."""
    settings = get_settings()
    ua = request.headers.get("user-agent") or ""
    if settings.block_cli_user_agents and is_cli_user_agent(ua):
        await _block(
            request,
            user=user,
            reason="cli_user_agent",
            detail="不允许通过命令行或脚本工具直接调用该接口",
            risk_score=80,
            extra={"ua": ua[:120]},
        )

    if not settings.anti_curl_strict_mode:
        return

    client_type = (request.headers.get("x-whitz-client") or "").strip().lower()
    if client_type not in VALID_CLIENT_TYPES:
        await _block(
            request,
            user=user,
            reason="invalid_client_type",
            detail="缺少合法客户端标识",
            extra={"client_type": client_type},
        )

    if client_type == "web":
        sec_fetch = (request.headers.get("sec-fetch-site") or "").strip().lower()
        if sec_fetch and sec_fetch not in ("same-origin", "same-site", "none"):
            await _block(
                request,
                user=user,
                reason="cross_site_fetch",
                detail="跨站请求已被安全策略拦截",
                risk_score=85,
                extra={"sec_fetch_site": sec_fetch},
            )
        origin = _origin_of(request.headers.get("origin") or "")
        referer_origin = _origin_of(request.headers.get("referer") or "")
        if not origin and not referer_origin and not sec_fetch:
            await _block(
                request,
                user=user,
                reason="missing_browser_context",
                detail="缺少浏览器来源校验信息",
            )
        allowed = _allowed_web_origins(request)
        if origin and allowed and origin not in allowed:
            await _block(
                request,
                user=user,
                reason="disallowed_origin",
                detail="请求来源不在允许范围内",
                extra={"origin": origin},
            )
        if not origin and referer_origin and allowed and referer_origin not in allowed:
            await _block(
                request,
                user=user,
                reason="disallowed_referer",
                detail="请求来源不在允许范围内",
                extra={"referer": referer_origin},
            )

    ts_str, nonce = await _check_nonce_and_timestamp(
        request,
        user=user,
        scope="u",
        ts_raw=request.headers.get("x-whitz-timestamp"),
        nonce_raw=request.headers.get("x-whitz-nonce"),
    )
    sig = (request.headers.get("x-whitz-signature") or "").strip().lower()
    if not sig:
        await _block(request, user=user, reason="missing_signature", detail="缺少请求签名")

    session_id = getattr(request.state, "session_id", None)
    secret = await get_session_secret(db, session_id)
    if not secret:
        await _block(
            request,
            user=user,
            reason="missing_session_secret",
            detail="会话安全凭证已失效，请重新登录",
        )
        return

    raw_body = body_bytes if body_bytes is not None else await request.body()
    expected = compute_hmac_signature(
        secret,
        method=request.method,
        path=request.url.path,
        timestamp=ts_str,
        nonce=nonce,
        body_bytes=raw_body,
    )
    if not hmac.compare_digest(sig, expected):
        await _block(
            request,
            user=user,
            reason="signature_mismatch",
            detail="请求签名校验失败",
            risk_score=85,
        )


async def verify_desktop_llm_request(
    request: Request,
    user: User,
    signing_secret: str,
    *,
    body_bytes: bytes | None = None,
) -> None:
    """Enforce anti-curl HMAC signature on Desktop built-in LLM proxy endpoints."""
    settings = get_settings()
    ua = request.headers.get("user-agent") or ""
    if settings.block_cli_user_agents and is_cli_user_agent(ua):
        await _block(
            request,
            user=user,
            reason="desktop_cli_user_agent",
            detail="桌面模型代理不允许通过命令行直接调用",
            risk_score=80,
            extra={"ua": ua[:120]},
        )

    if not settings.anti_curl_strict_mode:
        return

    if not signing_secret:
        await _block(
            request,
            user=user,
            reason="desktop_legacy_key",
            detail="当前桌面模型凭证版本过旧，请在桌面端重新登录或刷新凭证",
        )

    ts_str, nonce = await _check_nonce_and_timestamp(
        request,
        user=user,
        scope="dk",
        ts_raw=request.headers.get("x-desktop-timestamp"),
        nonce_raw=request.headers.get("x-desktop-nonce"),
    )
    sig = (request.headers.get("x-desktop-signature") or "").strip().lower()
    if not sig:
        await _block(request, user=user, reason="desktop_missing_signature", detail="缺少桌面代理请求签名")

    raw_body = body_bytes if body_bytes is not None else await request.body()
    expected = compute_hmac_signature(
        signing_secret,
        method=request.method,
        path=request.url.path,
        timestamp=ts_str,
        nonce=nonce,
        body_bytes=raw_body,
    )
    if not hmac.compare_digest(sig, expected):
        await _block(
            request,
            user=user,
            reason="desktop_signature_mismatch",
            detail="桌面代理签名校验失败",
            risk_score=85,
        )
