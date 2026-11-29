import hashlib
import hmac
import json
import logging
import secrets
import uuid

from fastapi import HTTPException, Request, status

from app.core.config import get_settings
from app.core.redis import get_redis

logger = logging.getLogger("whitz.tickets")

TICKET_HEADER = "X-Chat-Ticket"
NONCE_HEADER = "X-Chat-Nonce"

ACTION_TTL = {"send": 60, "reconnect": 60, "stop": 30, "approval": 30, "clarify": 30}


def _key(ticket: str) -> str:
    return "chat:ticket:" + hashlib.sha256(ticket.encode()).hexdigest()


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ua_hash(request: Request | None) -> str:
    if request is None:
        return ""
    ua = (request.headers.get("user-agent") or "").strip()
    if not ua:
        return ""
    return hashlib.sha256(ua.encode("utf-8")).hexdigest()[:16]


def _norm_model_id(model_id: uuid.UUID | str | None) -> str:
    if model_id is None:
        return ""
    raw = str(model_id).strip().lower()
    if not raw or raw == "auto":
        return ""
    return raw


async def issue(
    user_id,
    conversation_id,
    action: str,
    nonce: str,
    ip: str | None,
    *,
    model_id: uuid.UUID | str | None = None,
    session_id: uuid.UUID | str | None = None,
    ua_hash: str = "",
) -> dict:
    ttl = ACTION_TTL[action]
    ticket = secrets.token_urlsafe(32)
    payload = json.dumps(
        {
            "u": str(user_id),
            "c": str(conversation_id),
            "a": action,
            "n": nonce,
            "ip": ip or "",
            "m": _norm_model_id(model_id),
            "s": str(session_id) if session_id else "",
            "ua": ua_hash or "",
        }
    )
    try:
        await get_redis().set(_key(ticket), payload, ex=ttl)
    except Exception:
        logger.warning("ticket backend unavailable", exc_info=True)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "安全校验服务暂不可用")
    return {"ticket": ticket, "expires_in": ttl}


def _reject(action: str, user_id, reason: str, detail: str = "对话票据无效或已过期") -> None:
    logger.warning("ticket denied action=%s user=%s reason=%s", action, user_id, reason)
    raise HTTPException(status.HTTP_403_FORBIDDEN, detail)


async def require(
    request: Request,
    user_id,
    conversation_id,
    action: str,
    *,
    model_id: uuid.UUID | str | None = None,
) -> None:
    ticket = request.headers.get(TICKET_HEADER)
    nonce = request.headers.get(NONCE_HEADER)
    if not ticket or not nonce:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "缺少对话票据")
    try:
        raw = await get_redis().getdel(_key(ticket))
    except Exception:
        logger.warning("ticket backend unavailable", exc_info=True)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "安全校验服务暂不可用")
    if raw is None:
        _reject(action, user_id, "expired_or_unknown")
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        _reject(action, user_id, "malformed")
    if data.get("u") != str(user_id) or data.get("c") != str(conversation_id) or data.get("a") != action:
        _reject(action, user_id, "binding_mismatch")
    if not hmac.compare_digest(str(data.get("n") or ""), nonce):
        _reject(action, user_id, "nonce_mismatch")
    settings = get_settings()
    if settings.anti_curl_strict_mode:
        bound_sid = str(data.get("s") or "")
        req_sid = getattr(request.state, "session_id", None)
        if bound_sid and (not req_sid or str(req_sid) != bound_sid):
            _reject(action, user_id, "session_mismatch")
        bound_ua = str(data.get("ua") or "")
        if bound_ua and _ua_hash(request) != bound_ua:
            _reject(action, user_id, "ua_mismatch")
    if action == "send" and "m" in data:
        bound_mid = str(data.get("m") or "")
        req_mid = _norm_model_id(model_id)
        if bound_mid != req_mid:
            _reject(action, user_id, "model_mismatch", "票据与所选模型不匹配")
    if settings.strict_ticket_ip and data.get("ip") and data["ip"] != (client_ip(request) or ""):
        _reject(action, user_id, "ip_mismatch")
