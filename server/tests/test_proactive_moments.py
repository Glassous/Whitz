from __future__ import annotations

import io
import random
import uuid
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from PIL import Image

from app.api.routes import admin_proactive, users as users_route
from app.db.models import Message, ProactiveGlobalConfig, ProactiveTrigger
from app.services import (
    festival_calendar,
    proactive_images,
    proactive_seed,
    proactive_service,
    realtime_bus,
)
from app.services.image_registry import RuntimeImageModel


def _make_png_bytes(size: tuple[int, int] = (1400, 1200), fmt: str = "WEBP") -> bytes:
    img = Image.new("RGBA", size, (220, 80, 90, 255))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _fake_model(*, supports_edits: bool = True, currency: str = "USD", price: float = 0.04) -> RuntimeImageModel:
    return RuntimeImageModel(
        id=uuid.uuid4(),
        slug="test-img",
        display_name="Test Image",
        description="",
        provider_name="test",
        icon="",
        base_url="https://example.com/v1",
        upstream_model="gpt-image-1",
        api_key="sk-test",
        min_tier="pro",
        credits_per_image=5.0,
        currency=currency,
        price_per_image=price,
        supported_ratios=("1:1",),
        size_map={"1:1": "1024x1024"},
        supports_edits=supports_edits,
        extra_params={},
        is_default=True,
        is_user_selectable=True,
        is_enabled=True,
        sort_order=1,
    )


def test_default_seed_invariants() -> None:
    slugs = [t["slug"] for t in proactive_seed.DEFAULT_TRIGGERS]
    assert len(slugs) == len(set(slugs))
    for item in proactive_seed.DEFAULT_TRIGGERS:
        assert item["theme"] in proactive_service.VALID_THEMES
        assert item["category"] in proactive_service.VALID_CATEGORIES
        assert len(item["templates"]) >= 4
        if item["slug"] == "reactivation":
            assert item["enabled"] is False


def test_regression_message_and_realtime_bus_contracts() -> None:
    assert hasattr(Message, "tool_payload")
    assert not hasattr(Message, "meta")
    assert callable(getattr(realtime_bus, "publish_user_event", None))


def test_solar_and_lunar_calendar_matching() -> None:
    assert festival_calendar.Solar is not None, "lunar-python must be installed"

    by_slug = {t["slug"]: SimpleNamespace(id=uuid.uuid4(), **t, date_overrides={}, schedule_date=None) for t in proactive_seed.DEFAULT_TRIGGERS}

    # 2026 春节 = 2026-02-17, 除夕 = 2026-02-16, 中秋 = 2026-09-25
    assert festival_calendar.match_trigger_on_date(by_slug["lunar_new_year_eve"], date(2026, 2, 16)) is not None
    assert festival_calendar.match_trigger_on_date(by_slug["lunar_new_year_eve"], date(2026, 2, 17)) is None
    assert festival_calendar.match_trigger_on_date(by_slug["spring_festival"], date(2026, 2, 17)) is not None
    assert festival_calendar.match_trigger_on_date(by_slug["mid_autumn"], date(2026, 9, 25)) is not None
    assert festival_calendar.match_trigger_on_date(by_slug["christmas_eve"], date(2026, 12, 24)) is not None

    # 2027 春节 = 2027-02-06, 除夕 = 2027-02-05
    assert festival_calendar.match_trigger_on_date(by_slug["spring_festival"], date(2027, 2, 6)) is not None
    assert festival_calendar.match_trigger_on_date(by_slug["lunar_new_year_eve"], date(2027, 2, 5)) is not None


def test_date_override_replaces_auto_lunar_date() -> None:
    tr = SimpleNamespace(
        id=uuid.uuid4(),
        slug="spring_festival",
        trigger_type="lunar",
        calendar_rule={"lunar_month": 1, "lunar_day": 1},
        date_overrides={"2026": "2026-02-18"},
    )
    assert festival_calendar.match_trigger_on_date(tr, date(2026, 2, 17)) is None
    hit = festival_calendar.match_trigger_on_date(tr, date(2026, 2, 18))
    assert hit is not None and hit.overridden is True


