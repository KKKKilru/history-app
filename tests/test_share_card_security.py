"""Security tests for /time_travel/share_card.

Covers the final-CR findings:
- BLOCKING: locked / un-decided sessions must NOT leak any ending copy.
- Happy path: unlocked + decided (ended) session returns a card url.
"""
from fastapi.testclient import TestClient
import api

client = TestClient(api.app)


def _start_session():
    return client.post("/time_travel/start", json={}).json()["session_id"]


def _ending_fragments(session_id):
    """Collect the actual ending/impact copy that the leak must not expose."""
    payload = api.time_travel_sessions[session_id]["payload"]
    fragments = []
    for axis in payload.get("branch_axes", []) or []:
        for key in ("ending", "impact"):
            val = axis.get(key)
            if val:
                fragments.append(str(val))
    return fragments


def test_locked_session_does_not_leak_ending():
    sid = _start_session()
    fragments = _ending_fragments(sid)
    # Attacker supplies an arbitrary branch_key, but session is neither
    # unlocked nor decided.
    r = client.post("/time_travel/share_card",
                    json={"session_id": sid, "branch_key": "preemptive_coup"})
    assert r.status_code == 200
    body = r.json()
    assert body.get("locked") is True
    assert body.get("success") is False
    # No card generated, no ending copy returned anywhere in the body.
    assert not body.get("url")
    blob = str(body)
    assert "正史中" not in blob
    for frag in fragments:
        assert frag not in blob


def test_unlocked_but_not_decided_is_rejected():
    sid = _start_session()
    # Unlock the session directly (simulates login / valid code).
    api.time_travel_sessions[sid]["unlocked"] = True
    fragments = _ending_fragments(sid)
    r = client.post("/time_travel/share_card",
                    json={"session_id": sid, "branch_key": "preemptive_coup"})
    assert r.status_code == 200
    body = r.json()
    assert body.get("success") is False
    assert not body.get("url")
    blob = str(body)
    for frag in fragments:
        assert frag not in blob


def test_unlocked_and_decided_returns_card():
    sid = _start_session()
    sess = api.time_travel_sessions[sid]
    axes = sess["payload"].get("branch_axes") or []
    assert axes, "scene should expose at least one branch axis"
    sess["unlocked"] = True
    # Simulate an authoritative decision having been resolved in talk:
    # ended is only ever set True after the unlock gate.
    sess["payload"]["ended"] = True
    decided_key = axes[0].get("key")
    sess["payload"]["branch_key"] = decided_key
    r = client.post("/time_travel/share_card",
                    json={"session_id": sid, "branch_key": decided_key})
    assert r.status_code == 200
    body = r.json()
    assert body.get("success") is True
    assert body.get("url") or body.get("text")


def test_caller_branch_key_mismatch_is_ignored():
    sid = _start_session()
    sess = api.time_travel_sessions[sid]
    axes = sess["payload"].get("branch_axes") or []
    if len(axes) < 2:
        return  # scene without a distinct spoof target; nothing to assert
    sess["unlocked"] = True
    sess["payload"]["ended"] = True
    # Session decided one branch; caller tries to spoof a different one.
    decided_key = axes[0].get("key")
    spoof_axis = axes[1]
    sess["payload"]["branch_key"] = decided_key
    spoof_fragment = str(spoof_axis.get("impact") or spoof_axis.get("ending") or "")
    r = client.post("/time_travel/share_card",
                    json={"session_id": sid, "branch_key": spoof_axis.get("key")})
    assert r.status_code == 200
    body = r.json()
    assert body.get("success") is True
    # If a text fallback is returned, it must reflect the resolved branch,
    # not the spoofed one.
    if body.get("text") and spoof_fragment:
        assert spoof_fragment not in body["text"]
