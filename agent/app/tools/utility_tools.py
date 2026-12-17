"""Zero-OAuth, 2C4G-friendly built-in utility & public knowledge tools for Whitz Agent."""

from __future__ import annotations

import ast
import csv
import difflib
import io
import json
import math
import operator
import re
import statistics
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from langchain_core.tools import BaseTool, tool

from app.tools.builtin_tools import _is_public_url_async

# ---------------------------------------------------------------------------
# 1. Safe AST Math Calculator
# ---------------------------------------------------------------------------
_SAFE_BINOPS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_SAFE_UNARYOPS: dict[type, Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "ceil": math.ceil,
    "floor": math.floor,
    "factorial": lambda n: math.factorial(int(n)) if 0 <= int(n) <= 100 else (_ for _ in ()).throw(ValueError("factorial range 0..100")),
    "mean": statistics.mean,
    "median": statistics.median,
    "stdev": statistics.stdev,
    "pow": pow,
}
_SAFE_CONSTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def _eval_ast(node: ast.AST, depth: int = 0) -> Any:
    if depth > 24:
        raise ValueError("Expression too deeply nested")
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, depth + 1)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return _SAFE_CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
        return _SAFE_UNARYOPS[type(node.op)](_eval_ast(node.operand, depth + 1))
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        left = _eval_ast(node.left, depth + 1)
        right = _eval_ast(node.right, depth + 1)
        if isinstance(node.op, ast.Pow) and abs(float(right)) > 1000:
            raise ValueError("Exponent too large")
        return _SAFE_BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.List):
        return [_eval_ast(el, depth + 1) for el in node.elts[:200]]
    if isinstance(node, ast.Tuple):
        return tuple(_eval_ast(el, depth + 1) for el in node.elts[:200])
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_eval_ast(a, depth + 1) for a in node.args[:16]]
        return _SAFE_FUNCS[node.func.id](*args)
    raise ValueError(f"Unsupported syntax in math expression: {type(node).__name__}")


@tool
async def calculate_math(expression: str) -> str:
    """安全精确的数学与统计表达式计算器（零沙箱开销）。

    支持四则运算、幂运算、三角/对数函数（sqrt/log/sin/cos/exp/ceil/floor/factorial）以及统计函数（mean/median/stdev/sum/min/max）。
    示例：`mean([12, 18, 25, 30])`、`10000 * (1 + 0.045)**10`。
    """
    expr = (expression or "").strip()
    if not expr or len(expr) > 400:
        return json.dumps({"error": "表达式为空或长度超过 400 字符"}, ensure_ascii=False)
    try:
        tree = ast.parse(expr, mode="eval")
        val = _eval_ast(tree)
        return json.dumps({"expression": expr, "result": val}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"计算失败: {exc}"}, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 2. Datetime & Timezone Toolkit
