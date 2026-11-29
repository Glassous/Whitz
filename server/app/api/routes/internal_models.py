"""Internal endpoint for Agent API / Worker to fetch decrypted runtime LLM model pool."""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.services import model_registry

router = APIRouter(prefix="/api/internal/models", tags=["internal-models"])


def verify_internal_agent_token(x_agent_token: str | None = Header(default=None)) -> None:
    settings = get_settings()
    expected = (settings.agent_internal_token or "").strip()
    if not expected:
        if (settings.app_env or "").strip().lower() == "production":
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "agent_token_unconfigured")
        return
    if not x_agent_token or not hmac.compare_digest(x_agent_token.strip(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_agent_token")


@router.get("/runtime", dependencies=[Depends(verify_internal_agent_token)])
async def get_internal_runtime_models(db: AsyncSession = Depends(get_db)) -> dict:
    version = await model_registry.current_version()
    models = await model_registry.list_runtime_models(db, include_disabled=False)
    return {
        "version": version,
        "models": [model_registry.serialize_internal_runtime(m) for m in models],
    }
