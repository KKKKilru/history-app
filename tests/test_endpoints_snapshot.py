from fastapi.testclient import TestClient

import api
import content_store


client = TestClient(api.app)  # 触发 startup 预热


def test_events_list_ok():
    # GET /events_list -> {"success": True, "data": [...]}
    r = client.get("/events_list")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert isinstance(body["data"], list) and len(body["data"]) > 0


def test_event_detail_known():
    # GET /event?name=... -> {"success": True, "full_name": ..., "data": ...}
    r = client.get("/event", params={"name": "秦朝·焚书坑儒"})
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_time_travel_scenes_ok():
    # GET /time_travel/scenes -> {"success": True, "scenes": [...]}
    r = client.get("/time_travel/scenes")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert isinstance(body["scenes"], list) and len(body["scenes"]) > 0


def test_default_scene_is_stable_by_id():
    # 默认场景按 id 取，等于 list_scenes 中 scene_id==DEFAULT 的那条
    scenes = content_store.list_scenes()
    by_id = content_store.get_scene(content_store.DEFAULT_INTRIGUE_SCENE_ID)
    assert by_id is not None
    assert by_id["scene_id"] == "han_baideng_court"
    assert by_id in scenes


def test_pick_scene_deterministic_for_seed():
    s1 = api._pick_intrigue_scene("seed-abc")
    s2 = api._pick_intrigue_scene("seed-abc")
    assert s1["scene_id"] == s2["scene_id"]  # 同 seed 选同一场景