# ---------------------------------------------------------------------------
@tool
async def datetime_toolkit(
    action: Literal["now", "convert", "diff", "add"],
    dt_str: str | None = None,
    dt_str_end: str | None = None,
    from_tz: str = "Asia/Shanghai",
    to_tz: str = "UTC",
    delta_days: int = 0,
    delta_hours: int = 0,
    delta_minutes: int = 0,
) -> str:
    """日期时间与时区工具箱：支持查看任意时区当前时间（now）、跨时区换算（convert）、计算两个日期差值与工作日（diff）、日期加减（add）。"""
    def _tz(name: str) -> Any:
        try:
            return ZoneInfo((name or "Asia/Shanghai").strip())
        except (ZoneInfoNotFoundError, ValueError):
            return timezone(timedelta(hours=8))

    try:
        if action == "now":
            tz = _tz(to_tz or from_tz)
            now = datetime.now(tz)
            return json.dumps(
                {
                    "iso": now.isoformat(),
                    "formatted": now.strftime("%Y-%m-%d %H:%M:%S %Z"),
                    "weekday": now.strftime("%A"),
                    "unix": int(now.timestamp()),
                },
                ensure_ascii=False,
            )

        if not dt_str:
            return json.dumps({"error": "请提供 dt_str（ISO 格式如 2026-12-20T09:00:00）"}, ensure_ascii=False)
        parsed = datetime.fromisoformat(dt_str.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_tz(from_tz))

        if action == "convert":
            converted = parsed.astimezone(_tz(to_tz))
            return json.dumps(
                {
                    "source": parsed.isoformat(),
                    "target": converted.isoformat(),
                    "formatted": converted.strftime("%Y-%m-%d %H:%M:%S %Z"),
                },
                ensure_ascii=False,
            )

        if action == "add":
            res = parsed + timedelta(days=delta_days, hours=delta_hours, minutes=delta_minutes)
            return json.dumps({"source": parsed.isoformat(), "result": res.isoformat()}, ensure_ascii=False)

        if action == "diff":
            if not dt_str_end:
                return json.dumps({"error": "diff 操作需要提供 dt_str_end"}, ensure_ascii=False)
            end_dt = datetime.fromisoformat(dt_str_end.strip().replace("Z", "+00:00"))
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=_tz(from_tz))
            delta = end_dt - parsed
            total_sec = delta.total_seconds()
            # Count business days (Mon-Fri)
            start_d, end_d = sorted([parsed.date(), end_dt.date()])
            bdays = 0
            if (end_d - start_d).days <= 3660:
                cur = start_d
                while cur < end_d:
                    if cur.weekday() < 5:
                        bdays += 1
                    cur += timedelta(days=1)
            return json.dumps(
                {
                    "days": delta.days,
                    "total_hours": round(total_sec / 3600.0, 2),
                    "total_minutes": round(total_sec / 60.0, 2),
                    "business_days": bdays,
                },
                ensure_ascii=False,
            )
        return json.dumps({"error": f"不支持的 action: {action}"}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"日期处理失败: {exc}"}, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 3. Unit Converter
# ---------------------------------------------------------------------------
_UNIT_FACTORS: dict[str, tuple[str, float]] = {
    # length -> meter
    "mm": ("length", 0.001), "cm": ("length", 0.01), "m": ("length", 1.0), "km": ("length", 1000.0),
    "in": ("length", 0.0254), "ft": ("length", 0.3048), "yd": ("length", 0.9144), "mi": ("length", 1609.344),
    # weight -> gram
    "mg": ("mass", 0.001), "g": ("mass", 1.0), "kg": ("mass", 1000.0), "t": ("mass", 1_000_000.0),
    "oz": ("mass", 28.349523125), "lb": ("mass", 453.59237),
    # data -> byte
    "b": ("data", 1.0), "kb": ("data", 1024.0), "mb": ("data", 1024.0**2),
    "gb": ("data", 1024.0**3), "tb": ("data", 1024.0**4),
    # time -> second
    "ms": ("time", 0.001), "s": ("time", 1.0), "min": ("time", 60.0), "h": ("time", 3600.0), "d": ("time", 86400.0),
}


