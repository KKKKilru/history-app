import importlib
import json

from fastapi.testclient import TestClient


def _parse_sse_done(text):
    """从 SSE 文本里取出 type=done 的事件 payload。"""
    done = None
    for block in text.split("\n\n"):
        block = block.strip()
        if not block.startswith("data:"):
            continue
        payload = json.loads(block[len("data:"):].strip())
        if payload.get("type") == "done":
            done = payload
    return done


def test_talk_stream_locked_passthrough(monkeypatch):
    """未解锁玩家走流式拍板时，done 事件必须透传 locked=True 且不含 resolution。"""
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "code1")
    import api
    importlib.reload(api)
    client = TestClient(api.app)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]

    # 未解锁 + 强制拍板（force_decision 保证 intent==command，不依赖模型分类）
    r = client.post(
        "/time_travel/talk_stream",
        json={
            "session_id": sid,
            "message": "我意已决，按当前判断拍板执行。",
            "force_decision": True,
        },
    )
    assert r.status_code == 200
    done = _parse_sse_done(r.text)
    assert done is not None, "stream 未产出 done 事件"
    # locked 必须透传到流
    assert done.get("locked") is True
    # locked 时不应出结局
    assert done.get("ended") is not True
    assert not done.get("ending")
    # locked 时没有任何臣子/旁白结局消息（resolution 不应泄漏到流）
    assert done.get("messages") in (None, [])
    # session_id 透传，前端解锁后才能重试
    assert done.get("session_id") == sid

    importlib.reload(api)


def test_talk_stream_unlocked_no_locked_flag(monkeypatch):
    """解锁后流式拍板，done 事件不应再带 locked=True。"""
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "code1")
    import api
    importlib.reload(api)
    client = TestClient(api.app)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    client.post("/time_travel/unlock", json={"session_id": sid, "code": "code1"})

    r = client.post(
        "/time_travel/talk_stream",
        json={
            "session_id": sid,
            "message": "我意已决，按当前判断拍板执行。",
            "force_decision": True,
        },
    )
    assert r.status_code == 200
    done = _parse_sse_done(r.text)
    assert done is not None
    assert done.get("locked") is not True

    importlib.reload(api)
