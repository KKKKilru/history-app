from fastapi.testclient import TestClient
import api

client = TestClient(api.app)


def test_share_card_endpoint_returns_url_or_text():
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    r = client.post("/time_travel/share_card",
                    json={"session_id": sid, "branch_key": "ally_liubei_fight"})
    assert r.status_code == 200
    body = r.json()
    assert body.get("url") or body.get("text")   # 成功给 url；降级给 text
