from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from app.core.config import get_settings
from app.core.models import ModelRouter
from app.core.multimodal import (
    build_ephemeral_image_observation,
    fetch_media_fallback,
    refresh_expiring_image_urls,
    try_extract_visual_tool_payload,
    unwrap_mcp_text_result,
    upgrade_messages_images_to_base64,
)
from app.graph.specialists import get_specialist_profile, select_specialist_tools
from app.graph.state import SubagentState, empty_usage, merge_usage
from app.tools import parse_tool_error
from app.tools.catalog import DEFAULT_TOOL_CATALOG, ToolResult
from app.tools.hooks import DEFAULT_TOOL_HOOK_PIPELINE, ToolHookContext

logger = logging.getLogger("whitz.agent.subgraphs")

MAX_SUBAGENT_ITERATIONS = 8
_EXEC_PROPOSAL_RE = re.compile(r"```execute_proposal\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _select_subagent_tools(role: str, config: RunnableConfig) -> list[BaseTool]:
    return select_specialist_tools(role, config)


def _merge_usage(acc: dict[str, int] | None, msg: AIMessage) -> dict[str, int]:
    return merge_usage(acc, msg)


def _emit_subagent_tool_event(payload: dict[str, Any]) -> None:
    try:
        from langgraph.config import get_stream_writer

        writer = get_stream_writer()
        writer(payload)
    except Exception:
        pass


def _clip_tool_str(value: Any, limit: int) -> Any:
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + "\n... [truncated]"
    return value


def _extract_subagent_artifacts(messages: list[Any]) -> list[dict[str, Any]]:
    artifacts: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for msg in messages:
        if not isinstance(msg, ToolMessage):
            continue
        if getattr(msg, "name", "") not in ("write_workspace_file", "edit_workspace_file"):
            continue
        if not isinstance(msg.content, str):
            continue
        try:
            parsed = json.loads(msg.content)
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(parsed, dict) or parsed.get("error"):
            continue
        fid = str(parsed.get("file_id") or "").strip()
        if not fid or fid in seen_ids:
            continue
        seen_ids.add(fid)
        artifacts.append(
            {
                "file_id": fid,
                "filename": str(parsed.get("filename") or ""),
                "action": str(getattr(msg, "name", "")),
            }
        )
    return artifacts


def _extract_proposed_code(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    m = _EXEC_PROPOSAL_RE.search(text)
    if not m:
        return None
    try:
        parsed = json.loads(m.group(1))
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(parsed, dict) or not str(parsed.get("code") or "").strip():
        return None
    return {
        "language": str(parsed.get("language") or "python").strip() or "python",
        "code": str(parsed.get("code") or ""),
        "reason": str(parsed.get("reason") or "验证子智能体产出代码").strip(),
    }


async def _invoke_single_tool(
    tc: dict[str, Any],
    tool_map: dict[str, BaseTool],
    conv_id: str,
    config: RunnableConfig,
    *,
    subagent_role: str = "",
    parent_call_id: str = "",
) -> tuple[ToolMessage, HumanMessage | None]:
    name = str(tc.get("name") or "")
    call_id = str(tc.get("id") or name)
    args = dict(tc.get("args") or {})
    tool_obj = tool_map.get(name)
    spec = DEFAULT_TOOL_CATALOG.resolve(name, tool_obj)
    if tool_obj is None:
        err_json = json.dumps({"error": f"子智能体无权调用工具: {name}"}, ensure_ascii=False)
        return (
            ToolMessage(
                tool_call_id=call_id,
                name=name,
                content=err_json,
                status="error",
            ),
            None,
        )

    hook_ctx = ToolHookContext(
        tool_name=name,
        call_id=call_id,
        args=args,
        spec=spec,
        config=config,
        conversation_id=conv_id,
        tool_obj=tool_obj,
        event_emitter=_emit_subagent_tool_event,
    )
    blocked_res = await DEFAULT_TOOL_HOOK_PIPELINE.run_before(hook_ctx)
    if blocked_res is not None:
        return (
            ToolMessage(
                tool_call_id=call_id,
                name=name,
                content=blocked_res.to_tool_message_content(),
                status="error",
            ),
            None,
        )

    _emit_subagent_tool_event(
        {
            "type": "tool.started",
            "tool": name,
            "preview": hook_ctx.args,
            "args": hook_ctx.args,
            "call_id": call_id,
            "parent_call_id": parent_call_id or None,
            "subagent_role": subagent_role or None,
            "status": "running",
        }
    )
    started = time.monotonic()
    try:
        res = await tool_obj.ainvoke(hook_ctx.args, config=config)
        visual_payload = try_extract_visual_tool_payload(res) if name == "read_workspace_file" else None
        visual_obs: HumanMessage | None = None
        if visual_payload is not None:
            fid = str(visual_payload.get("file_id") or "")
            fname = str(visual_payload.get("filename") or "image")
            mime = str(visual_payload.get("mime_type") or "image/png")
            img_url = str(visual_payload.get("image_url") or "").strip()
            expires_at = visual_payload.get("expires_at")
            cfg_inner = dict(config.get("configurable") or {})
            router_inst: ModelRouter | None = cfg_inner.get("model_router")
            s_inst = get_settings()
            need_b64 = (
                not img_url
                or s_inst.llm_image_delivery_mode == "base64"
                or (
                    router_inst is not None
                    and await router_inst.is_capability_unsupported(
                        "image_url",
                        router_inst.endpoint_for("vision" if router_inst.endpoint_for("vision").model else "default"),
                    )
                )
            )
            if need_b64 and fid:
                fb = await fetch_media_fallback(
                    internal_mcp_base_url=str(cfg_inner.get("internal_mcp_base_url") or s_inst.internal_mcp_base_url),
                    agent_namespace=str(cfg_inner.get("agent_namespace") or ""),
                    agent_api_key=str(cfg_inner.get("agent_api_key") or ""),
                    file_id=fid,
                    mode="base64",
                )
                if fb and fb.get("image_url"):
                    img_url = str(fb["image_url"])
                    mime = str(fb.get("mime_type") or mime)
            text = json.dumps(
                {
                    "file_id": fid,
                    "filename": fname,
                    "format": "image",
                    "mime_type": mime,
                    "status": "visual_attached" if img_url else "unavailable",
                },
                ensure_ascii=False,
            )
            if img_url:
                visual_obs = build_ephemeral_image_observation(
                    file_id=fid,
                    filename=fname,
                    image_url=img_url,
                    mime_type=mime,
                    expires_at=expires_at if isinstance(expires_at, (int, float)) else None,
                )
        else:
            text = unwrap_mcp_text_result(res)

        dur_ms = round((time.monotonic() - started) * 1000.0, 1)
        err = parse_tool_error(text, None)
        tool_res = await DEFAULT_TOOL_HOOK_PIPELINE.run_after(
            hook_ctx,
            ToolResult(
                ok=err is None,
                tool=name,
                domain=spec.domain,
                risk_level=spec.risk_level,
                trust_level=spec.trust_level,
                content=text,
                error=err,
                duration_ms=dur_ms,
            ),
        )
        final_text = tool_res.to_tool_message_content()
        _emit_subagent_tool_event(
            {
                "type": "tool.completed",
                "tool": name,
                "preview": _clip_tool_str(final_text, 8000),
                "args": hook_ctx.args,
                "result": _clip_tool_str(final_text, 24000),
                "error": tool_res.error,
                "duration": dur_ms,
                "duration_ms": dur_ms,
                "call_id": call_id,
                "parent_call_id": parent_call_id or None,
                "subagent_role": subagent_role or None,
                "status": "failed" if not tool_res.ok else "completed",
            }
        )
        return ToolMessage(tool_call_id=call_id, name=name, content=final_text), visual_obs
    except Exception as exc:
        dur_ms = round((time.monotonic() - started) * 1000.0, 1)
        err_msg = str(exc)
        err_json = json.dumps({"error": err_msg}, ensure_ascii=False)
        tool_res = await DEFAULT_TOOL_HOOK_PIPELINE.run_after(
            hook_ctx,
            ToolResult(
                ok=False,
                tool=name,
                domain=spec.domain,
                risk_level=spec.risk_level,
                trust_level=spec.trust_level,
                content=err_json,
                error=err_msg,
                duration_ms=dur_ms,
            ),
        )
        final_err = tool_res.to_tool_message_content()
        _emit_subagent_tool_event(
            {
                "type": "tool.completed",
                "tool": name,
                "preview": final_err,
                "args": hook_ctx.args,
                "result": final_err,
                "error": err_msg,
                "duration": dur_ms,
                "duration_ms": dur_ms,
                "call_id": call_id,
                "parent_call_id": parent_call_id or None,
                "subagent_role": subagent_role or None,
                "status": "failed",
            }
        )
        return (
            ToolMessage(
                tool_call_id=call_id,
                name=name,
                content=final_err,
                status="error",
            ),
            None,
        )


async def _invoke_tools_for_message(
    last_msg: AIMessage,
    tools: list[BaseTool],
    config: RunnableConfig,
    *,
    subagent_role: str = "",
    parent_call_id: str = "",
) -> list[Any]:
    tool_map = {t.name: t for t in tools}
    cfg = dict(config.get("configurable") or {})
    conv_id = str(cfg.get("conversation_id") or "")
    calls = list(last_msg.tool_calls or [])
    if not calls:
        return []
    raw_pairs = await asyncio.gather(
        *[
            _invoke_single_tool(
                tc,
                tool_map,
                conv_id,
                config,
                subagent_role=subagent_role,
                parent_call_id=parent_call_id,
            )
            for tc in calls
        ],
        return_exceptions=True,
    )
    out: list[Any] = []
    obs_list: list[HumanMessage] = []
    for tc, item in zip(calls, raw_pairs):
        if isinstance(item, Exception):
            out.append(
                ToolMessage(
                    tool_call_id=str(tc.get("id") or tc.get("name") or "tool"),
                    name=str(tc.get("name") or "tool"),
                    content=json.dumps({"error": str(item)}, ensure_ascii=False),
                    status="error",
                )
            )
        else:
            tm, obs = item
            out.append(tm)
            if obs is not None:
                obs_list.append(obs)
    out.extend(obs_list)
    return out


def _build_specialist_subgraph(role: str):
    profile = get_specialist_profile(role)
    resolved_role = profile.role
    system_prompt = profile.system_prompt
    task_hint = profile.task_hint
    default_max_iters = profile.max_iterations

    async def worker_node(state: SubagentState, config: RunnableConfig) -> dict[str, Any]:
        cfg = dict(config.get("configurable") or {})
        router: ModelRouter = cfg.get("model_router") or ModelRouter()
        settings = get_settings()
        max_iters = max(
            1,
            int(state.get("max_iterations") or cfg.get("max_subagent_iterations") or default_max_iters),
        )
        tools = _select_subagent_tools(resolved_role, config)
        orig_messages = list(state.get("messages") or [])
        seed_added = not orig_messages
        if seed_added:
            task_text = str(state.get("task") or "").strip()
            ctx_text = str(state.get("context") or "").strip()
            now_str = str(cfg.get("current_time_str") or "").strip()
            sys_full = f"{system_prompt}\n当前时间：{now_str}" if now_str else system_prompt
            prompt = f"任务：{task_text}"
            if ctx_text:
                prompt += f"\n\n上下文：\n{ctx_text}"
            messages = [SystemMessage(content=sys_full), HumanMessage(content=prompt)]
        else:
            messages = orig_messages

        internal_base = str(cfg.get("internal_mcp_base_url") or settings.internal_mcp_base_url or "")
        agent_ns = str(cfg.get("agent_namespace") or "")
        agent_key = str(cfg.get("agent_api_key") or "")

        if router._has_image_content(messages):
            messages, _ = await refresh_expiring_image_urls(
                messages,
                internal_mcp_base_url=internal_base,
                agent_namespace=agent_ns,
                agent_api_key=agent_key,
            )

        candidates = await router.select_candidates(
            cfg.get("requested_route", "auto"),
            messages,
            task_hint=task_hint,
        )
        want_thinking = router.settings.llm_thinking_mode != "disabled"
        last_exc: Exception | None = None
        for ep in candidates:
            try:
                cur_messages = list(messages)
                include_thinking = want_thinking and not await router.is_capability_unsupported("thinking", ep)
                if router._has_image_content(cur_messages) and await router.is_capability_unsupported("image_url", ep):
                    cur_messages, _ = await upgrade_messages_images_to_base64(
                        cur_messages,
                        internal_mcp_base_url=internal_base,
                        agent_namespace=agent_ns,
                        agent_api_key=agent_key,
                    )
                resp = None
                for _ in range(3):
                    llm = router.build_chat_model(
                        ep,
                        streaming=False,
                        thinking_enabled=include_thinking if include_thinking else None,
                        include_thinking_params=include_thinking,
                    )
                    bound = llm.bind_tools(tools) if tools else llm
                    try:
                        resp = await bound.ainvoke(cur_messages, config=config)
                        break
                    except Exception as inner_exc:
                        if include_thinking and router.is_unsupported_thinking_param_error(inner_exc):
                            await router.mark_capability_unsupported("thinking", ep)
                            include_thinking = False
                            continue
                        if router._has_image_content(cur_messages) and router.is_image_url_fetch_error(inner_exc):
                            if not router.is_transient_url_expiry_error(inner_exc):
                                await router.mark_capability_unsupported("image_url", ep)
                            cur_messages, upgraded = await upgrade_messages_images_to_base64(
                                cur_messages,
                                internal_mcp_base_url=internal_base,
                                agent_namespace=agent_ns,
                                agent_api_key=agent_key,
                            )
                            if upgraded:
                                continue
                        raise
                if resp is None:
                    raise RuntimeError("Subagent received empty model response")
                await router.record_success(ep)
                return {
                    "messages": [*messages, resp] if seed_added else [resp],
                    "iterations": int(state.get("iterations") or 0) + 1,
                    "max_iterations": max_iters,
                    "usage": _merge_usage(state.get("usage"), resp),
                }
            except Exception as exc:
                last_exc = exc
                await router.record_failure(ep, exc=exc)
        fallback_msg = AIMessage(content=f"子智能体调用模型失败: {last_exc}")
        return {
            "messages": [*messages, fallback_msg] if seed_added else [fallback_msg],
            "iterations": int(state.get("iterations") or 0) + 1,
            "max_iterations": max_iters,
        }

    async def tools_node(state: SubagentState, config: RunnableConfig) -> dict[str, Any]:
        messages = list(state.get("messages") or [])
        last_msg = messages[-1] if messages else None
        if not isinstance(last_msg, AIMessage) or not last_msg.tool_calls:
            return {}
        tools = _select_subagent_tools(resolved_role, config)
        tool_msgs = await _invoke_tools_for_message(
            last_msg,
            tools,
            config,
            subagent_role=resolved_role,
            parent_call_id=str(state.get("parent_call_id") or ""),
        )
        return {"messages": tool_msgs}

    async def synthesizer_node(state: SubagentState, config: RunnableConfig) -> dict[str, Any]:
        messages = list(state.get("messages") or [])
        last_msg = messages[-1] if messages else None
        hit_iter_cap = isinstance(last_msg, AIMessage) and bool(getattr(last_msg, "tool_calls", None))
        final_text = ""
        if not hit_iter_cap:
            for msg in reversed(messages):
                if isinstance(msg, AIMessage) and isinstance(msg.content, str) and msg.content.strip():
                    final_text = msg.content.strip()
                    break

        usage = dict(state.get("usage") or empty_usage())
        if not final_text and messages:
            cfg = dict(config.get("configurable") or {})
            router: ModelRouter | None = cfg.get("model_router")
            if router is not None:
                try:
                    clean_msgs = [
                        m
                        for m in messages
                        if not (isinstance(m, AIMessage) and getattr(m, "tool_calls", None) and m is last_msg)
                    ]
                    clean_msgs.append(
                        HumanMessage(
                            content="你已达到最大检索轮次，请不再调用任何工具，直接基于目前收集到的所有信息给出清晰、结构化的最终结论。"
                        )
                    )
                    llm, ep = await router.get_chat_model(
                        cfg.get("requested_route", "auto"),
                        clean_msgs,
                        task_hint=task_hint,
                        streaming=False,
                    )
                    resp = await llm.ainvoke(clean_msgs, config=config)
                    usage = _merge_usage(usage, resp)
                    if isinstance(resp.content, str) and resp.content.strip():
                        final_text = resp.content.strip()
                    await router.record_success(ep)
                except Exception as exc:
                    logger.debug("Subagent forced synthesis skipped: %s", exc)

        if not final_text:
            for msg in reversed(messages):
                if isinstance(msg, AIMessage) and isinstance(msg.content, str) and msg.content.strip():
                    final_text = msg.content.strip()
                    break
        if not final_text:
            final_text = "子智能体已完成检索但未生成文本结论。"

        artifacts = _extract_subagent_artifacts(messages)
        proposed_code = _extract_proposed_code(final_text) if profile.allow_sandbox_proposal else None
        return {
            "result": final_text,
            "artifacts": artifacts,
            "proposed_code": proposed_code,
            "usage": usage,
        }

    def route_worker(state: SubagentState) -> str:
        messages = list(state.get("messages") or [])
        last_msg = messages[-1] if messages else None
        iterations = int(state.get("iterations") or 0)
        max_iters = max(1, int(state.get("max_iterations") or default_max_iters))
        if isinstance(last_msg, AIMessage) and last_msg.tool_calls and iterations < max_iters:
            return "tools"
        return "synthesizer"

    graph = StateGraph(SubagentState)
    graph.add_node("worker", worker_node)
    graph.add_node("tools", tools_node)
    graph.add_node("synthesizer", synthesizer_node)
    graph.add_edge(START, "worker")
    graph.add_conditional_edges("worker", route_worker, {"tools": "tools", "synthesizer": "synthesizer"})
    graph.add_edge("tools", "worker")
    graph.add_edge("synthesizer", END)
    return graph.compile()


def build_specialist_subgraph(role: str):
    return _build_specialist_subgraph(role)


def build_researcher_subgraph():
    return _build_specialist_subgraph("researcher")


def build_coder_subgraph():
    return _build_specialist_subgraph("coder")


def build_reviewer_subgraph():
    return _build_specialist_subgraph("reviewer")


def build_analyst_subgraph():
    return _build_specialist_subgraph("analyst")


def build_writer_subgraph():
    return _build_specialist_subgraph("writer")


def build_custom_subgraph():
    return _build_specialist_subgraph("custom")
