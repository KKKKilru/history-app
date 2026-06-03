from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def test_admin_analytics_rejects_wrong_key_via_header():
    r = client.get("/admin/analytics", headers={"X-ADMIN-KEY": "wrong"})
    assert r.status_code == 403


def test_admin_analytics_accepts_correct_key_via_header():
    # conftest 设了 ADMIN_ANALYTICS_KEY=test-admin-key
    r = client.get("/admin/analytics", headers={"X-ADMIN-KEY": "test-admin-key"})
    assert r.status_code == 200
