"""Allow the chat agent to change registered settings through existing handlers."""

import hashlib
import json
import uuid
from datetime import time
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes import mcp_user, memory, models, proactive, skills, users
from app.api.routes.internal_models import verify_internal_agent_token
from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.session import get_db
from app.services import realtime_bus

router = APIRouter(
    prefix="/api/internal/settings", dependencies=[Depends(verify_internal_agent_token)]
)

PROFILE = {
    "display_name", "bio", "gender", "birthday", "phone", "location",
    "occupation", "website", "preferred_language", "timezone",
    "preferred_model_id", "preferred_image_model_id",
}
PROACTIVE = {
    "enabled", "frequency", "quiet_hours_start", "quiet_hours_end", "timezone",
    "daily_limit", "min_interval_hours", "weekly_campaign_limit",
    "avatar_blend_consent", "categories", "topics", "push_channel_ids",
}
MCP_FIELDS = {"enabled", "name", "description"}
SKILL_FIELDS = {"description", "category"}
SENSITIVE = {
    "phone": "修改账号资料中保存的电话号码。",
    "profile_context_enabled": "开启后，允许将个人资料加入 AI 对话上下文。",
    "share_sensitive_check_enabled": "开启后，分享前会额外调用模型检测敏感信息，可能消耗额度。",
    "memory_enabled": "开启后，AI 可以保存跨会话的长期记忆。",
    "memory_require_confirm": "关闭后，部分记忆可在无需逐条确认的情况下保存。",
    "ai_posts_enabled": "开启后，允许 AI 自动生成并发布动态。",
    "preferred_model_id": "切换默认对话模型可能影响后续用量和费用。",
    "preferred_image_model_id": "切换默认生图模型可能影响后续用量和费用。",
    "proactive.push_channel_ids": "更改主动消息可发送到的外部渠道。",
    "proactive.avatar_blend_consent": "更改主动消息使用头像参与图像生成的授权。",
    "mcp.enabled": "更改 Agent 对指定外部 MCP 服务的访问权限。",
    "skill.enabled": "更改 Agent 可使用的技能及其指令。",
}

class SettingChange(BaseModel):
    user_id: uuid.UUID
    operation_id: str = Field(min_length=1, max_length=120)
    setting: str = Field(min_length=1, max_length=64)
    target: str | None = Field(default=None, max_length=160)
    value: Any
    approved: bool = False


def unique_match(items: list[dict], name: str, fields: tuple[str, ...]) -> str:
    normalized = name.strip().casefold()
    matches = [
        item["id"] for item in items
        if any(str(item.get(field) or "").casefold() == normalized for field in fields)
    ]
    if len(matches) != 1:
        raise HTTPException(422, "没有找到唯一匹配的选项，请提供设置页上显示的准确名称。")
    return matches[0]


async def resolve_named_choice(change: SettingChange, user: users.User, db: AsyncSession) -> SettingChange:
    if change.setting in {"preferred_model_id", "preferred_image_model_id"} and isinstance(change.value, str):
        list_models = (
            models.list_available_models if change.setting == "preferred_model_id"
            else models.list_available_image_models
        )
        items = (await list_models(user, db))["items"]
        value = unique_match(
            [item for item in items if item.get("accessible")],
            change.value, ("id", "slug", "display_name"),
        )
        return change.model_copy(update={"value": value})
    if change.setting.startswith("mcp.") and change.target:
        rows = await mcp_user.list_user_mcp_servers(user, db)
        target = unique_match([row.model_dump() for row in rows], change.target, ("id", "slug", "name"))
        return change.model_copy(update={"target": target})
    return change