@tool
async def unit_convert(value: float, from_unit: str, to_unit: str) -> str:
    """常用物理与工程单位换算（长度 mm/cm/m/km/in/ft/mi、重量 mg/g/kg/t/oz/lb、温度 c/f/k、存储 b/kb/mb/gb/tb、时间 ms/s/min/h/d）。"""
    fu = (from_unit or "").strip().lower()
    tu = (to_unit or "").strip().lower()
    if fu in ("c", "f", "k") and tu in ("c", "f", "k"):
        c_val = value if fu == "c" else ((value - 32.0) * 5.0 / 9.0 if fu == "f" else value - 273.15)
        out = c_val if tu == "c" else (c_val * 9.0 / 5.0 + 32.0 if tu == "f" else c_val + 273.15)
        return json.dumps({"value": value, "from": fu, "to": tu, "result": round(out, 6)}, ensure_ascii=False)
    if fu not in _UNIT_FACTORS or tu not in _UNIT_FACTORS:
        return json.dumps({"error": f"不支持的单位换算: {from_unit} -> {to_unit}"}, ensure_ascii=False)
    cat_f, fac_f = _UNIT_FACTORS[fu]
    cat_t, fac_t = _UNIT_FACTORS[tu]
    if cat_f != cat_t:
        return json.dumps({"error": f"单位维度不匹配: {cat_f} vs {cat_t}"}, ensure_ascii=False)
    res = value * fac_f / fac_t
    return json.dumps({"value": value, "from": fu, "to": tu, "result": round(res, 8)}, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 4. Structured Data & Text Utilities
# ---------------------------------------------------------------------------
@tool
async def json_query(json_text: str, path: str = "") -> str:
    """对 JSON 字符串执行轻量点号路径提取（如 `data.items.0.name` 或 `users.*.email`）。"""
    try:
        obj = json.loads(json_text)
    except Exception as exc:
        return json.dumps({"error": f"JSON 解析失败: {exc}"}, ensure_ascii=False)
    if not path.strip():
        return json.dumps({"type": type(obj).__name__, "result": obj}, ensure_ascii=False)[:12000]

    def _walk(cur: Any, parts: list[str]) -> Any:
        if not parts:
            return cur
        head, *rest = parts
        if head == "*" and isinstance(cur, list):
            return [_walk(item, rest) for item in cur[:200]]
        if isinstance(cur, dict) and head in cur:
            return _walk(cur[head], rest)
        if isinstance(cur, list) and head.lstrip("-").isdigit():
            idx = int(head)
            if -len(cur) <= idx < len(cur):
                return _walk(cur[idx], rest)
        return None

    res = _walk(obj, [p for p in path.strip().split(".") if p])
    return json.dumps({"path": path, "result": res}, ensure_ascii=False)[:12000]


@tool
async def csv_analyze(csv_text: str, group_by: str | None = None, metric_column: str | None = None) -> str:
    """纯 Python 轻量 CSV 统计分析（无需启动沙箱）：返回行列数、各列数值均值/最小/最大/缺失数，以及可选分组聚合。"""
    try:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        rows = [r for _, r in zip(range(5000), reader)]
        cols = list(reader.fieldnames or [])
        if not cols:
            return json.dumps({"error": "CSV 未检测到表头"}, ensure_ascii=False)
        col_stats: dict[str, Any] = {}
        for col in cols[:30]:
            nums: list[float] = []
            non_empty = 0
            for r in rows:
                v = (r.get(col) or "").strip()
                if v != "":
                    non_empty += 1
                    try:
                        nums.append(float(v.replace(",", "")))
                    except ValueError:
                        pass
            stat: dict[str, Any] = {"non_empty": non_empty, "missing": len(rows) - non_empty}
            if nums and len(nums) >= max(1, non_empty // 2):
                stat.update(
                    {
                        "numeric_count": len(nums),
                        "min": min(nums),
                        "max": max(nums),
                        "mean": round(statistics.mean(nums), 4),
                        "sum": round(sum(nums), 4),
                    }
                )
            col_stats[col] = stat
        out: dict[str, Any] = {"row_count": len(rows), "columns": cols, "stats": col_stats}
        if group_by and group_by in cols:
            groups: dict[str, list[float]] = {}
            counts: dict[str, int] = {}
            for r in rows:
                k = (r.get(group_by) or "(空)").strip()
                counts[k] = counts.get(k, 0) + 1
                if metric_column and metric_column in cols:
                    try:
                        groups.setdefault(k, []).append(float((r.get(metric_column) or "").replace(",", "")))
                    except ValueError:
                        pass
            out["groups"] = {
                k: {
                    "count": counts[k],
                    **(
                        {"sum": round(sum(groups[k]), 4), "mean": round(statistics.mean(groups[k]), 4)}
                        if groups.get(k)
                        else {}
                    ),
                }
                for k in list(counts.keys())[:50]
            }
        return json.dumps(out, ensure_ascii=False)[:12000]
    except Exception as exc:
        return json.dumps({"error": f"CSV 分析失败: {exc}"}, ensure_ascii=False)


@tool
async def text_diff(old_text: str, new_text: str, context_lines: int = 3) -> str:
    """比较两段文本并生成标准 Unified Diff 与增删行统计。"""
    old_lines = (old_text or "").splitlines()
    new_lines = (new_text or "").splitlines()
    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile="before",
            tofile="after",
            lineterm="",
            n=max(0, min(context_lines, 10)),
        )
    )
    added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))
    return json.dumps(
        {"added_lines": added, "removed_lines": removed, "diff": "\n".join(diff_lines)[:12000]},
        ensure_ascii=False,
    )


