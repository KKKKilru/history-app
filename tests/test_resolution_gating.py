import importlib
from fastapi.testclient import TestClient


def test_decision_locked_without_unlock(monkeypatch):
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "code1")
    import api; importlib.reload(api)
    client = TestClient(api.app)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    # 未解锁直接拍板 → 期望 locked，不出结局
    r = client.post("/time_travel/talk", json={"session_id": sid, "message": "我意已决，按当前判断拍板执行。"})
    body = r.json()
    assert body.get("locked") is True
    # 解锁后再拍板 → 出结局
    client.post("/time_travel/unlock", json={"session_id": sid, "code": "code1"})
    r2 = client.post("/time_travel/talk", json={"session_id": sid, "message": "我意已决，按当前判断拍板执行。"})
    assert r2.json().get("locked") is not True
    importlib.reload(api)
