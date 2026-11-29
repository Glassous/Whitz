"""User-facing model catalog endpoint with tier accessibility metadata (zero secrets)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services import membership, model_registry

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
async def list_available_models(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    user_tier = membership.effective_tier(user)
    all_enabled = await model_registry.list_runtime_models(db, include_disabled=False)
    items = [
        model_registry.serialize_public_model(m, user_tier)
        for m in all_enabled
        if m.is_user_selectable
    ]
    default_model = await model_registry.resolve_role_endpoint(db, "default")
    return {
        "tier": user_tier,
        "default_model_id": str(default_model.id) if default_model else None,
        "items": items,
    }
