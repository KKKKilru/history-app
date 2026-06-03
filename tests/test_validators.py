import pytest

import content_store


def test_validate_events_accepts_real_event_and_skeleton():
    events = {
        "秦朝·焚书坑儒": {"title": "x", "story": "y", "characters": ["a"]},
        "秦朝·骨架": {"summary_type": "dynasty_skeleton",
                      "skeleton_nodes": [{"event": "秦朝·焚书坑儒"}],
                      "nav_type": "main", "nav_title": "秦"},
    }
    # 不抛错即通过
    content_store.validate_events(events)


def test_validate_events_rejects_event_missing_fields():
    events = {"坏事件": {"title": "x"}}  # 缺 story / characters
    with pytest.raises(ValueError):
        content_store.validate_events(events)


def test_validate_events_rejects_non_list_characters():
    events = {"坏事件": {"title": "x", "story": "y", "characters": "应该是list"}}
    with pytest.raises(ValueError):
        content_store.validate_events(events)


def test_reference_integrity_passes_when_targets_exist():
    events = {
        "A": {"title": "t", "story": "s", "characters": [], "next_event": "B"},
        "B": {"title": "t", "story": "s", "characters": []},
        "骨架": {"summary_type": "dynasty_skeleton",
                 "skeleton_nodes": [{"event": "A"}, {"event": "B"}],
                 "nav_type": "main", "nav_title": "x"},
    }
    content_store.validate_references(events)


def test_reference_integrity_rejects_dangling_next_event():
    events = {"A": {"title": "t", "story": "s", "characters": [], "next_event": "幽灵"}}
    with pytest.raises(ValueError):
        content_store.validate_references(events)


def test_reference_integrity_rejects_dangling_skeleton_node():
    events = {"骨架": {"summary_type": "dynasty_skeleton",
                       "skeleton_nodes": [{"event": "不存在"}],
                       "nav_type": "main", "nav_title": "x"}}
    with pytest.raises(ValueError):
        content_store.validate_references(events)
