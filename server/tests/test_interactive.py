import asyncio
import uuid

import pytest

from app.api.routes import chat as chat_routes
from app.db.models import Conversation, InteractiveAction, Message
from app.services import chat_stream, interactive_queue, run_supervisor
from app.services.interactive import INSTRUCTIONS, Card, cards, render_request, summary
from tests.conftest import auth_header
from tests.test_run_supervisor_and_sync import _issue_ticket_headers

EXAMPLE = "这里是试算结果。\n" + INSTRUCTIONS[INSTRUCTIONS.index("```whitz-ui"):].split("\n只用")[0]
VALUES = {"n": 12, "plan": "B"}


def test_stream_blocks_and_fallback():
    assert list(cards(EXAMPLE[:-1])) == []
    card = list(cards(EXAMPLE + "\n后续文字"))[0][1]
    assert "340元" in render_request(card, VALUES)
    assert len(list(cards(EXAMPLE + "\n" + EXAMPLE))) == 1
    assert list(cards(EXAMPLE.replace('"rate":30', '"script":"x"'))) == []
    assert list(cards(EXAMPLE.replace('"from":"n"', '"from":"bad"'))) == []
    assert "whitz-ui" not in summary(EXAMPLE)
    assert "budget" not in summary(EXAMPLE[:-1])
    assert summary("正常 Markdown") == "正常 Markdown"


@pytest.mark.parametrize("bad", [{"n": 100}, {"n": True}, {"n": 1.1}, {"plan": "C"}, {"extra": "x"}])
def test_untrusted_values(bad):
    with pytest.raises(ValueError):
        render_request(next(cards(EXAMPLE))[1], VALUES | bad)


def test_all_controls():
    spec = Card.model_validate({
        "id": "demo", "v": 1, "title": "对比", "action": "继续",
        "blocks": [
            {"type": "multi", "label": "类别", "key": "m", "options": ["A", "B"]},
            {"type": "steps", "key": "s", "label": "步骤", "options": ["开始"], "details": ["检查"]},
            {"type": "chart", "style": "line", "label": "周报", "labels": ["本周"], "values": [12]},
            {"type": "diff", "label": "版本", "before": "甲", "after": "乙"},
            {"type": "text", "label": "补充", "key": "t"},
        ]})
    params = {"m": ["B"], "s": "开始", "#2": 0, "#3": "after", "t": "示例"}
    text = render_request(spec, params)
    assert all(x in text for x in ["本周", "乙", "检查", "示例"])
    for override in ({"m": ["B", "B"]}, {"#2": -1}, {"#3": "other"}):
        with pytest.raises(ValueError):
            render_request(spec, params | override)


def test_filter_only_accepts_visible_points():
    spec = Card.model_validate({
        "v": 1, "id": "c", "title": "月费", "action": "分析",
        "blocks": [
            {"type": "multi", "key": "cities", "label": "地区", "options": ["甲", "乙"]},
            {"type": "chart", "label": "费用", "labels": ["甲", "乙"], "values": [2, 3], "filter": "cities"},
        ],
    })
    assert "甲" not in render_request(spec, {"cities": ["乙"], "#1": 1})
    with pytest.raises(ValueError):
        render_request(spec, {"cities": ["乙"], "#1": 0})


