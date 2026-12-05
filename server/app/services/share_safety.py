"""AI-powered sensitive/privacy risk detection for conversation sharing."""

import json
import logging
import re
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Message, User
from app.services import llm_gateway, membership, model_registry, usage

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """你是一个严谨的数据隐私与信息安全审核助手。
用户即将把一段对话记录生成公开只读分享链接，请你检查待分享的消息内容中是否包含以下敏感或高风险信息：
1. 密钥、API Key、Token、密码、私钥、数据库连接串
2. 个人身份与隐私信息（身份证号、手机号、银行卡号、家庭住址、真实姓名+敏感属性、私人邮箱、健康/财务隐私）
3. 未脱敏的企业内部机密、内网地址、客户数据、未公开商业信息

请严格以 JSON 格式输出，不要输出任何额外解释或 Markdown 代码块之外的文本：
{
  "has_risk": true/false,
  "risk_level": "none" | "low" | "medium" | "high",
  "summary": "一句话总结检测结果",
  "findings": [
    {
      "category": "风险类别（如：密钥凭据 / 个人隐私 / 内部机密）",
      "severity": "low" | "medium" | "high",
      "excerpt": "脱敏后的风险片段（不超过60字）",
      "reason": "为什么存在风险",
      "message_id": "对应消息ID（若能定位）"
    }
  ]
}"""


def _build_check_prompt(messages: list[Message], include_reasoning: bool) -> str:
    lines: list[str] = []
    total_chars = 0
    max_chars = 24000
    for msg in messages:
        role_label = "用户" if msg.role == "user" else "助手"
        content = (msg.content or "").strip()
        if include_reasoning and isinstance(msg.tool_payload, dict):
            reasoning = (msg.tool_payload.get("reasoning") or "").strip()
            if reasoning:
                content = f"{content}\n[思考过程]: {reasoning[:1200]}"
        if not content:
            continue
        snippet = content[:4000]
        entry = f"[message_id={msg.id} role={role_label}]\n{snippet}\n"
        if total_chars + len(entry) > max_chars:
            break
        lines.append(entry)
        total_chars += len(entry)
    return "\n---\n".join(lines)


def _extract_json_block(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.S)
        if brace:
            text = brace.group(0)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


async def check_messages_sensitive(
    db: AsyncSession,
    user: User,
    messages: list[Message],
    *,
    include_reasoning: bool = False,
) -> dict[str, Any]:
    if not bool(getattr(user, "share_sensitive_check_enabled", False)):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "请先在设置中阅读计费说明并手动开启「分享敏感信息检测」开关",
        )

    await llm_gateway.preflight(db, user)

    rm = await model_registry.resolve_role_endpoint(db, "fast")
    if rm is None:
        rm = await model_registry.resolve_role_endpoint(db, "default")
    if rm is None or not rm.base_url or not rm.upstream_model:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "敏感信息检测模型尚未配置")

    prompt_text = _build_check_prompt(messages, include_reasoning=include_reasoning)
    if not prompt_text.strip():
        return {
            "has_risk": False,
            "risk_level": "none",
            "summary": "选中的消息内容为空，未发现敏感信息。",
            "findings": [],
            "billed_tokens": 0,
        }

    base = rm.base_url.strip().rstrip("/")
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if rm.api_key:
        headers["Authorization"] = f"Bearer {rm.api_key}"

    payload = {
        "model": rm.upstream_model,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": prompt_text},
        ],
        "stream": False,
        "temperature": 0.1,
        "max_tokens": 1024,
    }

    timeout = httpx.Timeout(30.0, connect=8.0)
    async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            logger.warning("Share sensitive check upstream error: %s", resp.status_code)
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                f"敏感信息检测模型请求失败（HTTP {resp.status_code}）",
            )
        data = resp.json()

    choices = data.get("choices") if isinstance(data, dict) else None
    msg_obj = choices[0].get("message") if choices and isinstance(choices[0], dict) else {}
    raw_content = (msg_obj or {}).get("content") or ""
    if isinstance(raw_content, list):
        raw_content = "".join(
            p.get("text", "") for p in raw_content if isinstance(p, dict)
        )

    usage_obj = data.get("usage") if isinstance(data, dict) else None
    total_tokens = 0
    if isinstance(usage_obj, dict):
        total_tokens = int(usage_obj.get("total_tokens") or 0)
        if total_tokens <= 0:
            total_tokens = int(usage_obj.get("prompt_tokens") or 0) + int(
                usage_obj.get("completion_tokens") or 0
            )
    if total_tokens <= 0:
        total_tokens = max(1, (len(prompt_text) + len(str(raw_content))) // 4)

    await usage.record_tokens(db, user.id, total_tokens)
    await membership.settle(
        db,
        user.id,
        total_tokens,
        multiplier=float(rm.credit_multiplier or 1.0),
        model_id=rm.id,
        model_slug=rm.slug,
    )

    parsed = _extract_json_block(str(raw_content))
    findings_raw = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
    findings: list[dict[str, Any]] = []
    for item in findings_raw[:15]:
        if not isinstance(item, dict):
            continue
        sev = str(item.get("severity") or "medium").lower()
        if sev not in ("low", "medium", "high"):
            sev = "medium"
        findings.append(
            {
                "category": str(item.get("category") or "潜在敏感信息")[:60],
                "severity": sev,
                "excerpt": str(item.get("excerpt") or "")[:120],
                "reason": str(item.get("reason") or "可能包含隐私或敏感信息")[:240],
                "message_id": str(item["message_id"]) if item.get("message_id") else None,
            }
        )

    has_risk = bool(parsed.get("has_risk")) or len(findings) > 0
    risk_level = str(parsed.get("risk_level") or ("medium" if has_risk else "none")).lower()
    if risk_level not in ("none", "low", "medium", "high"):
        risk_level = "medium" if has_risk else "none"
    if not has_risk:
        risk_level = "none"

    summary = str(parsed.get("summary") or "").strip()
    if not summary:
        summary = (
            f"检测到 {len(findings)} 处潜在敏感或隐私信息，请确认后再分享。"
            if has_risk
            else "未检测到明显的敏感或隐私风险。"
        )

    return {
        "has_risk": has_risk,
        "risk_level": risk_level,
        "summary": summary,
        "findings": findings,
        "billed_tokens": total_tokens,
    }
