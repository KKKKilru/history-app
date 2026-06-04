import importlib, os
from fastapi.testclient import TestClient


def test_unlock_endpoint(monkeypatch):
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "letmein")
    import api; importlib.reload(api)
    client = TestClient(api.app)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    bad = client.post("/time_travel/unlock", json={"session_id": sid, "code": "nope"})
    assert bad.json()["success"] is False
    ok = client.post("/time_travel/unlock", json={"session_id": sid, "code": "letmein"})
    assert ok.json()["success"] is True
    importlib.reload(api)