def test_birthday_leap_day_and_anniversary_and_reactivation() -> None:
    bday = SimpleNamespace(id=uuid.uuid4(), slug="birthday", trigger_type="birthday", calendar_rule={}, date_overrides={})
    # Born Feb 29 2000 -> matches Feb 28 in non-leap year 2026
    hit = festival_calendar.match_trigger_on_date(bday, date(2026, 2, 28), user_birthday=date(2000, 2, 29))
    assert hit is not None and hit.years == 26
    assert festival_calendar.match_trigger_on_date(bday, date(2026, 2, 27), user_birthday=date(2000, 2, 29)) is None

    anniv = SimpleNamespace(id=uuid.uuid4(), slug="anniv", trigger_type="anniversary", calendar_rule={}, date_overrides={})
    assert festival_calendar.match_trigger_on_date(anniv, date(2026, 5, 1), user_created_date=date(2026, 5, 1)) is None
    a_hit = festival_calendar.match_trigger_on_date(anniv, date(2027, 5, 1), user_created_date=date(2026, 5, 1))
    assert a_hit is not None and a_hit.years == 1

    react = SimpleNamespace(id=uuid.uuid4(), slug="reactivation", trigger_type="reactivation", calendar_rule={"inactive_days": 14}, date_overrides={})
    now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    r_hit = festival_calendar.match_trigger_on_date(
        react,
        date(2026, 12, 24),
        last_user_message_at=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
        now_utc=now,
    )
    assert r_hit is not None and r_hit.period == "2026-12"
    assert (
        festival_calendar.match_trigger_on_date(
            react,
            date(2026, 12, 24),
            last_user_message_at=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
            now_utc=now,
        )
        is None
    )


def test_same_day_priority_and_send_window_and_preview() -> None:
    t_bday = SimpleNamespace(id=uuid.uuid4(), slug="birthday", priority=100)
    t_mid = SimpleNamespace(id=uuid.uuid4(), slug="mid_autumn", priority=90)
    m = festival_calendar.CalendarMatch(period="2026", local_date=date(2026, 9, 25), label="x")
    picked = festival_calendar.pick_highest_priority([(t_mid, m), (t_bday, m)])
    assert picked is not None and picked[0].slug == "birthday"

    assert festival_calendar.is_in_time_window(datetime(2026, 12, 24, 19, 0), "18:00", "21:30") is True
    assert festival_calendar.is_in_time_window(datetime(2026, 12, 24, 22, 0), "18:00", "21:30") is False
    assert festival_calendar.is_in_time_window(datetime(2026, 12, 24, 23, 30), "22:30", "08:00") is True

    triggers = [
        SimpleNamespace(
            id=uuid.uuid4(),
            slug="christmas_eve",
            name="平安夜",
            category="festival",
            trigger_type="solar",
            calendar_rule={"month": 12, "day": 24},
            date_overrides={},
            schedule_date=None,
            theme="christmas_eve_pine",
            emoji="🎄",
            priority=85,
            enabled=True,
            send_window_start="18:00",
            send_window_end="21:30",
        )
    ]
    preview = festival_calendar.preview_upcoming_triggers(triggers, start_date=date(2026, 12, 20), days=10)
    assert len(preview) == 1 and preview[0]["date"] == "2026-12-24"


def test_template_rendering_and_avatar_normalization() -> None:
    tr = ProactiveTrigger(
        id=uuid.uuid4(),
        slug="test",
        name="元旦",
        templates=[{"key": "v1", "title": "{user_name} 新年好", "body": "嗨 {user_name}，{assistant_name} 祝你第 {years} 年开心 {unmatched}"}],
    )
    rendered = proactive_service.render_template_variant(
        tr, user_name="小林", assistant_name="Whitz", years=2, rng=random.Random(42)
    )
    assert rendered["variant_key"] == "v1"
    assert rendered["title"] == "小林 新年好"
    assert "小林" in rendered["body"] and "{unmatched}" in rendered["body"]

    raw_webp = _make_png_bytes((1500, 1000), fmt="WEBP")
    png_bytes, fname, mime = proactive_images.prepare_avatar_png(raw_webp, max_side=1024)
    assert fname == "user_avatar.png" and mime == "image/png"
    with Image.open(io.BytesIO(png_bytes)) as out:
        assert max(out.size) <= 1024
        assert out.format == "PNG"


