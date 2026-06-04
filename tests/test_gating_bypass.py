import importlib

from fastapi.testclient import TestClient


def _make_client_with_downgrade(monkeypatch):
    """构造一个 LLM 把决策消息降级为 debate、且 talk 模型失败的环境。

    复现真实绕过：上游意图裁判（_classify_intrigue_turn）把含决策关键词的消息
    判为 debate → 上游 intent==command gate 被跳过；随后 _call_travel_model 失败
    进入 except，fallback 用更宽的 _intrigue_is_player_decision 独立判定为结局。
    若无权威门控，未解锁用户即可拿到完整结局。
    """
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "code1")
    import api; importlib.reload(api)

    async def _downgrade_to_debate(current, message):
        # 模拟 LLM 误把决策降级为讨论，绕过上游 command gate
        return {
            "intent": "debate",
            "branch_key": "",
            "plan": "",
            "confidence": 0.9,
            "reason": "downgraded",
        }

    async def _boom(*args, **kwargs):
        raise RuntimeError("forced model failure")

    monkeypatch.setattr(api, "_classify_intrigue_turn", _downgrade_to_debate)
    monkeypatch.setattr(api, "_call_travel_model", _boom)
    return api, TestClient(api.app)


def test_fallback_decision_locked_despite_upstream_downgrade(monkeypatch):
    # 真正的绕过场景：玩家**点了拍板**(force_decision=True)，但上游意图被降级、模型又失败，
    # 走 except/fallback 出结局。未解锁必须 locked、不泄露 resolution。
    api, client = _make_client_with_downgrade(monkeypatch)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]

    r = client.post("/time_travel/talk",
                    json={"session_id": sid, "message": "必须立刻北上回击", "force_decision": True})
    body = r.json()

    assert body.get("locked") is True, body
    assert body.get("ended") is not True, body
    for msg in body.get("messages") or []:
        assert msg.get("kind") != "system", body
    assert "本局推演" not in (r.text or "")

    # 解锁后同样拍板能正常出结局
    client.post("/time_travel/unlock", json={"session_id": sid, "code": "code1"})
    r2 = client.post("/time_travel/talk",
                     json={"session_id": sid, "message": "必须立刻北上回击", "force_decision": True})
    body2 = r2.json()
    assert body2.get("locked") is not True, body2
    assert body2.get("ended") is True, body2

    importlib.reload(api)


def test_normal_talk_not_ended_on_model_failure(monkeypatch):
    # MAJOR-4: 普通"说"(force_decision=False) + 含决策关键词 + 上游降级 + 模型失败，
    # 不应被兜底误判成拍板（既不出结局、也不弹 locked），照常作普通对话兜底。
    api, client = _make_client_with_downgrade(monkeypatch)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]

    r = client.post("/time_travel/talk",
                    json={"session_id": sid, "message": "我们必须考虑北上的风险", "force_decision": False})
    body = r.json()
    assert body.get("locked") is not True, body   # 普通讨论不应被 lock
    assert body.get("ended") is not True, body     # 也不应被误判成结局
    assert "本局推演" not in (r.text or ""), body   # 不泄露 resolution

    importlib.reload(api)
