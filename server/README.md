# Whitz Server

多租户后端控制面（FastAPI + SQLAlchemy Async + PostgreSQL/pgvector + Redis）。

## 目录结构

- `app/main.py`：应用工厂、中间件、生命周期（调度器、RAG 任务、告警评估器）
- `app/api/routes/`：REST / SSE 路由（详见 [docs/api.md](../docs/api.md)）
- `app/services/`：业务服务（对话流、文件、COS、记忆、调度、会员、审计等）
- `app/core/`：配置、安全、限流、Redis、指标
- `app/db/`：ORM 模型与会话
- `tests/`：pytest 测试

## 本地开发

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

环境变量见 [docs/environment.md](../docs/environment.md)。

## 测试

```bash
.venv/Scripts/python -m pytest -q
```

测试连接 `localhost:5434` 的 PostgreSQL（`docker compose up -d postgres`），`conftest.py` 会自动创建 `whitz_test` 库；Redis 使用内存实现（`memory://`）。纯逻辑测试（如 `test_pure_audit_pricing_reactions.py`、`test_event_normalizer_unit.py`、`test_ratelimit_unit.py`）不访问数据库。详见 [docs/testing.md](../docs/testing.md)。

## 主动消息上线与回退

1. 先停旧版主动调度器，备份数据库。在 `server` 目录运行 `python -m alembic upgrade head`，确认迁移到 `0037`。旧版自定义频率和零限额将保留。
2. 建议所有 Server 实例先设 `PROACTIVE_SHADOW=true`。核对 `whitz_proactive_reviews_total` 的档位、状态和原因，确认对照组不触发后台模型调用。关闭对照模式时可先设 `PROACTIVE_ROLLOUT_PERCENT=5`，重启所有实例后再观察。
3. 监测 `whitz_proactive_model_calls_total` 的调用量和失败比例、过期租约、重复事件、停发后恢复和未确认通知。定时器只领取到期任务。普通评估按个人节奏、习惯时段、档位和近期跳过次数调整。首版日常保护值为至少相隔 45 分钟，滚动 24 小时最多 6 次。
4. 紧急暂停时关闭管理端全局主动消息开关。恢复前检查未过期任务，避免集中补发。保留 `0037` 的状态和去重键可支持排查和继续运行。回退应用时保持全局关闭，避免旧调度器绕过沉默状态。只有备份后且确认可以丢弃新增状态时，才运行 `python -m alembic downgrade 0036`。

日常判断复用模型管理后台的 `fast` 路由及现有回退规则。模型注册表为空时才读取环境配置。没有可用模型或输出无效时，日常消息跳过。模型只收到必要的主聊内容、SOUL 人设、允许使用的记忆及候选事项。订阅精选仅复用最近 24 小时内已拉取且仍启用的订阅标题。待跟进话题在指定时间后最多保留 48 小时，过期清理。外部通知仅在明确限流时重试，最多共 3 次，超时记为未确认。

自动化验证可运行 `python -m pytest -q tests/test_adaptive_proactive.py tests/test_proactive_moments.py`。测试使用独立的 PostgreSQL 测试库、模拟模型和通知渠道。