def test_read_user_avatar_bytes_roundtrip(monkeypatch) -> None:
    uid = uuid.uuid4()
    png_raw = _make_png_bytes((128, 128), fmt="PNG")
    store = {f"{uid}.png": png_raw}

    class _FakeFile:
        def __init__(self, key: str) -> None:
            self._key = key

        def is_file(self) -> bool:
            return self._key in store

        def read_bytes(self) -> bytes:
            return store[self._key]

    class _FakeDir:
        def __truediv__(self, name: str) -> _FakeFile:
            return _FakeFile(name)

    monkeypatch.setattr(users_route, "_avatars_dir", lambda: _FakeDir())

    res = users_route.read_user_avatar_bytes(uid)
    assert res is not None
    assert res[0] == png_raw and res[1] == "avatar.png" and res[2] == "image/png"
    assert users_route.read_user_avatar_bytes(uuid.uuid4()) is None


@pytest.mark.asyncio
async def test_proactive_image_three_tier_fallback_and_kill_switches() -> None:
    user = SimpleNamespace(id=uuid.uuid4(), display_name="Alice")
    conv_id = uuid.uuid4()
    tr = ProactiveTrigger(
        id=uuid.uuid4(),
        slug="spring_festival",
        name="春节",
        allow_image=True,
        avatar_blend_enabled=True,
        image_prompt_template="Joyful illustration integrating the reference avatar.",
    )
    user_cfg = SimpleNamespace(avatar_blend_consent=True)
    global_cfg = ProactiveGlobalConfig(
        id=1,
        enabled=True,
        image_enabled=True,
        monthly_global_budget_usd=20.0,
        monthly_global_budget_cny=140.0,
        monthly_user_budget_usd=1.0,
        monthly_user_budget_cny=7.0,
    )
    fake_settings = SimpleNamespace(cos_configured=True)
    model = _fake_model(supports_edits=True, currency="USD", price=0.05)
    avatar_raw = _make_png_bytes((256, 256), fmt="PNG")

    # 1. Image kill switch short-circuits without calling gateway
    global_cfg.image_enabled = False
    r_ks = await proactive_images.generate_proactive_card_image(
        AsyncMock(), user=user, conversation_id=conv_id, trigger=tr, global_cfg=global_cfg, user_cfg=user_cfg
    )
    assert r_ks.image_item is None and r_ks.degraded_reason == "kill_switch_image"
    global_cfg.image_enabled = True

    # 2. Budget exceeded short-circuits gracefully
    with (
        patch.object(proactive_images, "get_settings", return_value=fake_settings),
        patch.object(proactive_images, "pick_proactive_image_model", AsyncMock(return_value=model)),
        patch.object(proactive_images, "check_image_budget", AsyncMock(return_value=(False, "global_budget_exceeded"))),
    ):
        r_b = await proactive_images.generate_proactive_card_image(
            AsyncMock(),
            user=user,
            conversation_id=conv_id,
            trigger=tr,
            global_cfg=global_cfg,
            user_cfg=user_cfg,
            avatar_reader=lambda _uid: (avatar_raw, "avatar.png", "image/png"),
        )
    assert r_b.image_item is None and r_b.degraded_reason == "global_budget_exceeded"

    # 3. L1 avatar-blended edit succeeds with bill_credits=False
    fake_file_id = str(uuid.uuid4())
    mock_gw = AsyncMock(
        return_value={
            "file_id": fake_file_id,
            "filename": "gift_spring.png",
            "ext": ".png",
            "mime_type": "image/png",
            "size_bytes": 1234,
            "aspect_ratio": "1:1",
            "mode": "edit",
            "model_name": "Test Image",
            "preview_url": "https://cos.example/p",
            "thumb_url": "https://cos.example/t",
        }
    )
    with (
        patch.object(proactive_images, "get_settings", return_value=fake_settings),
        patch.object(proactive_images, "pick_proactive_image_model", AsyncMock(return_value=model)),
        patch.object(proactive_images, "check_image_budget", AsyncMock(return_value=(True, None))),
        patch.object(proactive_images.image_gateway, "generate_and_persist_image", mock_gw),
    ):
        r_l1 = await proactive_images.generate_proactive_card_image(
            AsyncMock(),
            user=user,
            conversation_id=conv_id,
            trigger=tr,
            global_cfg=global_cfg,
            user_cfg=user_cfg,
            avatar_reader=lambda _uid: (avatar_raw, "avatar.png", "image/png"),
        )
    assert r_l1.avatar_blended is True and r_l1.degraded_reason is None and r_l1.cost_amount == 0.05
    assert mock_gw.await_args.kwargs["bill_credits"] is False
    assert mock_gw.await_args.kwargs["skip_user_credit_check"] is True
    assert mock_gw.await_args.kwargs["source_image_bytes"] is not None

    # 4. L1 fails -> L2 generation fallback
    mock_gw_l2 = AsyncMock(
        side_effect=[
            RuntimeError("edits 500"),
            {
                "file_id": fake_file_id,
                "filename": "gift_fallback.png",
                "ext": ".png",
                "mime_type": "image/png",
                "size_bytes": 999,
                "aspect_ratio": "1:1",
                "mode": "generate",
                "model_name": "Test Image",
            },
        ]
    )
    with (
        patch.object(proactive_images, "get_settings", return_value=fake_settings),
        patch.object(proactive_images, "pick_proactive_image_model", AsyncMock(return_value=model)),
        patch.object(proactive_images, "check_image_budget", AsyncMock(return_value=(True, None))),
        patch.object(proactive_images.image_gateway, "generate_and_persist_image", mock_gw_l2),
    ):
        r_l2 = await proactive_images.generate_proactive_card_image(
            AsyncMock(),
            user=user,
            conversation_id=conv_id,
            trigger=tr,
            global_cfg=global_cfg,
            user_cfg=user_cfg,
            avatar_reader=lambda _uid: (avatar_raw, "avatar.png", "image/png"),
        )
    assert r_l2.avatar_blended is False
    assert r_l2.image_item is not None
    assert r_l2.degraded_reason == "avatar_edit_failed_fallback"

    # 5. L1 + L2 both fail -> L3 text-only graceful degradation
    mock_gw_l3 = AsyncMock(side_effect=[RuntimeError("edits err"), RuntimeError("gen err")])
    with (
        patch.object(proactive_images, "get_settings", return_value=fake_settings),
        patch.object(proactive_images, "pick_proactive_image_model", AsyncMock(return_value=model)),
        patch.object(proactive_images, "check_image_budget", AsyncMock(return_value=(True, None))),
        patch.object(proactive_images.image_gateway, "generate_and_persist_image", mock_gw_l3),
    ):
        r_l3 = await proactive_images.generate_proactive_card_image(
            AsyncMock(),
            user=user,
            conversation_id=conv_id,
            trigger=tr,
            global_cfg=global_cfg,
            user_cfg=user_cfg,
            avatar_reader=lambda _uid: (avatar_raw, "avatar.png", "image/png"),
        )
    assert r_l3.image_item is None and r_l3.cost_amount == 0.0 and r_l3.degraded_reason == "upstream_image_error"


def test_admin_proactive_helpers() -> None:
    assert admin_proactive._rate_pct(3, 12) == 25.0
    assert admin_proactive._rate_pct(1, 0) == 0.0
    assert admin_proactive._normalize_slug("Spring Festival 2027!") == "spring_festival_2027"
