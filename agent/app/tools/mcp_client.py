from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from langchain_core.tools import BaseTool, StructuredTool

from app.core.multimodal import unwrap_mcp_text_result

logger = logging.getLogger("whitz.agent.mcp")

_MCP_TOOL_CACHE_TTL = 120.0
_EXTERNAL_MCP_CACHE_TTL = 60.0
_MCP_TOOL_CACHE: dict[str, tuple[float, list[BaseTool]]] = {}
_EXTERNAL_TOOL_CACHE: dict[str, tuple[float, list[BaseTool]]] = {}

MAX_EXTERNAL_MCP_TOOLS = 40
MAX_EXTERNAL_TOOL_RESULT_CHARS = 24000
_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9_-]+")


@dataclass
class McpLoadResult:
    tools: list[BaseTool] = field(default_factory=list)
    hitl_tools: list[str] = field(default_factory=list)
    external_summary: list[dict[str, Any]] = field(default_factory=list)


def namespaced_external_tool_name(slug: str, orig_name: str) -> str:
    """Create a collision-free OpenAI-safe tool name (<= 64 chars) for an external MCP tool."""
    clean_slug = _SAFE_NAME_RE.sub("_", (slug or "ext").strip().lower()).strip("_") or "ext"
    clean_tool = _SAFE_NAME_RE.sub("_", (orig_name or "tool").strip()).strip("_") or "tool"
    candidate = f"ext_{clean_slug}__{clean_tool}"
    if len(candidate) <= 64:
        return candidate
    suffix = hashlib.sha256(candidate.encode("utf-8")).hexdigest()[:8]
    keep = 64 - len(suffix) - 1
    return f"{candidate[:keep]}_{suffix}"


def _wrap_external_tool(
    raw_tool: BaseTool,
    *,
    slug: str,
    server_name: str,
    timeout_seconds: float = 30.0,
) -> BaseTool:
    orig_name = str(raw_tool.name)
    wrapped_name = namespaced_external_tool_name(slug, orig_name)
    raw_desc = str(getattr(raw_tool, "description", "") or "").strip()
    wrapped_desc = f"[外部MCP:{server_name}] {raw_desc}" if raw_desc else f"[外部MCP:{server_name}] {orig_name}"

    async def _invoke_external(**kwargs: Any) -> str:
        try:
            res = await asyncio.wait_for(raw_tool.ainvoke(kwargs), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            return json.dumps(
                {"error": f"外部 MCP 工具 `{orig_name}`（{server_name}）调用超时（>{int(timeout_seconds)}s）"},
                ensure_ascii=False,
            )
        except Exception as exc:
            return json.dumps(
                {"error": f"外部 MCP 工具 `{orig_name}`（{server_name}）执行失败: {exc}"},
                ensure_ascii=False,
            )
        text = unwrap_mcp_text_result(res)
        if len(text) > MAX_EXTERNAL_TOOL_RESULT_CHARS:
            text = (
                text[:MAX_EXTERNAL_TOOL_RESULT_CHARS]
                + f"\n... [外部 MCP 输出已截断，原长 {len(text)} 字符]"
            )
        return text

    return StructuredTool(
        name=wrapped_name,
        description=wrapped_desc[:1000],
        args_schema=getattr(raw_tool, "args_schema", None),
        coroutine=_invoke_external,
        metadata={
            "whitz_external_mcp": True,
            "mcp_slug": slug,
            "mcp_server_name": server_name,
            "orig_tool_name": orig_name,
        },
    )


async def load_whitz_mcp_tools(
    *,
    internal_mcp_base_url: str,
    agent_namespace: str,
    agent_api_key: str,
    timeout_seconds: float = 10.0,
) -> list[BaseTool]:
    """Connect to Whitz internal MCP endpoints (/files, /skills, /schedules) with short TTL caching & timeout."""
    base = (internal_mcp_base_url or "").strip().rstrip("/")
    if not base or not agent_namespace or not agent_api_key:
        return []

    cache_key = hashlib.sha256(f"{base}|{agent_namespace}|{agent_api_key}".encode("utf-8")).hexdigest()[:24]
    now = time.monotonic()
    cached = _MCP_TOOL_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _MCP_TOOL_CACHE_TTL:
        return list(cached[1])

    headers = {
        "Authorization": f"Bearer {agent_api_key}",
        "X-Whitz-Profile": agent_namespace,
        "X-Whitz-Namespace": agent_namespace,
    }
    connections: dict[str, dict[str, Any]] = {
        "whitz_files": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/files",
            "headers": headers,
        },
        "whitz_skills": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/skills",
            "headers": headers,
        },
        "whitz_schedules": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/schedules",
            "headers": headers,
        },
        "whitz_canvas": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/canvas",
            "headers": headers,
        },
        "whitz_notes": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/notes",
            "headers": headers,
        },
        "whitz_feeds": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/feeds",
            "headers": headers,
        },
        "whitz_notify": {
            "transport": "streamable_http",
            "url": f"{base}/api/internal/mcp/notify",
            "headers": headers,
        },
    }

    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient(connections)
        tools = await asyncio.wait_for(client.get_tools(), timeout=timeout_seconds)
        tool_list = list(tools)
        if tool_list:
            if len(_MCP_TOOL_CACHE) > 256:
                _MCP_TOOL_CACHE.clear()
            _MCP_TOOL_CACHE[cache_key] = (now, tool_list)
        return tool_list
    except Exception as exc:
        logger.warning("Failed to load MCP tools from %s: %s", base, exc)
        return []