def validated_operation(change: SettingChange, request: Request, user: users.User, db: AsyncSession):
    key, value = change.setting, change.value
    if key in PROFILE:
        if value is None and key in {"display_name", "bio", "timezone", "preferred_language"}:
            raise ValueError
        body = users.UpdateProfileRequest(**{key: value})
        if key in {"timezone", "preferred_language"} and not value.strip():
            raise ValueError
        if key == "timezone":
            ZoneInfo(value.strip())
        return users.update_me, (body, user, db)
    toggles = {
        "profile_context_enabled": (users.update_profile_context, users.ProfileContextUpdateRequest, "enabled", "consent"),
        "share_sensitive_check_enabled": (users.update_share_sensitive_check, users.ShareSensitiveCheckToggleRequest, "enabled", "acknowledged_billing"),
        "ai_reactions_enabled": (users.update_ai_reactions, users.UpdateAiReactionsRequest, "ai_reactions_enabled", None),
        "ai_posts_enabled": (users.update_ai_posts, users.UpdateAiPostsRequest, "ai_posts_enabled", None),
        "memory_enabled": (memory.update_memory_settings, memory.MemorySettingsUpdateRequest, "enabled", "consent"),
        "memory_require_confirm": (memory.update_memory_settings, memory.MemorySettingsUpdateRequest, "require_confirm", None),
        "schedule_skip_memory": (memory.update_memory_settings, memory.MemorySettingsUpdateRequest, "schedule_skip_memory", None),
    }
    if key in toggles:
        if type(value) is not bool:
            raise ValueError
        handler, schema, field, consent = toggles[key]
        data = {field: value}
        if consent:
            data[consent] = change.approved
        return handler, (schema(**data), request, user, db)
    if key == "persona":
        return users.update_persona, (users.UpdatePersonaRequest(persona=value), user, db)
    if key == "assistant_name":
        return users.update_assistant_profile, (users.UpdateAssistantRequest(assistant_name=value), request, user, db)
    field = key.removeprefix("proactive.")
    if field != key and field in PROACTIVE:
        if value is None:
            raise ValueError
        body = proactive.ProactiveSettingsUpdate(**{field: value})
        if field == "timezone":
            ZoneInfo(body.timezone)
        if field in {"quiet_hours_start", "quiet_hours_end"}:
            time.fromisoformat(value)
        return proactive.update_proactive_settings, (body, user, db)
    if key == "skill.enabled" and change.target and type(value) is bool:
        return skills.toggle_skill, (change.target, skills.SkillToggleRequest(enabled=value), request, user, db)
    skill_field = key.removeprefix("skill.")
    if key.startswith("skill.") and skill_field in SKILL_FIELDS and change.target and isinstance(value, str):
        return skills.update_skill, (change.target, skills.SkillUpdateBody(**{skill_field: value}), request, user, db)
    mcp_field = key.removeprefix("mcp.")
    if key.startswith("mcp.") and mcp_field in MCP_FIELDS and change.target:
        expected_type = bool if mcp_field == "enabled" else str
        if type(value) is not expected_type:
            raise ValueError
        body = mcp_user.UserMcpServerUpdateRequest(**{mcp_field: value})
        return mcp_user.update_user_mcp_server, (uuid.UUID(change.target), body, request, user, db)
    raise HTTPException(422, "此设置需要在设置页中完成，或缺少有效的目标。")


@router.post("/change")
async def change_setting(change: SettingChange, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    if not (get_settings().agent_internal_token or "").strip():
        raise HTTPException(503, "agent_token_unconfigured")
    user = await db.get(users.User, change.user_id)
    if user is None or not user.is_active:
        raise HTTPException(404, "账号不存在")
    reason = SENSITIVE.get(change.setting)
    if reason and change.approved:
        # The approved request contains the canonical choice shown to the user.
        resolved = change
    else:
        resolved = await resolve_named_choice(change, user, db)
    try:
        handler, args = validated_operation(resolved, request, user, db)
    except (ValidationError, ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(422, "该设置的值无效。") from exc
    if reason and not change.approved:
        return {"status": "approval_required", "reason": reason, "value": resolved.value, "target": resolved.target}

    identity = hashlib.sha256(change.operation_id.encode()).hexdigest()
    key = f"chat-setting:{user.id}:{identity}"
    redis = get_redis()
    if not await redis.set(key, "started", nx=True, ex=86400):
        previous = await redis.get(key)
        return json.loads(previous) if previous and previous != "started" else {"status": "unknown"}
    try:
        await handler(*args)
    except HTTPException as exc:
        result = {"status": "failed", "message": str(exc.detail)}
    else:
        result = {"status": "applied", "scope": "account", "setting": change.setting}
    await redis.set(key, json.dumps(result), ex=86400)
    if result["status"] == "applied":
        await realtime_bus.publish_user_event(user.id, "user.settings_updated", {})
    return result
