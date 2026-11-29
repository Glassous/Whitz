from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services import audit, desktop_policy, llm_gateway, model_registry, request_guard

router = APIRouter(prefix="/api/desktop", tags=["desktop"])


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return ""
    return header[7:].strip()


async def desktop_key_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> tuple[User, str]:
    user, signing_secret = await llm_gateway.authenticate_desktop_key(db, _bearer(request))
    await request_guard.verify_desktop_llm_request(request, user, signing_secret)
    return user, signing_secret


@router.get("/policy")
async def policy() -> JSONResponse:
    envelope = desktop_policy.build_envelope()
    return JSONResponse(envelope, headers={"Cache-Control": "no-store"})


@router.get("/policy/public-key")
async def policy_public_key() -> dict:
    pem = desktop_policy.public_key_pem()
    if not pem:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "策略密钥未配置")
    return {"public_key": pem}


@router.post("/llm-key", status_code=status.HTTP_201_CREATED)
async def issue_llm_key(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await request_guard.verify_user_request(request, user, db)
    token, signing_secret = await llm_gateway.issue_key(db, user)
    return {
        "key": token,
        "signing_secret": signing_secret,
        "model_alias": llm_gateway.model_alias(),
    }


@router.delete("/llm-key", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_llm_key(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> None:
    await llm_gateway.revoke_keys(db, user)


@router.get("/llm/v1/models")
async def list_models(
    auth: tuple[User, str] = Depends(desktop_key_auth),
    db: AsyncSession = Depends(get_db),
) -> dict:
    user, _ = auth
    return {
        "object": "list",
        "data": await llm_gateway.list_models_for_user(db, user),
    }


@router.post("/llm/v1/chat/completions")
async def chat_completions(
    body: dict,
    request: Request,
    auth: tuple[User, str] = Depends(desktop_key_auth),
    db: AsyncSession = Depends(get_db),
):
    user, _ = auth
    await llm_gateway.preflight(db, user)
    requested_model = body.get("model") if isinstance(body, dict) else None
    try:
        rm = await llm_gateway.resolve_desktop_model(
            db,
            user,
            str(requested_model) if requested_model is not None else None,
        )
    except model_registry.ModelAccessDeniedError as exc:
        await audit.record(
            "model.access_denied",
            actor=user,
            outcome="failure",
            severity="warning",
            risk_score=75,
            request=request,
            metadata={
                "channel": "desktop",
                "model_id": exc.model_id,
                "model_slug": exc.model_slug,
                "required_tier": exc.required_tier,
                "user_tier": exc.user_tier,
            },
        )
        raise HTTPException(exc.status_code, exc.detail) from exc
    except model_registry.ModelRegistryError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc

    if body.get("stream"):
        stream = llm_gateway.proxy_stream(user, body, rm)
        return StreamingResponse(
            stream,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )
    data = await llm_gateway.proxy_non_stream(user, body, rm)
    return JSONResponse(data)
