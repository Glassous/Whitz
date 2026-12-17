"""Composable Before/After Tool Hooks pipeline for Whitz agent tool governance."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Protocol, Sequence

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool

from app.core.metrics import (
    AGENT_GUARDRAIL_TRIGGERS_TOTAL,
    AGENT_TOOL_CALLS_TOTAL,
    AGENT_TOOL_DURATION_SECONDS,
)
from app.tools import parse_tool_error
from app.tools.catalog import DEFAULT_TOOL_CATALOG, ToolCatalog, ToolResult, ToolSpec

logger = logging.getLogger("whitz.agent.tool_hooks")


@dataclass
class ToolHookContext:
    """Mutable context passed through before_tool and after_tool hooks."""

    tool_name: str
    call_id: str
    args: dict[str, Any]
    spec: ToolSpec
    config: RunnableConfig
    conversation_id: str = ""
    tool_obj: BaseTool | None = None
    event_emitter: Callable[[dict[str, Any]], None] | None = None
    blocked: bool = False
    block_reason: str | None = None
    block_payload: dict[str, Any] | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BeforeToolHook(Protocol):
    async def before_tool(self, ctx: ToolHookContext) -> None: ...


class AfterToolHook(Protocol):
    async def after_tool(self, ctx: ToolHookContext, result: ToolResult) -> ToolResult: ...


def _emit_event(ctx: ToolHookContext, payload: dict[str, Any]) -> None:
    if ctx.event_emitter is not None:
        try:
            ctx.event_emitter(payload)
            return
        except Exception:
            pass
    try:
        from langgraph.config import get_stream_writer

        get_stream_writer()(payload)
    except Exception:
        pass


class ConversationIdInjectHook:
    """Automatically injects `conversation_id` for workspace & schedule tools."""

    async def before_tool(self, ctx: ToolHookContext) -> None:
        if ctx.conversation_id and ctx.spec.requires_conversation_id:
            ctx.args.setdefault("conversation_id", ctx.conversation_id)


class GuardrailBeforeToolHook:
    """Runs GuardrailEngine.inspect_tool_call before tool execution."""

    async def before_tool(self, ctx: ToolHookContext) -> None:
        cfg_tool = dict((ctx.config or {}).get("configurable") or {})
        g_engine = cfg_tool.get("guardrail_engine")
        if g_engine is None or not hasattr(g_engine, "inspect_tool_call"):
            return
        dec = g_engine.inspect_tool_call(ctx.tool_name, ctx.args)
        if not dec.allowed:
            cat = dec.matches[0].category if dec.matches else "tool_policy"
            try:
                AGENT_GUARDRAIL_TRIGGERS_TOTAL.labels(stage="tool", action=dec.action, category=cat).inc()
            except Exception:
                pass
            payload = dec.to_event_payload()
            _emit_event(ctx, {"type": "guardrail.event", **payload, "tool": ctx.tool_name})
            ctx.blocked = True
            ctx.block_reason = dec.reason or f"工具 {ctx.tool_name} 参数触发安全护栏拦截"
            ctx.block_payload = payload


class UntrustedOutputSanitizeHook:
    """Applies indirect prompt-injection inspection, random-Nonce Spotlighting, and taint tracking."""

    async def after_tool(self, ctx: ToolHookContext, result: ToolResult) -> ToolResult:
        if ctx.spec.trust_level != "untrusted_external" or not result.content or result.guardrail_blocked:
            return result
        cfg_tool = dict((ctx.config or {}).get("configurable") or {})
        # Mark turn as tainted by untrusted external data for downstream privilege escalation checks
        taint_tracker = cfg_tool.get("taint_tracker")
        if isinstance(taint_tracker, dict):
            taint_tracker["tainted"] = True
            sources = taint_tracker.setdefault("sources", [])
            if isinstance(sources, list) and ctx.tool_name not in sources:
                sources.append(ctx.tool_name)

        g_engine = cfg_tool.get("guardrail_engine")
        if g_engine is None or not hasattr(g_engine, "inspect_tool_output"):
            return result
        nonce = str(cfg_tool.get("nonce_seed") or "").strip() or None
        try:
            out_dec = g_engine.inspect_tool_output(ctx.tool_name, result.content, nonce=nonce)
        except TypeError:
            out_dec = g_engine.inspect_tool_output(ctx.tool_name, result.content)

        # Layer 4: optional fast-LLM semantic check on medium-suspicion outputs
        if (
            35 <= out_dec.risk_score < 70
            and hasattr(g_engine, "inspect_tool_output_semantic")
            and cfg_tool.get("model_router") is not None
        ):
            detected, sem_reason = await g_engine.inspect_tool_output_semantic(
                ctx.tool_name,
                result.content,
                model_router=cfg_tool.get("model_router"),
            )
            if detected:
                _emit_event(
                    ctx,
                    {
                        "type": "guardrail.event",
                        "stage": "tool",
                        "allowed": True,
                        "action": "warn",
                        "risk_score": 80,
                        "reason": f"语义防注入告警（{ctx.tool_name}）：{sem_reason}",
                        "tool": ctx.tool_name,
                    },
                )

        if out_dec.matches:
            _emit_event(ctx, {"type": "guardrail.event", **out_dec.to_event_payload(), "tool": ctx.tool_name})
        sanitized = out_dec.sanitized_text or result.content
        result.content = sanitized
        result.sanitized = bool(out_dec.sanitized_text and out_dec.sanitized_text != "")
        result.metadata["tainted_source"] = ctx.tool_name
        return result


class ToolMetricsHook:
    """Records Prometheus call count & duration histograms by domain and risk_level."""

    async def after_tool(self, ctx: ToolHookContext, result: ToolResult) -> ToolResult:
        status = "blocked" if result.guardrail_blocked else ("ok" if result.status == "success" else "error")
        try:
            AGENT_TOOL_CALLS_TOTAL.labels(
                tool=ctx.tool_name,
                domain=ctx.spec.domain,
                risk_level=ctx.spec.risk_level,
                status=status,
            ).inc()
            AGENT_TOOL_DURATION_SECONDS.labels(
                domain=ctx.spec.domain,
                risk_level=ctx.spec.risk_level,
            ).observe(max(0.0, result.duration_ms / 1000.0))
        except Exception:
            pass
        return result


class ToolHookPipeline:
    """Executes BeforeToolHooks -> tool invocation -> AfterToolHooks and returns a ToolResult."""

    def __init__(
        self,
        *,
        catalog: ToolCatalog | None = None,
        before_hooks: Sequence[BeforeToolHook] | None = None,
        after_hooks: Sequence[AfterToolHook] | None = None,
    ) -> None:
        self.catalog = catalog or DEFAULT_TOOL_CATALOG
        self.before_hooks: list[BeforeToolHook] = (
            list(before_hooks)
            if before_hooks is not None
            else [ConversationIdInjectHook(), GuardrailBeforeToolHook()]
        )
        self.after_hooks: list[AfterToolHook] = (
            list(after_hooks)
            if after_hooks is not None
            else [UntrustedOutputSanitizeHook(), ToolMetricsHook()]
        )

    async def run_before(self, ctx: ToolHookContext) -> ToolResult | None:
        for hook in self.before_hooks:
            await hook.before_tool(ctx)
            if ctx.blocked:
                err_content = json.dumps(
                    {
                        "error": ctx.block_reason or f"工具 {ctx.tool_name} 触发前置拦截",
                        **({"guardrail": ctx.block_payload} if ctx.block_payload else {}),
                    },
                    ensure_ascii=False,
                )
                blocked_result = ToolResult(
                    ok=False,
                    tool=ctx.tool_name,
                    domain=ctx.spec.domain,
                    risk_level=ctx.spec.risk_level,
                    trust_level=ctx.spec.trust_level,
                    content=err_content,
                    error=ctx.block_reason,
                    guardrail_blocked=True,
                )
                return await self.run_after(ctx, blocked_result)
        return None

    async def run_after(self, ctx: ToolHookContext, result: ToolResult) -> ToolResult:
        current = result
        for hook in self.after_hooks:
            current = await hook.after_tool(ctx, current)
        return current

    async def execute(
        self,
        ctx: ToolHookContext,
        invoker: Callable[[dict[str, Any]], Awaitable[str]],
    ) -> ToolResult:
        """Full before -> invoke -> after lifecycle for standard text-returning tools."""
        blocked_res = await self.run_before(ctx)
        if blocked_res is not None:
            return blocked_res

        t0 = time.monotonic()
        try:
            content = await invoker(ctx.args)
            dur_ms = round((time.monotonic() - t0) * 1000.0, 1)
            err = parse_tool_error(content, None)
            res = ToolResult(
                ok=err is None,
                tool=ctx.tool_name,
                domain=ctx.spec.domain,
                risk_level=ctx.spec.risk_level,
                trust_level=ctx.spec.trust_level,
                content=content,
                error=err,
                duration_ms=dur_ms,
            )
        except Exception as exc:
            dur_ms = round((time.monotonic() - t0) * 1000.0, 1)
            err_msg = str(exc)
            res = ToolResult(
                ok=False,
                tool=ctx.tool_name,
                domain=ctx.spec.domain,
                risk_level=ctx.spec.risk_level,
                trust_level=ctx.spec.trust_level,
                content=json.dumps({"error": err_msg}, ensure_ascii=False),
                error=err_msg,
                duration_ms=dur_ms,
            )
        return await self.run_after(ctx, res)


DEFAULT_TOOL_HOOK_PIPELINE = ToolHookPipeline()
