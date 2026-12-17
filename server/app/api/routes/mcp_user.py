from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services import audit, external_mcp, mcp_templates

router = APIRouter(prefix="/api/mcp-servers", tags=["mcp-servers"])


class McpToolSchemaOut(BaseModel):
    name: str
    description: str = ""
    inputSchema: dict[str, Any] = Field(default_factory=dict)
    read_only_hint: bool = False
    destructive_hint: bool = False


class UserMcpServerOut(BaseModel):
    id: str
    slug: str
    name: str
    description: str = ""
    transport: str
    url: str
    auth_type: str
    has_credentials: bool = False
    credential_hint: str | None = None
    enabled: bool = True
    tools: list[McpToolSchemaOut] = Field(default_factory=list)
    disabled_tools: list[str] = Field(default_factory=list)
    hitl_tools: list[str] = Field(default_factory=list)
    last_status: str
    last_error: str | None = None
    last_synced_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class UserMcpServerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    slug: str | None = Field(default=None, max_length=32)
    description: str = Field(default="", max_length=300)
    transport: Literal["streamable_http", "sse"] = "streamable_http"
    url: str = Field(min_length=1, max_length=1024)
    auth_type: Literal["none", "bearer", "headers"] = "none"
    token: str | None = Field(default=None, max_length=4096)
    headers: dict[str, str] | None = None
    enabled: bool = True
    disabled_tools: list[str] = Field(default_factory=list)
    hitl_tools: list[str] = Field(default_factory=list)
    sync_on_create: bool = True


class UserMcpServerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    transport: Literal["streamable_http", "sse"] | None = None
    url: str | None = Field(default=None, min_length=1, max_length=1024)
    auth_type: Literal["none", "bearer", "headers"] | None = None
    token: str | None = Field(default=None, max_length=4096)
    headers: dict[str, str] | None = None
    clear_credentials: bool = False
    enabled: bool | None = None
    disabled_tools: list[str] | None = None
    hitl_tools: list[str] | None = None


class UserMcpServerProbeRequest(BaseModel):
    transport: Literal["auto", "streamable_http", "sse"] = "auto"
    url: str = Field(min_length=1, max_length=1024)
    auth_type: Literal["none", "bearer", "headers"] = "none"
    token: str | None = Field(default=None, max_length=4096)
    headers: dict[str, str] | None = None


class UserMcpProbeOut(BaseModel):
    ok: bool
    detected_transport: str | None = None
    tools: list[McpToolSchemaOut] = Field(default_factory=list)
    error: str | None = None


class UserMcpJsonImportRequest(BaseModel):
    raw_json: str = Field(min_length=2, max_length=32768)
    sync_on_create: bool = True


@router.get("/templates")
async def list_mcp_templates(
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return mcp_templates.MCP_TEMPLATES


@router.post("/import-json", response_model=list[UserMcpServerOut], status_code=status.HTTP_201_CREATED)
async def import_user_mcp_from_json(
    body: UserMcpJsonImportRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserMcpServerOut]:
    try:
        items = mcp_templates.parse_mcp_json_snippet(body.raw_json)
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"JSON 解析失败：{exc}") from exc

    created_list: list[UserMcpServerOut] = []
    for item in items[:5]:
        try:
            created = await external_mcp.create_server(
                db,
                user,
                name=item["name"],
                slug=item["slug"],
                description=item["description"],
                transport=item["transport"],
                url=item["url"],
                auth_type=item["auth_type"],
                token=item["token"],
                headers=item["headers"],
                enabled=True,
                sync_on_create=body.sync_on_create,
            )
            created_list.append(UserMcpServerOut(**created))
        except external_mcp.ExternalMcpError as exc:
            raise HTTPException(exc.status_code, f"{item['name']}: {exc.detail}") from exc
    await audit.record(
        "mcp_server.import_json",
        actor=user,
        target_type="mcp_server",
        target_id=",".join(x.id for x in created_list),
        request=request,
        metadata={"count": len(created_list)},
    )
    return created_list


@router.get("", response_model=list[UserMcpServerOut])
async def list_user_mcp_servers(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserMcpServerOut]:
    rows = await external_mcp.list_servers(db, user.id)
    return [UserMcpServerOut(**item) for item in rows]


