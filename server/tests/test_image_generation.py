"""Tests for image_registry and image_gateway."""

from __future__ import annotations

import base64
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import image_gateway, image_registry
from app.services.model_registry import ModelAccessDeniedError


def _make_runtime_model(**overrides):
    defaults = dict(
        id=uuid.uuid4(),
        slug="gpt-image-1",
        display_name="GPT Image 1",
        description="",
        provider_name="OpenAI",
        icon="openai",
        base_url="https://api.openai.com/v1",
        upstream_model="gpt-image-1",
        api_key="sk-test",
        min_tier="free",
        credits_per_image=5.0,
        currency="USD",
        price_per_image=0.04,
        supported_ratios=("1:1", "3:4", "4:3", "9:16", "16:9"),
        size_map=dict(image_registry.DEFAULT_SIZE_MAP),
        supports_edits=True,
        extra_params={},
        is_default=True,
        is_user_selectable=True,
        is_enabled=True,
        sort_order=10,
    )
    defaults.update(overrides)
    return image_registry.RuntimeImageModel(**defaults)


def test_resolve_size_for_ratio_and_url_builder():
    m = _make_runtime_model()
    ratio, size = image_registry.resolve_size_for_ratio(m, "9:16")
    assert ratio == "9:16"
    assert size == "1024x1792"

    ratio2, size2 = image_registry.resolve_size_for_ratio(m, "99:1")
    assert ratio2 == "1:1"
    assert size2 == "1024x1024"

    assert image_registry.build_openai_images_url("https://api.openai.com/v1", "generations") == "https://api.openai.com/v1/images/generations"
    assert image_registry.build_openai_images_url("https://api.openai.com/v1/", "edits") == "https://api.openai.com/v1/images/edits"


@pytest.mark.asyncio
async def test_resolve_user_image_model_tier_gating():
    pro_model = _make_runtime_model(slug="pro-img", min_tier="pro", is_default=False)
    free_model = _make_runtime_model(slug="free-img", min_tier="free", is_default=True)
    user = SimpleNamespace(
        id=uuid.uuid4(),
        membership_tier="free",
        membership_expires_at=None,
        preferred_image_model_id=pro_model.id,
    )

    with patch.object(image_registry, "list_runtime_image_models", AsyncMock(return_value=[pro_model, free_model])):
        # Explicit request for pro model as free user raises ModelAccessDeniedError
        with pytest.raises(ModelAccessDeniedError):
            await image_registry.resolve_user_image_model(MagicMock(), user, requested_model_id=pro_model.id)

        # Implicit fallback picks accessible default free_model
        picked = await image_registry.resolve_user_image_model(MagicMock(), user)
        assert picked.slug == "free-img"


@pytest.mark.asyncio
async def test_generate_and_persist_image_success_deducts_credits():
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    b64_png = base64.b64encode(png_bytes).decode("ascii")
    user_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    user = SimpleNamespace(id=user_id, membership_tier="plus", membership_expires_at=None, preferred_image_model_id=None)
    conv = SimpleNamespace(id=conv_id, user_id=user_id)
    model = _make_runtime_model(credits_per_image=5.0, currency="CNY", price_per_image=0.25)

    db = AsyncMock()
    db.get = AsyncMock(return_value=conv)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {"data": [{"b64_json": b64_png}]}

    fake_client = AsyncMock()
    fake_client.__aenter__ = AsyncMock(return_value=fake_client)
    fake_client.__aexit__ = AsyncMock(return_value=False)
    fake_client.post = AsyncMock(return_value=fake_resp)

    fake_settings = SimpleNamespace(
        cos_configured=True,
        max_file_size_bytes=20 * 1024 * 1024,
        tokens_per_credit=1000,
    )

    with (
        patch.object(image_gateway, "get_settings", return_value=fake_settings),
        patch.object(image_gateway, "resolve_user_image_model", AsyncMock(return_value=model)),
        patch.object(image_gateway.membership, "status", AsyncMock(return_value={"remaining": 50.0})),
        patch.object(image_gateway.membership, "settle", AsyncMock(return_value=True)) as settle_mock,
        patch.object(image_gateway.httpx, "AsyncClient", return_value=fake_client),
        patch.object(image_gateway.cos, "build_storage_key", return_value="k/img.png"),
        patch.object(image_gateway.cos, "put_object_bytes", AsyncMock(return_value="etag-1")),
        patch.object(
            image_gateway.cos,
            "presign_preview_urls",
            return_value={"preview_url": "https://cos/p.png", "thumb_url": "https://cos/t.png", "expires_in": 300},
        ),
        patch.object(image_gateway.file_chunks, "schedule_file_indexing", MagicMock()),
        patch.object(image_gateway.realtime_bus, "publish_user_event", AsyncMock()),
    ):
        res = await image_gateway.generate_and_persist_image(
            db,
            user=user,
            conversation_id=conv_id,
            prompt="一只赛博朋克橘猫",
            aspect_ratio="9:16",
            call_id="call-123",
        )

    assert res["aspect_ratio"] == "9:16"
    assert res["size"] == "1024x1792"
    assert res["credits_charged"] == 5.0
    assert res["preview_url"] == "https://cos/p.png"
    settle_mock.assert_awaited_once()
    assert settle_mock.call_args.args[2] == 5000
    assert settle_mock.call_args.kwargs["source_ref"] == "img:call-123"
