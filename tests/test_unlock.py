import importlib, os


def test_unlock_helper(monkeypatch):
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "alpha, beta")
    import api; importlib.reload(api)
    # 模拟登录用户：有 token 即视为已登录，保留 helper 真实 DB 校验逻辑
    monkeypatch.setattr(api, "_get_user_by_token", lambda t: {"id": 1} if t else None)
    assert api._intrigue_unlocked(session={"unlocked": False}, token="", code="alpha") is True
    assert api._intrigue_unlocked(session={"unlocked": False}, token="", code="WRONG") is False
    assert api._intrigue_unlocked(session={"unlocked": True}, token="", code="") is True
    assert api._intrigue_unlocked(session={"unlocked": False}, token="some-logged-in-token", code="") is True
    importlib.reload(api)  # 复位
