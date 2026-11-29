from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import re
import socket
import uuid
from datetime import datetime, timezone
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import User, UserMcpServer

logger = logging.getLogger("whitz.external_mcp")

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_FORBIDDEN_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".arpa")
_FORBIDDEN_HEADER_NAMES = frozenset({"host", "content-length", "transfer-encoding", "connection"})
MAX_TOOLS_PER_SERVER = 128
MAX_SERVERS_PER_USER = 20


class ExternalMcpError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _is_public_ip(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_public_ip(str(ip.ipv4_mapped))
    return bool(ip.is_global) and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolve_host_ips(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return [str(info[4][0]) for info in infos if info and len(info) >= 5 and info[4]]


async def validate_remote_mcp_url(raw_url: str) -> str:
    """Validate remote MCP URL scheme and resolve DNS to block SSRF targets."""
    cleaned = (raw_url or "").strip()
    if not cleaned or len(cleaned) > 1024:
        raise ExternalMcpError(400, "MCP 服务 URL 无效或长度超限")
    try:
        parsed = urlsplit(cleaned)
    except ValueError as exc:
        raise ExternalMcpError(400, "MCP 服务 URL 格式非法") from exc

    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https") or not parsed.hostname:
        raise ExternalMcpError(400, "仅支持 http:// 或 https:// 协议的远程 MCP 端点")
    if parsed.username or parsed.password:
        raise ExternalMcpError(400, "URL 中不允许携带明文账号密码，请使用鉴权配置")

    host = parsed.hostname.strip("[]").lower()
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or any(
        host.endswith(suf) for suf in _FORBIDDEN_HOST_SUFFIXES
    ):
        raise ExternalMcpError(400, "出于安全策略，不允许接入内网或本机回环地址的 MCP 服务")

    try:
        if not _is_public_ip(host):
            raise ExternalMcpError(400, "不允许访问私网、保留或链路本地 IP 地址")
        return cleaned
    except ValueError:
        pass

    try:
        ips = await asyncio.to_thread(_resolve_host_ips, host)
    except OSError as exc:
        raise ExternalMcpError(400, f"无法解析 MCP 域名 {host}: {exc}") from exc
    if not ips:
        raise ExternalMcpError(400, f"域名 {host} 未返回任何可用 IP 地址")
    for ip_str in ips:
        try:
            if not _is_public_ip(ip_str):
                raise ExternalMcpError(400, f"目标域名 {host} 解析到非公网地址，已阻止")
        except ValueError as exc:
            raise ExternalMcpError(400, f"目标域名 {host} 返回无效 IP 地址") from exc

    return cleaned


def normalize_slug(raw_slug: str | None, fallback_name: str = "") -> str:
    candidate = (raw_slug or "").strip().lower()
    if not candidate:
        candidate = re.sub(r"[^a-z0-9_-]+", "-", (fallback_name or "").strip().lower()).strip("-_")
    if not candidate:
        candidate = f"mcp-{uuid.uuid4().hex[:6]}"
    candidate = candidate[:32]
    if not _SLUG_RE.match(candidate):
        raise ExternalMcpError(400, "服务标识 slug 仅支持小写字母、数字、短横线和下划线，且需以字母或数字开头（1-32 位）")
    return candidate


def _fernet() -> Fernet:
    settings = get_settings()
    secret = (settings.mcp_encryption_key or "").strip() or settings.jwt_secret
    digest = hashlib.sha256(f"whitz-mcp-v1:{secret}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _sanitize_headers(raw_headers: dict[str, str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (raw_headers or {}).items():
        key = str(k or "").strip()
        val = str(v or "").strip()
        if not key or not val:
            continue
        if key.lower() in _FORBIDDEN_HEADER_NAMES or "\n" in key or "\r" in key or "\n" in val or "\r" in val:
            raise ExternalMcpError(400, f"请求头 `{key}` 包含非法字符或受保护字段")
        out[key] = val
    return out


def encrypt_credentials(
    auth_type: Literal["none", "bearer", "headers"],
    token: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[str | None, str | None]:
    cleaned_headers = _sanitize_headers(headers)
    cleaned_token = (token or "").strip()
    if auth_type == "none":
        return None, None
    if auth_type == "bearer":
        if not cleaned_token:
            raise ExternalMcpError(400, "Bearer 鉴权模式下必须提供 Token")
        tail = cleaned_token[-4:] if len(cleaned_token) >= 4 else "****"
        payload = {"auth_type": "bearer", "token": cleaned_token, "headers": cleaned_headers}
        hint = f"Bearer ••••{tail}"
    else:
        if not cleaned_headers:
            raise ExternalMcpError(400, "自定义 Headers 鉴权模式下至少需要一个请求头")
        payload = {"auth_type": "headers", "headers": cleaned_headers}
        hint = f"Headers ({', '.join(list(cleaned_headers.keys())[:3])})"
    raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    encrypted = _fernet().encrypt(raw_bytes).decode("ascii")
    return encrypted, hint[:120]


def decrypt_credentials_to_headers(auth_type: str, encrypted: str | None) -> dict[str, str]:
    if auth_type == "none" or not encrypted:
        return {}
    try:
        raw = _fernet().decrypt(encrypted.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    except (InvalidToken, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Failed to decrypt MCP credentials: %s", exc)
        return {}
    if not isinstance(data, dict):
        return {}
    headers: dict[str, str] = {}
    raw_headers = data.get("headers")
    if isinstance(raw_headers, dict):
        for k, v in raw_headers.items():
            ks, vs = str(k or "").strip(), str(v or "").strip()
            if ks and vs:
                headers[ks] = vs
    tok = str(data.get("token") or "").strip()
    if tok and "Authorization" not in headers and "authorization" not in headers:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def _parse_jsonrpc_response(resp: httpx.Response) -> dict[str, Any]:
    ctype = (resp.headers.get("content-type") or "").lower()
    if "text/event-stream" in ctype:
        last_msg: dict[str, Any] | None = None
        for line in resp.text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if not body or body == "[DONE]":
                continue
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict) and ("result" in parsed or "error" in parsed):
                    last_msg = parsed
            except json.JSONDecodeError:
                continue
        if last_msg is not None:
            return last_msg
        raise ExternalMcpError(502, "远程 MCP SSE 响应中未包含有效的 JSON-RPC 消息")

    try:
        data = resp.json()
    except Exception as exc:
        raise ExternalMcpError(502, f"远程 MCP 返回非 JSON 响应 (HTTP {resp.status_code})") from exc
    if not isinstance(data, dict):
        raise ExternalMcpError(502, "远程 MCP 返回结构无效")
    return data


async def _discover_legacy_sse_endpoint(
    client: httpx.AsyncClient,
    sse_url: str,
    headers: dict[str, str],
) -> str:
    sse_headers = {**headers, "Accept": "text/event-stream"}
    async with client.stream("GET", sse_url, headers=sse_headers) as resp:
        if resp.status_code >= 400:
            raise ExternalMcpError(502, f"远程 SSE 端点返回 HTTP {resp.status_code}")
        current_event = "message"
        async for line in resp.aiter_lines():
            stripped = line.strip()
            if stripped.startswith("event:"):
                current_event = stripped[6:].strip()
            elif stripped.startswith("data:"):
                data = stripped[5:].strip()
                if current_event == "endpoint" and data:
                    target = urljoin(sse_url, data)
                    await validate_remote_mcp_url(target)
                    return target
    raise ExternalMcpError(502, "未从远程 SSE 流收到 endpoint 握手事件")


async def probe_remote_mcp(
    *,
    url: str,
    transport: str = "streamable_http",
    headers: dict[str, str] | None = None,
    timeout_seconds: float | None = None,
) -> list[dict[str, Any]]:
    """Probe a remote MCP server (initialize -> initialized -> tools/list) with strict SSRF checks."""
    safe_url = await validate_remote_mcp_url(url)
    settings = get_settings()
    timeout = float(timeout_seconds or settings.external_mcp_probe_timeout_seconds or 8.0)
    base_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        **dict(headers or {}),
    }

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(timeout, connect=min(4.0, timeout)),
        follow_redirects=False,
        trust_env=False,
    ) as client:
        post_url = safe_url
        if transport == "sse":
            # Support both Streamable HTTP endpoints and legacy SSE handshake endpoints.
            try:
                post_url = await _discover_legacy_sse_endpoint(client, safe_url, base_headers)
            except ExternalMcpError:
                post_url = safe_url

        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "whitz-probe", "version": "0.1.0"},
            },
        }
        init_resp = await client.post(post_url, json=init_req, headers=base_headers)
        if init_resp.status_code in (301, 302, 303, 307, 308):
            raise ExternalMcpError(400, "出于 SSRF 防护策略，远程 MCP 端点不允许 HTTP 重定向")
        if init_resp.status_code >= 400:
            raise ExternalMcpError(502, f"远程 MCP initialize 失败: HTTP {init_resp.status_code}")

        init_data = _parse_jsonrpc_response(init_resp)
        if "error" in init_data:
            err = init_data["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise ExternalMcpError(502, f"远程 MCP initialize 返回错误: {msg}")

        session_id = init_resp.headers.get("mcp-session-id") or init_resp.headers.get("Mcp-Session-Id")
        call_headers = dict(base_headers)
        if session_id:
            call_headers["Mcp-Session-Id"] = session_id

        try:
            await client.post(
                post_url,
                json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
                headers=call_headers,
            )
        except Exception:
            pass

        list_resp = await client.post(
            post_url,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            headers=call_headers,
        )
        if list_resp.status_code >= 400:
            raise ExternalMcpError(502, f"远程 MCP tools/list 失败: HTTP {list_resp.status_code}")
        list_data = _parse_jsonrpc_response(list_resp)
        if "error" in list_data:
            err = list_data["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise ExternalMcpError(502, f"远程 MCP tools/list 返回错误: {msg}")

        raw_tools = (list_data.get("result") or {}).get("tools") or []
        tools: list[dict[str, Any]] = []
        for item in raw_tools[:MAX_TOOLS_PER_SERVER]:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            ann = item.get("annotations") if isinstance(item.get("annotations"), dict) else {}
            tools.append(
                {
                    "name": str(item["name"]),
                    "description": str(item.get("description") or "")[:400],
                    "inputSchema": item.get("inputSchema") if isinstance(item.get("inputSchema"), dict) else {},
                    "read_only_hint": bool(ann.get("readOnlyHint", False)),
                    "destructive_hint": bool(ann.get("destructiveHint", False)),
                }
            )
        return tools


def serialize_server(row: UserMcpServer) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "slug": row.slug,
        "name": row.name,
        "description": row.description or "",
        "transport": row.transport,
        "url": row.url,
        "auth_type": row.auth_type,
        "has_credentials": bool(row.encrypted_credentials),
        "credential_hint": row.credential_hint,
        "enabled": bool(row.enabled),
        "tools": list(row.cached_tools_json or []),
        "disabled_tools": list(row.disabled_tools_json or []),
        "hitl_tools": list(row.hitl_tools_json or []),
        "last_status": row.last_status,
        "last_error": row.last_error,
        "last_synced_at": row.last_synced_at.isoformat() if row.last_synced_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def list_servers(db: AsyncSession, user_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(UserMcpServer)
            .where(UserMcpServer.user_id == user_id)
            .order_by(UserMcpServer.created_at.asc())
        )
    ).scalars().all()
    return [serialize_server(r) for r in rows]


async def _get_owned_server(db: AsyncSession, user_id: uuid.UUID, server_id: uuid.UUID) -> UserMcpServer:
    row = await db.get(UserMcpServer, server_id)
    if row is None or row.user_id != user_id:
        raise ExternalMcpError(404, "未找到指定的 MCP 服务配置")
    return row


async def create_server(
    db: AsyncSession,
    user: User,
    *,
    name: str,
    slug: str | None = None,
    description: str = "",
    transport: Literal["streamable_http", "sse"] = "streamable_http",
    url: str,
    auth_type: Literal["none", "bearer", "headers"] = "none",
    token: str | None = None,
    headers: dict[str, str] | None = None,
    enabled: bool = True,
    disabled_tools: list[str] | None = None,
    hitl_tools: list[str] | None = None,
    sync_on_create: bool = True,
) -> dict[str, Any]:
    existing_rows = (
        await db.execute(select(UserMcpServer).where(UserMcpServer.user_id == user.id))
    ).scalars().all()
    if len(existing_rows) >= MAX_SERVERS_PER_USER:
        raise ExternalMcpError(400, f"每个用户最多可配置 {MAX_SERVERS_PER_USER} 个外部 MCP 服务")

    clean_name = (name or "").strip()
    if not clean_name:
        raise ExternalMcpError(400, "请填写 MCP 服务名称")
    clean_slug = normalize_slug(slug, clean_name)
    if any(r.slug == clean_slug for r in existing_rows):
        raise ExternalMcpError(409, f"已存在标识为 `{clean_slug}` 的 MCP 服务")

    safe_url = await validate_remote_mcp_url(url)
    encrypted, hint = encrypt_credentials(auth_type, token=token, headers=headers)

    cached_tools: list[dict[str, Any]] = []
    last_status = "configured"
    last_error: str | None = None
    last_synced_at: datetime | None = None

    if sync_on_create:
        plain_headers = decrypt_credentials_to_headers(auth_type, encrypted)
        try:
            cached_tools = await probe_remote_mcp(url=safe_url, transport=transport, headers=plain_headers)
            last_status = "connected"
            last_synced_at = datetime.now(timezone.utc)
        except Exception as exc:
            last_status = "failed"
            last_error = str(exc)[:480]

    row = UserMcpServer(
        user_id=user.id,
        slug=clean_slug,
        name=clean_name[:80],
        description=(description or "").strip()[:300],
        transport=transport,
        url=safe_url,
        auth_type=auth_type,
        encrypted_credentials=encrypted,
        credential_hint=hint,
        enabled=bool(enabled),
        cached_tools_json=cached_tools,
        disabled_tools_json=[str(x).strip() for x in (disabled_tools or []) if str(x).strip()],
        hitl_tools_json=[str(x).strip() for x in (hitl_tools or []) if str(x).strip()],
        last_status=last_status,
        last_error=last_error,
        last_synced_at=last_synced_at,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return serialize_server(row)


async def update_server(
    db: AsyncSession,
    user: User,
    server_id: uuid.UUID,
    *,
    name: str | None = None,
    description: str | None = None,
    transport: Literal["streamable_http", "sse"] | None = None,
    url: str | None = None,
    auth_type: Literal["none", "bearer", "headers"] | None = None,
    token: str | None = None,
    headers: dict[str, str] | None = None,
    clear_credentials: bool = False,
    enabled: bool | None = None,
    disabled_tools: list[str] | None = None,
    hitl_tools: list[str] | None = None,
) -> dict[str, Any]:
    row = await _get_owned_server(db, user.id, server_id)
    need_probe = False

    if name is not None:
        cleaned = name.strip()
        if not cleaned:
            raise ExternalMcpError(400, "MCP 服务名称不能为空")
        row.name = cleaned[:80]
    if description is not None:
        row.description = description.strip()[:300]
    if transport is not None and transport != row.transport:
        row.transport = transport
        need_probe = True
    if url is not None and url.strip() != row.url:
        row.url = await validate_remote_mcp_url(url)
        need_probe = True

    if clear_credentials or auth_type == "none":
        row.auth_type = "none"
        row.encrypted_credentials = None
        row.credential_hint = None
        need_probe = True
    elif auth_type is not None or token is not None or headers is not None:
        next_auth = auth_type or row.auth_type
        if next_auth in ("bearer", "headers"):
            # Only overwrite stored credentials when user actually supplied new secret values.
            if (next_auth == "bearer" and token) or (next_auth == "headers" and headers):
                encrypted, hint = encrypt_credentials(next_auth, token=token, headers=headers)
                row.auth_type = next_auth
                row.encrypted_credentials = encrypted
                row.credential_hint = hint
                need_probe = True
            elif auth_type is not None and auth_type != row.auth_type:
                raise ExternalMcpError(400, "切换鉴权方式时请重新填写对应凭据")

    if enabled is not None:
        row.enabled = bool(enabled)
    if disabled_tools is not None:
        row.disabled_tools_json = [str(x).strip() for x in disabled_tools if str(x).strip()]
    if hitl_tools is not None:
        row.hitl_tools_json = [str(x).strip() for x in hitl_tools if str(x).strip()]

    if need_probe:
        plain_headers = decrypt_credentials_to_headers(row.auth_type, row.encrypted_credentials)
        try:
            row.cached_tools_json = await probe_remote_mcp(
                url=row.url,
                transport=row.transport,
                headers=plain_headers,
            )
            row.last_status = "connected"
            row.last_error = None
            row.last_synced_at = datetime.now(timezone.utc)
        except Exception as exc:
            row.last_status = "failed"
            row.last_error = str(exc)[:480]

    await db.commit()
    await db.refresh(row)
    return serialize_server(row)


async def sync_server(db: AsyncSession, user: User, server_id: uuid.UUID) -> dict[str, Any]:
    row = await _get_owned_server(db, user.id, server_id)
    plain_headers = decrypt_credentials_to_headers(row.auth_type, row.encrypted_credentials)
    try:
        row.cached_tools_json = await probe_remote_mcp(
            url=row.url,
            transport=row.transport,
            headers=plain_headers,
        )
        row.last_status = "connected"
        row.last_error = None
        row.last_synced_at = datetime.now(timezone.utc)
    except Exception as exc:
        row.last_status = "failed"
        row.last_error = str(exc)[:480]
    await db.commit()
    await db.refresh(row)
    return serialize_server(row)


async def delete_server(db: AsyncSession, user: User, server_id: uuid.UUID) -> str:
    row = await _get_owned_server(db, user.id, server_id)
    slug = row.slug
    await db.delete(row)
    await db.commit()
    return slug


async def resolve_runtime_configs_for_user(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    """Return enabled external MCP runtime descriptors with decrypted headers for Agent Worker."""
    rows = (
        await db.execute(
            select(UserMcpServer)
            .where(UserMcpServer.user_id == user.id, UserMcpServer.enabled.is_(True))
            .order_by(UserMcpServer.created_at.asc())
        )
    ).scalars().all()
    configs: list[dict[str, Any]] = []
    for row in rows:
        try:
            safe_url = await validate_remote_mcp_url(row.url)
        except ExternalMcpError as exc:
            logger.warning("Skipping unsafe external MCP %s for user %s: %s", row.slug, user.id, exc.detail)
            continue
        configs.append(
            {
                "id": str(row.id),
                "slug": row.slug,
                "name": row.name,
                "transport": row.transport,
                "url": safe_url,
                "headers": decrypt_credentials_to_headers(row.auth_type, row.encrypted_credentials),
                "disabled_tools": list(row.disabled_tools_json or []),
                "hitl_tools": list(row.hitl_tools_json or []),
            }
        )
    return configs