@tool
async def regex_extract(pattern: str, text: str, max_matches: int = 50) -> str:
    """使用正则表达式从文本中提取匹配项（带长度保护）。"""
    if len(pattern) > 200 or len(text) > 100_000:
        return json.dumps({"error": "正则或文本长度超出安全限制"}, ensure_ascii=False)
    try:
        rx = re.compile(pattern)
        matches = []
        for idx, m in enumerate(rx.finditer(text)):
            if idx >= max(1, min(max_matches, 200)):
                break
            matches.append({"match": m.group(0), "groups": list(m.groups()), "span": [m.start(), m.end()]})
        return json.dumps({"count": len(matches), "matches": matches}, ensure_ascii=False)
    except re.error as exc:
        return json.dumps({"error": f"正则语法错误: {exc}"}, ensure_ascii=False)


@tool
async def mermaid_validate(diagram: str) -> str:
    """对 Mermaid 图表代码进行轻量语法预检（检查头部声明、括号配对与常见语法错误）。"""
    src = (diagram or "").strip()
    if not src:
        return json.dumps({"valid": False, "errors": ["图表代码为空"]}, ensure_ascii=False)
    first_line = src.splitlines()[0].strip()
    valid_starts = (
        "flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram",
        "erDiagram", "gantt", "pie", "mindmap", "timeline", "xychart-beta", "gitGraph",
    )
    errors: list[str] = []
    if not any(first_line.startswith(s) for s in valid_starts):
        errors.append(f"首行 `{first_line[:40]}` 不是受支持的 Mermaid 图表类型")
    if src.count("{") != src.count("}"):
        errors.append("花括号 `{` 与 `}` 数量不匹配")
    if src.count("[") != src.count("]"):
        errors.append("方括号 `[` 与 `]` 数量不匹配")
    return json.dumps({"valid": len(errors) == 0, "errors": errors, "diagram_type": first_line.split()[0]}, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 5. Public Zero-OAuth External Knowledge Tools (all untrusted_external!)
# ---------------------------------------------------------------------------
@tool
async def weather_forecast(city: str, days: int = 3) -> str:
    """查询全球任意城市的实时天气与未来 1~7 天预报（基于 Open-Meteo 免费公开接口，无需 API Key）。"""
    q = (city or "").strip()
    if not q:
        return json.dumps({"error": "请提供城市名称"}, ensure_ascii=False)
    days = max(1, min(int(days or 3), 7))
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=4.0), trust_env=False) as hc:
            geo = await hc.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": q, "count": 1, "language": "zh", "format": "json"},
            )
            geo.raise_for_status()
            results = (geo.json() or {}).get("results") or []
            if not results:
                return json.dumps({"error": f"未找到城市：{q}"}, ensure_ascii=False)
            loc = results[0]
            lat, lon = loc["latitude"], loc["longitude"]
            wx = await hc.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                    "forecast_days": days,
                    "timezone": "auto",
                },
            )
            wx.raise_for_status()
            data = wx.json()
            return json.dumps(
                {
                    "location": f"{loc.get('name', q)}, {loc.get('country', '')}".strip(", "),
                    "timezone": data.get("timezone"),
                    "current": data.get("current"),
                    "daily": data.get("daily"),
                },
                ensure_ascii=False,
            )
    except Exception as exc:
        return json.dumps({"error": f"天气查询失败: {exc}"}, ensure_ascii=False)


