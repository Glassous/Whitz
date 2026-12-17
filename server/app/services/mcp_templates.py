"""Curated zero-OAuth remote MCP templates and Claude/Cursor mcpServers JSON importer."""

from __future__ import annotations

import json
from typing import Any

MCP_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "context7",
        "name": "Context7 实时开发文档",
        "slug": "context7",
        "category": "开发效率",
        "description": "实时查询主流开源库（React/Vue/FastAPI/Next.js 等）最新官方文档与代码示例，免 OAuth。",
        "transport": "streamable_http",
        "url": "https://mcp.context7.com/mcp",
        "auth_type": "none",
        "credential_label": "无需密钥（可直接一键接入）",
        "docs_hint": "公开免费接入；如需更高配额可在请求头填 CONTEXT7_API_KEY。",
    },
    {
        "id": "deepwiki",
        "name": "DeepWiki 开源仓库解析",
        "slug": "deepwiki",
        "category": "开发效率",
        "description": "免鉴权深度阅读任意公开 GitHub 仓库的架构文档与问答。",
        "transport": "streamable_http",
        "url": "https://mcp.deepwiki.com/mcp",
        "auth_type": "none",
        "credential_label": "无需密钥（可直接一键接入）",
        "docs_hint": "直接接入即可查询公开 GitHub 项目。",
    },
    {
        "id": "tavily",
        "name": "Tavily AI 深度搜索",
        "slug": "tavily",
        "category": "信息检索",
        "description": "高质量海外/英文实时网页搜索与正文提取 MCP 服务。",
        "transport": "streamable_http",
        "url": "https://mcp.tavily.com/mcp/",
        "auth_type": "bearer",
        "credential_label": "Tavily API Key（tvly-...）",
        "docs_hint": "前往 app.tavily.com 复制 API Key 填入即可，无需 OAuth。",
    },
    {
        "id": "exa",
        "name": "Exa 语义搜索",
        "slug": "exa",
        "category": "信息检索",
        "description": "面向论文、技术文章与公司调研的神经语义搜索引擎。",
        "transport": "streamable_http",
        "url": "https://mcp.exa.ai/mcp",
        "auth_type": "headers",
        "header_key": "x-api-key",
        "credential_label": "Exa API Key",
        "docs_hint": "在 dashboard.exa.ai 获取 API Key 填入请求头 x-api-key。",
    },
    {
        "id": "github-pat",
        "name": "GitHub（PAT 令牌版）",
        "slug": "github",
        "category": "代码与协作",
        "description": "使用 Personal Access Token 读写 GitHub 仓库、Issue、PR 与代码搜索（免 OAuth）。",
        "transport": "streamable_http",
        "url": "https://api.githubcopilot.com/mcp/",
        "auth_type": "bearer",
        "credential_label": "GitHub Personal Access Token（ghp_... / github_pat_...）",
        "docs_hint": "在 GitHub Settings -> Developer settings -> Personal access tokens 生成细粒度 PAT。",
    },
    {
        "id": "amap",
        "name": "高德地图 MCP（出行/POI/天气）",
        "slug": "amap",
        "category": "生活与出行",
        "description": "国内路线规划、周边 POI 检索、地理编码与天气查询。",
        "transport": "sse",
        "url": "https://mcp.amap.com/sse?key=YOUR_AMAP_KEY",
        "auth_type": "none",
        "credential_label": "将 URL 中的 YOUR_AMAP_KEY 替换为高德 Web 服务 Key",
        "docs_hint": "在高德开放平台控制台创建 Web 服务 Key 后替换到 URL 中即可。",
    },
    {
        "id": "notion-token",
        "name": "Notion（自建/托管远程 MCP）",
        "slug": "notion",
        "category": "个人知识库",
        "description": "通过 Notion Internal Integration Token 读写个人页面与数据库（免 OAuth）。",
        "transport": "streamable_http",
        "url": "https://mcp.notion.com/mcp",
        "auth_type": "bearer",
        "credential_label": "Notion Integration Token（ntn_... / secret_...）",
        "docs_hint": "在 notion.so/my-integrations 创建 Internal Integration 并授权给对应页面。",
    },
]


def parse_mcp_json_snippet(raw_json: str) -> list[dict[str, Any]]:
    """Parse Claude Desktop / Cursor / Windsurf style `mcpServers` JSON into Whitz server dicts."""
    text = (raw_json or "").strip()
    if not text:
        raise ValueError("JSON 配置不能为空")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("顶层必须是 JSON 对象")

    servers_map = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else data
    if not isinstance(servers_map, dict) or not servers_map:
        raise ValueError("未找到有效的 mcpServers 配置项")

    parsed: list[dict[str, Any]] = []
    for key, cfg in servers_map.items():
        if not isinstance(cfg, dict):
            continue
        url = str(cfg.get("url") or cfg.get("serverUrl") or cfg.get("endpoint") or "").strip()
        if not url:
            if cfg.get("command"):
                raise ValueError(
                    f"服务 `{key}` 是本地 stdio 命令模式（command={cfg.get('command')}），云端服务器仅支持远程 HTTP/SSE URL。"
                )
            raise ValueError(f"服务 `{key}` 缺少 url 字段")

        raw_type = str(cfg.get("type") or cfg.get("transport") or "").strip().lower()
        if raw_type == "sse" or "/sse" in url.lower():
            transport = "sse"
        else:
            transport = "streamable_http"

        raw_headers = cfg.get("headers") if isinstance(cfg.get("headers"), dict) else {}
        headers = {str(k).strip(): str(v).strip() for k, v in raw_headers.items() if str(k).strip() and str(v).strip()}
        auth_type = "none"
        token: str | None = None
        auth_val = None
        for hk in list(headers.keys()):
            if hk.lower() == "authorization":
                auth_val = headers.pop(hk)
                break
        if auth_val and auth_val.lower().startswith("bearer "):
            auth_type = "bearer"
            token = auth_val[7:].strip()
        elif auth_val:
            headers["Authorization"] = auth_val
            auth_type = "headers"
        elif headers:
            auth_type = "headers"

        parsed.append(
            {
                "name": str(cfg.get("name") or key).strip()[:80] or "自定义 MCP",
                "slug": str(key).strip().lower()[:32],
                "description": str(cfg.get("description") or "").strip()[:300],
                "transport": transport,
                "url": url,
                "auth_type": auth_type,
                "token": token,
                "headers": headers or None,
            }
        )
    if not parsed:
        raise ValueError("未解析出任何可用的远程 MCP 服务")
    return parsed
