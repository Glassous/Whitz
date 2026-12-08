# Whitz Agent

基于 LangGraph 的独立多智能体运行时（**原生 Agent Harness**）与统一离线评测框架（**Unified Eval Harness**），包含 Control API 与 ARQ Worker。

## 原生 Agent Harness 架构

```mermaid
flowchart LR
    CL["context_loader<br/>KV 前缀缓存 & 上下文装载"] --> RP["rag_prefetch<br/>多源混合 RAG 预召回"]
    RP --> AG["agent<br/>ModelRouter 分层路由 & 自主决策"]
    AG --> TL["tools<br/>沙箱执行 & Internal MCP"]
    AG --> HITL["hitl_gate<br/>Checkpoint 中断 & 人工审批"]
    AG --> SUB["subagent<br/>Researcher / Coder / Reviewer"]
    TL --> AG
    HITL --> TL
    SUB --> AG
    AG --> MEM["memory_extractor<br/>长期记忆沉淀"]
```

核心 Harness 能力：
- **上下文工程与缓存**：`app/cache/kv_prefix.py` 维护静态前缀 KV 缓存与 `ContextSnapshot`，`app/cache/semantic_cache.py` 提供多租户语义缓存。
- **多源混合 RAG**：`app/rag/` 结合 `shared/whitz_rag` 实现查询改写、向量 + 词法 RRF 融合、MMR 去重与引用溯源。
- **多层安全护栏**：`app/guardrails/` 提供输入攻击拦截、工具安全校验与 PII 脱敏。
- **沙箱与 HITL 恢复**：`app/tools/sandbox.py`（Docker / E2B）配合 `langgraph-checkpoint-postgres` 实现高危工具调用中断与人工审批恢复。

## 目录结构

- `app/api.py`：Control API（`/v1/runs` 等，`X-Agent-Token` 鉴权）
- `app/worker.py`：ARQ Worker
- `app/runner.py`：运行编排
- `app/graph/`：状态图构建、子图、拓扑
- `app/cache/`：KV 前缀缓存与多租户语义缓存
- `app/guardrails/`：输入/工具安全护栏与 PII 检测
- `app/tools/`：内置工具、MCP 客户端、代码沙箱（docker / e2b）
- `app/rag/`：混合检索、查询改写、引用
- `app/memory/`：长期记忆存储
- `evals/harness/`：统一评测框架（`rag` / `guardrails` / `cache` / `agent_core` / `live_judge`）
- `evals/baselines/offline_baseline.json`：CI 回归门禁基线快照
- `evals/reports/latest.md`：最新离线评测报告（96/96，100.00%）
- `tests/`：pytest 单元测试

## 本地开发

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"
```

通过 `AGENT_ROLE=api|worker` 选择运行角色，参见 `docker-compose.yml`。

## 测试与 Eval Harness 回归门禁

```bash
# 单元测试
.venv/Scripts/python -m pytest -q

# 统一 Eval Harness 离线评测与回归门禁（与 CI 一致）
.venv/Scripts/python -m evals.harness --suites rag,guardrails,cache,agent_core --baseline evals/baselines/offline_baseline.json --fail-on-regression
```
