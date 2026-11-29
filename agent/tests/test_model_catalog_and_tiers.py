from __future__ import annotations

import pytest
from langchain_core.messages import HumanMessage

from app.cache.semantic_cache import RedisCacheStore, SemanticCache
from app.core.config import AgentSettings
from app.core.model_catalog import CatalogEntry, build_from_settings, fetch_catalog, invalidate_catalog_cache
from app.core.models import ModelRouter


def _sample_catalog() -> list[CatalogEntry]:
    return [
        CatalogEntry(
            id="11111111-1111-1111-1111-111111111111",
            slug="whitz-lite",
            display_name="Whitz Lite",
            base_url="https://lite.example/v1",
            upstream_model="lite-chat",
            api_key="sk-lite",
            min_tier="free",
            credit_multiplier=0.5,
            supports_vision=False,
            supports_thinking=False,
            thinking_param_style="none",
            system_roles=("default", "fast"),
            sort_order=10,
        ),
        CatalogEntry(
            id="22222222-2222-2222-2222-222222222222",
            slug="whitz-plus-vision",
            display_name="Whitz Plus Vision",
            base_url="https://plus.example/v1",
            upstream_model="plus-vl",
            api_key="sk-plus",
            min_tier="plus",
            credit_multiplier=1.5,
            supports_vision=True,
            supports_thinking=True,
            thinking_param_style="qwen",
            system_roles=("vision",),
            sort_order=20,
        ),
        CatalogEntry(
            id="33333333-3333-3333-3333-333333333333",
            slug="whitz-pro-reason",
            display_name="Whitz Pro Reason",
            base_url="https://pro.example/v1",
            upstream_model="pro-reasoner",
            api_key="sk-pro",
            min_tier="pro",
            credit_multiplier=2.5,
            supports_vision=True,
            supports_thinking=True,
            thinking_param_style="deepseek",
            system_roles=("reasoning",),
            sort_order=30,
        ),
    ]


@pytest.mark.asyncio
async def test_router_enforces_tier_gating_and_blocks_cross_tier_fallback() -> None:
    catalog = _sample_catalog()
    settings = AgentSettings(llm_thinking_mode="auto")

    # Free user attempts to request Pro model explicitly -> blocked, only Free endpoint allowed
    free_router = ModelRouter(
        settings=settings,
        catalog=catalog,
        user_tier="free",
        requested_model_id="33333333-3333-3333-3333-333333333333",
    )
    free_candidates = await free_router.select_candidates("auto", [HumanMessage(content="请一步步推导这个数学证明")])
    assert len(free_candidates) == 1
    assert free_candidates[0].model == "lite-chat"
    assert free_candidates[0].credit_multiplier == 0.5
    assert all(ep.min_tier == "free" for ep in free_candidates)

    # Free user sending image must not leak Plus-only vision model
    vision_msg = HumanMessage(content=[{"type": "image_url", "image_url": {"url": "https://img/a.png"}}])
    free_vis_candidates = await free_router.select_candidates("auto", [vision_msg])
    assert all(ep.model_id != "22222222-2222-2222-2222-222222222222" for ep in free_vis_candidates)

    # Thinking decision disables thinking for non-thinking Free model
    thinking_on, _, _ = await free_router.resolve_thinking_decision("auto", [HumanMessage(content="深度思考这个问题")])
    assert thinking_on is False

    # Plus user can access Lite + Plus Vision, still cannot access Pro Reasoner
    plus_router = ModelRouter(
        settings=settings,
        catalog=catalog,
        user_tier="plus",
        requested_model_id="22222222-2222-2222-2222-222222222222",
    )
    plus_candidates = await plus_router.select_candidates("auto", [vision_msg])
    assert plus_candidates[0].model == "plus-vl"
    assert plus_candidates[0].credit_multiplier == 1.5
    assert all(ep.min_tier in {"free", "plus"} for ep in plus_candidates)

    # Pro user requesting Pro model directly selects Pro first
    pro_router = ModelRouter(
        settings=settings,
        catalog=catalog,
        user_tier="pro",
        requested_model_id="33333333-3333-3333-3333-333333333333",
    )
    pro_candidates = await pro_router.select_candidates("auto", [HumanMessage(content="hello")])
    assert pro_candidates[0].model == "pro-reasoner"
    assert pro_candidates[0].credit_multiplier == 2.5

    # Explicit server-provided allowed_model_ids further restricts candidates
    scoped_router = ModelRouter(
        settings=settings,
        catalog=catalog,
        user_tier="pro",
        allowed_model_ids=["11111111-1111-1111-1111-111111111111"],
    )
    scoped_candidates = await scoped_router.select_candidates("reasoning", [HumanMessage(content="solve")])
    assert len(scoped_candidates) == 1
    assert scoped_candidates[0].model == "lite-chat"


