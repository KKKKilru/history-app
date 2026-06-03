from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def test_reload_requires_admin_key():
    r = client.post("/admin/content/reload")
    assert r.status_code in (401, 403)


def test_reload_with_key_succeeds_and_refreshes():
    r = client.post("/admin/content/reload", headers={"X-ADMIN-KEY": "test-admin-key"})
    assert r.status_code == 200
    assert r.json().get("success") is True
