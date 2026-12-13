"""Structured Output helper using LangChain `with_structured_output` with graceful JSON fallback."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Sequence, TypeVar

from langchain_core.messages import BaseMessage
from pydantic import BaseModel

logger = logging.getLogger("whitz.agent.structured_output")

T = TypeVar("T", bound=BaseModel)


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    if not raw_text:
        return None
    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(raw_text[start : end + 1])
    except (json.JSONDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


async def invoke_structured(
    llm: Any,
    messages: Sequence[BaseMessage],
    schema: type[T],
    *,
    timeout_seconds: float | None = None,
) -> tuple[T | None, bool]:
    """Invoke an LLM expecting a Pydantic `schema` output.

    1. First tries native LangChain `llm.with_structured_output(schema)`.
    2. If the provider or mock LLM does not support structured output (or raises an error),
       gracefully falls back to `llm.ainvoke(messages)` + JSON object extraction + Pydantic validation.

    Returns `(validated_model_or_none, used_native_structured_output)`.
    """

    async def _run(coro: Any) -> Any:
        if timeout_seconds is not None and timeout_seconds > 0:
            return await asyncio.wait_for(coro, timeout=timeout_seconds)
        return await coro

    # Path 1: Native LangChain structured output
    if hasattr(llm, "with_structured_output") and callable(getattr(llm, "with_structured_output")):
        try:
            structured_llm = llm.with_structured_output(schema)
            res = await _run(structured_llm.ainvoke(list(messages)))
            if isinstance(res, schema):
                return res, True
            if isinstance(res, dict):
                return schema.model_validate(res), True
            if isinstance(res, BaseModel):
                return schema.model_validate(res.model_dump()), True
        except asyncio.TimeoutError:
            raise
        except Exception as exc:
            logger.debug(
                "Native with_structured_output(%s) unavailable/failed (%s); falling back to JSON parsing",
                schema.__name__,
                exc,
            )

    # Path 2: Graceful JSON extraction + Pydantic schema validation fallback
    resp = await _run(llm.ainvoke(list(messages)))
    raw = resp.content if isinstance(getattr(resp, "content", None), str) else ""
    parsed = _extract_json_object(raw)
    if parsed is None:
        return None, False
    try:
        return schema.model_validate(parsed), False
    except Exception as exc:
        logger.debug("Fallback Pydantic validation for %s failed: %s", schema.__name__, exc)
        return None, False
