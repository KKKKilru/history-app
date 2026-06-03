import content_store
from tests.test_golden_baseline import _file_events, _file_scenes


def test_warm_and_accessors_match_files():
    content_store.warm()
    # list_events 是真 dict，行为与旧 EVENTS_DB 一致
    events = content_store.list_events()
    assert events == _file_events()
    assert ("秦朝·焚书坑儒" in events) is True
    # list_scenes 顺序与文件一致
    scenes = content_store.list_scenes()
    assert scenes == _file_scenes()


def test_get_event_and_scene():
    content_store.warm()
    assert content_store.get_event("秦朝·焚书坑儒") is not None
    assert content_store.get_event("不存在的事件") is None
    assert content_store.get_scene("han_baideng_court")["scene_id"] == "han_baideng_court"
    assert content_store.get_scene("nope") is None


def test_default_scene_id_constant():
    content_store.warm()
    assert content_store.DEFAULT_INTRIGUE_SCENE_ID == "han_baideng_court"
    assert content_store.get_scene(content_store.DEFAULT_INTRIGUE_SCENE_ID) is not None


def test_reload_atomic_rebind_keeps_old_on_failure(monkeypatch):
    content_store.warm()
    before = content_store.list_events()
    # 让 _build 抛错，reload 应保留旧缓存
    monkeypatch.setattr(content_store, "_build", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    try:
        content_store.reload()
    except RuntimeError:
        pass
    assert content_store.list_events() is before  # 仍是旧对象，未被替换


def test_real_files_pass_validation():
    # 真实仓库内容应当通过新校验（若失败说明现网内容有悬空引用，需先修内容）
    content_store.warm()  # _build 内已含校验，不抛即通过


def test_reload_with_invalid_events_keeps_old_cache(monkeypatch):
    content_store.warm()
    before = content_store.list_events()
    bad = ({"坏": {"title": "x"}}, content_store._load_intrigue_scenes())
    monkeypatch.setattr(content_store, "_build_raw", lambda: bad)
    with __import__("pytest").raises(ValueError):
        content_store.reload()
    assert content_store.list_events() is before