@tool
async def wikipedia_search(query: str, lang: Literal["zh", "en"] = "zh", limit: int = 3) -> str:
    """检索中文或英文维基百科词条并返回摘要与链接（免 OAuth）。"""
    q = (query or "").strip()
    if not q:
        return json.dumps({"error": "请提供查询关键词"}, ensure_ascii=False)
    limit = max(1, min(int(limit or 3), 5))
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(12.0, connect=4.0),
            headers={"User-Agent": "WhitzPersonalAgent/1.0"},
            trust_env=False,
        ) as hc:
            resp = await hc.get(
                f"https://{lang}.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": q,
                    "srlimit": limit,
                    "format": "json",
                    "utf8": 1,
                },
            )
            resp.raise_for_status()
            hits = ((resp.json() or {}).get("query") or {}).get("search") or []
            items = []
            for h in hits[:limit]:
                title = str(h.get("title") or "")
                snippet = re.sub(r"<[^>]+>", "", str(h.get("snippet") or ""))
                items.append(
                    {
                        "title": title,
                        "snippet": snippet,
                        "url": f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                    }
                )
            return json.dumps({"query": q, "lang": lang, "results": items}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"维基百科检索失败: {exc}"}, ensure_ascii=False)


@tool
async def arxiv_search(query: str, max_results: int = 5) -> str:
    """检索 arXiv 学术论文并返回标题、作者、发布日期、摘要与 PDF 链接（免 OAuth）。"""
    q = (query or "").strip()
    if not q:
        return json.dumps({"error": "请提供论文检索关键词"}, ensure_ascii=False)
    max_results = max(1, min(int(max_results or 5), 10))
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0), trust_env=False) as hc:
            resp = await hc.get(
                "https://export.arxiv.org/api/query",
                params={"search_query": f"all:{q}", "start": 0, "max_results": max_results},
            )
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            papers = []
            for entry in root.findall("atom:entry", ns):
                title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
                summary = " ".join((entry.findtext("atom:summary", "", ns) or "").split())[:600]
                published = (entry.findtext("atom:published", "", ns) or "")[:10]
                link = (entry.findtext("atom:id", "", ns) or "").strip()
                authors = [
                    (a.findtext("atom:name", "", ns) or "").strip()
                    for a in entry.findall("atom:author", ns)[:5]
                ]
                papers.append(
                    {"title": title, "authors": authors, "published": published, "url": link, "summary": summary}
                )
            return json.dumps({"query": q, "count": len(papers), "papers": papers}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"arXiv 检索失败: {exc}"}, ensure_ascii=False)