@pytest.mark.parametrize("terminal", ["completed", "failed", "cancelled"])
async def test_submit_cancel_and_advance(terminal, register, client, db, monkeypatch):
    reg = await register()
    token = reg["access_token"]
    headers = auth_header(token)
    cid = (await client.post("/api/conversations", json={"title": "交互测试"}, headers=headers)).json()["id"]
    conv = await db.get(Conversation, uuid.UUID(cid))
    conv.active_run_id = "prior"
    msg = Message(conversation_id=conv.id, role="assistant", content=EXAMPLE, status="streaming")
    db.add(msg)
    await db.commit()
    url = f"/api/conversations/{cid}/ui/{msg.id}"
    item = (await client.get(url, headers=headers)).json()[0]
    payload = {"revision": item["revision"], "request_id": str(uuid.uuid4()), "values": VALUES}

    async def post(data, path=url, ticket="send"):
        return await client.post(path, json=data, headers=await _issue_ticket_headers(client, token, cid, ticket))

    assert (await post(payload | {"values": {}})).status_code == 422
    for _ in range(2):
        response = await post(payload)
        assert response.status_code == 200, response.text
        assert response.json()[0]["submission"]["status"] == "queued"
    assert (await post(payload | {"request_id": str(uuid.uuid4())})).status_code == 409
    await interactive_queue.tick()
    assert (await post({}, url + "/" + payload["request_id"] + "/cancel", "stop")).json()[0]["submission"] is None
    assert (await post(payload)).status_code == 409
    assert (await client.get(url, headers=headers)).json()[0]["submission"] is None
    payload["request_id"] = str(uuid.uuid4())
    assert (await post(payload)).status_code == 200
    if terminal == "cancelled":
        class StoppingAgent:
            def __init__(self, *args):
                pass

            async def cancel_run(self, run_id):
                return {"status": "cancelling", "run_id": run_id}

            async def aclose(self):
                pass

        monkeypatch.setattr(chat_routes, "AgentClient", StoppingAgent)
        stop = f"/api/conversations/{cid}/stop?run_id="
        assert (await post({}, stop + "older-run", "stop")).status_code == 409
        assert (await post({}, stop + "prior", "stop")).json()["status"] == "cancelling"
        await interactive_queue.tick()
        await db.refresh(conv)
        assert conv.active_run_id == "prior"
    if terminal == "failed":
        # Simulate a process restart between the durable claim and creating the reply.
        action = await db.get(InteractiveAction, uuid.UUID(payload["request_id"]))
        action.status = "starting"
    msg.status = terminal
    conv.active_run_id = None
    await db.commit()
    recorded = []
    release = asyncio.Event()

    class Agent:
        def __init__(self, *args):
            pass

        async def create_run(self, **kwargs):
            recorded.append(kwargs)
            return {"run_id": "ui-test"}

        async def stream_events_with_id(self, *args, **kwargs):
            await release.wait()
            yield "run.completed", {"output": "预算已生成"}, "1-0"

        async def aclose(self):
            pass

    monkeypatch.setattr(chat_stream, "AgentClient", Agent)
    await asyncio.gather(interactive_queue.tick(), interactive_queue.tick())
    action = await db.get(InteractiveAction, uuid.UUID(payload["request_id"]), populate_existing=True)
    assert action.status == "sent", action.status
    sup = run_supervisor.get_supervisor("ui-test")
    release.set()
    await asyncio.wait_for(sup.task, timeout=12)
    await interactive_queue.tick()
    assert len(recorded) == 1
    assert "340元" in recorded[0]["input_text"]
    assert "whitz-ui" in recorded[0]["instructions"]
    assert ("上一轮" in recorded[0]["input_text"]) == (terminal != "completed")
    saved = (await client.get(url, headers=headers)).json()[0]["submission"]
    assert saved["values"] == VALUES and saved["status"] == "completed"


async def test_ui_visibility_and_final_fence(register, client, db):
    from app.api.routes.shares import _sanitize_snapshot_messages

    owner = auth_header((await register())["access_token"])
    outsider = auth_header((await register(email="second@test.local"))["access_token"])
    cid = (await client.post("/api/conversations", json={"title": "流式组件"}, headers=owner)).json()["id"]
    conv = await db.get(Conversation, uuid.UUID(cid))
    msg = Message(conversation_id=conv.id, role="assistant", content="", status="streaming")
    db.add(msg)
    await db.commit()
    pipeline = chat_stream.ChatPipeline(db, None, conv, msg, "run-ui")
    url = f"/api/conversations/{cid}/ui/{msg.id}"
    for chunk in (EXAMPLE[:-2], "`", "`"):
        async for _ in pipeline.handle("message.delta", {"text": chunk}):
            items = (await client.get(url, headers=owner)).json()
            assert len(items) == (1 if "".join(pipeline.buffer) == EXAMPLE else 0)
    assert (await client.get(url, headers=outsider)).status_code == 404
    shared = _sanitize_snapshot_messages([msg], include_reasoning=False)[0]["content"]
    assert "试算结果" in shared and "whitz-ui" not in shared