def test_router_per_model_thinking_styles() -> None:
    router = ModelRouter(settings=AgentSettings(llm_thinking_mode="auto"), catalog=_sample_catalog(), user_tier="pro")
    pro_ep = router.endpoint_for("reasoning")
    plus_ep = router.endpoint_for("vision")
    lite_ep = router.endpoint_for("default")

    llm_pro = router.build_chat_model(pro_ep, thinking_enabled=True)
    assert llm_pro.extra_body == {"thinking": {"type": "enabled"}}

    llm_plus = router.build_chat_model(plus_ep, thinking_enabled=True)
    assert llm_plus.extra_body == {"enable_thinking": True}

    llm_lite = router.build_chat_model(lite_ep, thinking_enabled=True)
    assert llm_lite.extra_body is None


@pytest.mark.asyncio
async def test_fetch_catalog_caches_by_version_and_builds_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    invalidate_catalog_cache()
    calls = {"n": 0}
    redis_ver = {"v": "1"}

    class _FakeRedis:
        async def get(self, key: str):
            return redis_ver["v"]

    class _FakeResp:
        def __init__(self, ver: str, name: str):
            self.status_code = 200
            self._data = {
                "version": ver,
                "models": [
                    {
                        "id": f"id-{ver}",
                        "slug": name,
                        "display_name": name,
                        "base_url": "https://api.example/v1",
                        "upstream_model": name,
                        "api_key": "sk-test",
                        "min_tier": "free",
                        "credit_multiplier": 1.0,
                        "system_roles": ["default"],
                    }
                ],
            }

        def json(self):
            return self._data

    class _FakeClient:
        async def get(self, url: str, headers=None):
            calls["n"] += 1
            return _FakeResp(redis_ver["v"], f"model-v{redis_ver['v']}")

    monkeypatch.setattr("app.core.model_catalog._get_catalog_client", lambda: _FakeClient())
    s = AgentSettings(internal_mcp_base_url="http://server:8000", agent_internal_token="tok")

    first = await fetch_catalog(s, _FakeRedis())
    second = await fetch_catalog(s, _FakeRedis())
    assert len(first) == 1 and first[0].slug == "model-v1"
    assert second[0].slug == "model-v1"
    assert calls["n"] == 1  # Hit in-process cache for same Redis version

    redis_ver["v"] = "2"
    third = await fetch_catalog(s, _FakeRedis())
    assert third[0].slug == "model-v2"
    assert calls["n"] == 2

    # Fallback builds from legacy env settings when configured
    fallback = build_from_settings(AgentSettings(llm_base_url="http://llm/v1", llm_model="fallback-m", llm_api_key="k"))
    assert len(fallback) == 1 and fallback[0].upstream_model == "fallback-m"


@pytest.mark.asyncio
async def test_semantic_cache_isolates_by_tier_and_model_id() -> None:
    class _MemRedis:
        async def get(self, key: str):
            return None

    sc = SemanticCache(store=RedisCacheStore(_MemRedis()), embedding_client=None, enabled=True)
    k1 = await sc._build_scope_key(user_id="u1", model_route="auto", model_id="m1", user_tier="free")
    k2 = await sc._build_scope_key(user_id="u1", model_route="auto", model_id="m2", user_tier="free")
    k3 = await sc._build_scope_key(user_id="u1", model_route="auto", model_id="m1", user_tier="pro")
    assert len({k1, k2, k3}) == 3