@router.post("/probe", response_model=UserMcpProbeOut)
async def probe_user_mcp_server(
    body: UserMcpServerProbeRequest,
    user: User = Depends(get_current_user),
) -> UserMcpProbeOut:
    try:
        plain_headers: dict[str, str] = {}
        if body.auth_type != "none":
            encrypted, _ = external_mcp.encrypt_credentials(
                body.auth_type,
                token=body.token,
                headers=body.headers,
            )
            plain_headers = external_mcp.decrypt_credentials_to_headers(body.auth_type, encrypted)
        if body.transport == "auto":
            last_err: str | None = None
            for candidate in ("streamable_http", "sse"):
                try:
                    tools = await external_mcp.probe_remote_mcp(
                        url=body.url,
                        transport=candidate,
                        headers=plain_headers,
                    )
                    return UserMcpProbeOut(
                        ok=True,
                        detected_transport=candidate,
                        tools=[McpToolSchemaOut(**t) for t in tools],
                    )
                except external_mcp.ExternalMcpError as exc:
                    if exc.status_code == 400:
                        raise
                    last_err = exc.detail
                except Exception as exc:
                    last_err = str(exc)[:300]
            return UserMcpProbeOut(ok=False, error=last_err or "自动探测 streamable_http / sse 均未连通")

        tools = await external_mcp.probe_remote_mcp(
            url=body.url,
            transport=body.transport,
            headers=plain_headers,
        )
        return UserMcpProbeOut(
            ok=True,
            detected_transport=body.transport,
            tools=[McpToolSchemaOut(**t) for t in tools],
        )
    except external_mcp.ExternalMcpError as exc:
        if exc.status_code == 400:
            raise HTTPException(exc.status_code, exc.detail) from exc
        return UserMcpProbeOut(ok=False, error=exc.detail)
    except Exception as exc:
        return UserMcpProbeOut(ok=False, error=str(exc)[:300])


@router.post("", response_model=UserMcpServerOut, status_code=status.HTTP_201_CREATED)
async def create_user_mcp_server(
    body: UserMcpServerCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMcpServerOut:
    try:
        created = await external_mcp.create_server(
            db,
            user,
            name=body.name,
            slug=body.slug,
            description=body.description,
            transport=body.transport,
            url=body.url,
            auth_type=body.auth_type,
            token=body.token,
            headers=body.headers,
            enabled=body.enabled,
            disabled_tools=body.disabled_tools,
            hitl_tools=body.hitl_tools,
            sync_on_create=body.sync_on_create,
        )
    except external_mcp.ExternalMcpError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    await audit.record(
        "mcp_server.create",
        actor=user,
        target_type="mcp_server",
        target_id=created["id"],
        request=request,
        metadata={"slug": created["slug"], "transport": created["transport"]},
    )
    return UserMcpServerOut(**created)


@router.patch("/{server_id}", response_model=UserMcpServerOut)
async def update_user_mcp_server(
    server_id: uuid.UUID,
    body: UserMcpServerUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMcpServerOut:
    try:
        updated = await external_mcp.update_server(
            db,
            user,
            server_id,
            name=body.name,
            description=body.description,
            transport=body.transport,
            url=body.url,
            auth_type=body.auth_type,
            token=body.token,
            headers=body.headers,
            clear_credentials=body.clear_credentials,
            enabled=body.enabled,
            disabled_tools=body.disabled_tools,
            hitl_tools=body.hitl_tools,
        )
    except external_mcp.ExternalMcpError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    await audit.record(
        "mcp_server.update",
        actor=user,
        target_type="mcp_server",
        target_id=str(server_id),
        request=request,
        metadata={"enabled": updated["enabled"], "last_status": updated["last_status"]},
    )
    return UserMcpServerOut(**updated)


@router.post("/{server_id}/sync", response_model=UserMcpServerOut)
async def sync_user_mcp_server(
    server_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMcpServerOut:
    try:
        synced = await external_mcp.sync_server(db, user, server_id)
    except external_mcp.ExternalMcpError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    return UserMcpServerOut(**synced)


@router.delete("/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_mcp_server(
    server_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    try:
        slug = await external_mcp.delete_server(db, user, server_id)
    except external_mcp.ExternalMcpError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    await audit.record(
        "mcp_server.delete",
        actor=user,
        target_type="mcp_server",
        target_id=str(server_id),
        request=request,
        metadata={"slug": slug},
    )