async def _fetch_external_mcp_configs(
    *,
    internal_mcp_base_url: str,
    agent_namespace: str,
    agent_api_key: str,
    timeout_seconds: float = 5.0,
) -> list[dict[str, Any]]:
    base = (internal_mcp_base_url or "").strip().rstrip("/")
    if not base or not agent_namespace or not agent_api_key:
        return []
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(3.0, timeout_seconds)),
            trust_env=False,
        ) as client:
            resp = await client.get(
                f"{base}/api/internal/mcp/external-configs",
                headers={
                    "Authorization": f"Bearer {agent_api_key}",
                    "X-Whitz-Profile": agent_namespace,
                    "X-Whitz-Namespace": agent_namespace,
                },
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
            servers = data.get("servers") if isinstance(data, dict) else None
            return [s for s in (servers or []) if isinstance(s, dict)]
    except Exception as exc:
        logger.debug("External MCP config fetch skipped: %s", exc)
        return []


async def _load_single_external_server(
    cfg: dict[str, Any],
    *,
    discovery_timeout: float = 6.0,
    call_timeout: float = 30.0,
) -> tuple[list[BaseTool], list[str], dict[str, Any] | None]:
    slug = str(cfg.get("slug") or "").strip()
    name = str(cfg.get("name") or slug or "external").strip()
    url = str(cfg.get("url") or "").strip()
    transport = str(cfg.get("transport") or "streamable_http").strip().lower()
    if transport not in ("streamable_http", "sse"):
        transport = "streamable_http"
    headers = dict(cfg.get("headers") or {}) if isinstance(cfg.get("headers"), dict) else {}
    disabled = {str(x).strip() for x in (cfg.get("disabled_tools") or []) if str(x).strip()}
    hitl_raw = {str(x).strip() for x in (cfg.get("hitl_tools") or []) if str(x).strip()}
    if not slug or not url:
        return [], [], None

    cache_sig = json.dumps(
        {"url": url, "transport": transport, "headers": sorted(headers.items()), "disabled": sorted(disabled)},
        sort_keys=True,
    )
    cache_key = hashlib.sha256(f"{slug}|{cache_sig}".encode("utf-8")).hexdigest()[:24]
    now = time.monotonic()

    wrapped_tools: list[BaseTool] | None = None
    cached = _EXTERNAL_TOOL_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _EXTERNAL_MCP_CACHE_TTL:
        wrapped_tools = list(cached[1])
    else:
        try:
            from langchain_mcp_adapters.client import MultiServerMCPClient

            client = MultiServerMCPClient(
                {
                    slug: {
                        "transport": transport,
                        "url": url,
                        "headers": headers,
                    }
                }
            )
            raw_tools = await asyncio.wait_for(client.get_tools(), timeout=discovery_timeout)
            wrapped_tools = []
            for rt in raw_tools:
                orig_name = str(getattr(rt, "name", "") or "")
                if not orig_name or orig_name in disabled:
                    continue
                wrapped_tools.append(
                    _wrap_external_tool(
                        rt,
                        slug=slug,
                        server_name=name,
                        timeout_seconds=call_timeout,
                    )
                )
            if len(_EXTERNAL_TOOL_CACHE) > 256:
                _EXTERNAL_TOOL_CACHE.clear()
            _EXTERNAL_TOOL_CACHE[cache_key] = (now, wrapped_tools)
        except Exception as exc:
            logger.warning("Failed to load external MCP server %s (%s): %s", slug, url, exc)
            return [], [], None

    hitl_names: list[str] = []
    for t in wrapped_tools:
        meta = getattr(t, "metadata", None) or {}
        orig = str(meta.get("orig_tool_name") or "")
        if orig in hitl_raw or t.name in hitl_raw or "*" in hitl_raw:
            hitl_names.append(t.name)

    summary = {
        "slug": slug,
        "name": name,
        "tool_count": len(wrapped_tools),
        "tools": [t.name for t in wrapped_tools[:20]],
    }
    return wrapped_tools, hitl_names, summary


async def load_all_mcp_tools(
    *,
    internal_mcp_base_url: str,
    agent_namespace: str,
    agent_api_key: str,
    external_configs: list[dict[str, Any]] | None = None,
    timeout_seconds: float = 10.0,
) -> McpLoadResult:
    """Load both Whitz internal MCP tools and user-configured external remote MCP tools with isolation."""
    internal_task = load_whitz_mcp_tools(
        internal_mcp_base_url=internal_mcp_base_url,
        agent_namespace=agent_namespace,
        agent_api_key=agent_api_key,
        timeout_seconds=timeout_seconds,
    )
    configs_task = (
        asyncio.sleep(0, result=list(external_configs))
        if external_configs is not None
        else _fetch_external_mcp_configs(
            internal_mcp_base_url=internal_mcp_base_url,
            agent_namespace=agent_namespace,
            agent_api_key=agent_api_key,
            timeout_seconds=min(5.0, timeout_seconds),
        )
    )
    internal_tools, resolved_ext_configs = await asyncio.gather(internal_task, configs_task)

    ext_tools: list[BaseTool] = []
    hitl_tools: list[str] = []
    summaries: list[dict[str, Any]] = []
    if resolved_ext_configs:
        ext_results = await asyncio.gather(
            *[_load_single_external_server(cfg) for cfg in resolved_ext_configs],
            return_exceptions=True,
        )
        for item in ext_results:
            if isinstance(item, Exception):
                continue
            tools_part, hitl_part, summary = item
            for t in tools_part:
                if len(ext_tools) >= MAX_EXTERNAL_MCP_TOOLS:
                    break
                ext_tools.append(t)
            allowed_set = {t.name for t in ext_tools}
            for hn in hitl_part:
                if hn in allowed_set and hn not in hitl_tools:
                    hitl_tools.append(hn)
            if summary is not None and tools_part:
                summaries.append(summary)

    return McpLoadResult(
        tools=[*internal_tools, *ext_tools],
        hitl_tools=hitl_tools,
        external_summary=summaries,
    )
