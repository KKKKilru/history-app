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