@tool
async def rss_read(url: str, limit: int = 8) -> str:
    """读取任意公开 RSS/Atom 订阅源的最新文章列表（带 SSRF 防护，免 OAuth）。"""
    cleaned = (url or "").strip()
    if not await _is_public_url_async(cleaned):
        return json.dumps({"error": "URL 非法或指向非公网地址，已阻止"}, ensure_ascii=False)
    limit = max(1, min(int(limit or 8), 20))
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(15.0, connect=5.0),
            follow_redirects=True,
            headers={"User-Agent": "WhitzPersonalAgent/1.0"},
            trust_env=False,
        ) as hc:
            resp = await hc.get(cleaned)
            resp.raise_for_status()
            root = ET.fromstring(resp.text[:500_000])
            items: list[dict[str, str]] = []
            # RSS 2.0
            for item in root.findall(".//item")[:limit]:
                items.append(
                    {
                        "title": (item.findtext("title") or "").strip(),
                        "link": (item.findtext("link") or "").strip(),
                        "published": (item.findtext("pubDate") or "").strip(),
                        "summary": re.sub(r"<[^>]+>", " ", (item.findtext("description") or ""))[:400].strip(),
                    }
                )
            # Atom fallback
            if not items:
                ns = {"atom": "http://www.w3.org/2005/Atom"}
                for entry in root.findall(".//atom:entry", ns)[:limit]:
                    link_el = entry.find("atom:link", ns)
                    href = link_el.attrib.get("href", "") if link_el is not None else ""
                    items.append(
                        {
                            "title": (entry.findtext("atom:title", "", ns) or "").strip(),
                            "link": href,
                            "published": (entry.findtext("atom:updated", "", ns) or "").strip(),
                            "summary": re.sub(
                                r"<[^>]+>", " ", (entry.findtext("atom:summary", "", ns) or "")
                            )[:400].strip(),
                        }
                    )
            return json.dumps({"url": cleaned, "count": len(items), "items": items}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"RSS 读取失败: {exc}"}, ensure_ascii=False)


@tool
async def github_public_inspect(
    repo: str,
    section: Literal["overview", "releases", "issues"] = "overview",
) -> str:
    """查询公开 GitHub 仓库信息（如 `owner/repo`）：支持仓库概览（overview）、最新 Release（releases）与近期 Issue（issues），免 OAuth。"""
    cleaned = (repo or "").strip().strip("/")
    if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", cleaned):
        return json.dumps({"error": "repo 格式需为 owner/name"}, ensure_ascii=False)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "WhitzPersonalAgent/1.0"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=4.0), headers=headers, trust_env=False) as hc:
            if section == "overview":
                r = await hc.get(f"https://api.github.com/repos/{cleaned}")
                r.raise_for_status()
                d = r.json()
                return json.dumps(
                    {
                        "repo": d.get("full_name"),
                        "description": d.get("description"),
                        "stars": d.get("stargazers_count"),
                        "forks": d.get("forks_count"),
                        "open_issues": d.get("open_issues_count"),
                        "language": d.get("language"),
                        "default_branch": d.get("default_branch"),
                        "updated_at": d.get("updated_at"),
                        "url": d.get("html_url"),
                    },
                    ensure_ascii=False,
                )
            if section == "releases":
                r = await hc.get(f"https://api.github.com/repos/{cleaned}/releases", params={"per_page": 5})
                r.raise_for_status()
                rels = [
                    {
                        "tag": x.get("tag_name"),
                        "name": x.get("name"),
                        "published_at": x.get("published_at"),
                        "body": str(x.get("body") or "")[:500],
                        "url": x.get("html_url"),
                    }
                    for x in (r.json() or [])[:5]
                ]
                return json.dumps({"repo": cleaned, "releases": rels}, ensure_ascii=False)
            r = await hc.get(
                f"https://api.github.com/repos/{cleaned}/issues",
                params={"state": "open", "per_page": 8},
            )
            r.raise_for_status()
            issues = [
                {
                    "number": x.get("number"),
                    "title": x.get("title"),
                    "labels": [lb.get("name") for lb in (x.get("labels") or []) if isinstance(lb, dict)],
                    "updated_at": x.get("updated_at"),
                    "url": x.get("html_url"),
                }
                for x in (r.json() or [])[:8]
            ]
            return json.dumps({"repo": cleaned, "issues": issues}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": f"GitHub 查询失败: {exc}"}, ensure_ascii=False)


def get_utility_tools() -> list[BaseTool]:
    return [
        calculate_math,
        datetime_toolkit,
        unit_convert,
        json_query,
        csv_analyze,
        text_diff,
        regex_extract,
        mermaid_validate,
        weather_forecast,
        wikipedia_search,
        arxiv_search,
        rss_read,
        github_public_inspect,
    ]
