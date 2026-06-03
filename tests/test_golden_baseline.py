import json
from pathlib import Path

import yaml


def _file_events() -> dict:
    """直接从文件加载事件（迁移前的真相）。"""
    path = Path(__file__).resolve().parent.parent / "events.yaml"
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _file_scenes() -> list:
    """直接从文件加载入局场景（base + sorted glob，复刻 _load_intrigue_scenes 顺序）。"""
    data_dir = Path(__file__).resolve().parent.parent / "data"
    base = data_dir / "intrigue_scenes.json"
    paths = [base] + sorted(data_dir.glob("intrigue_scenes_*.json"))
    scenes = []
    for p in paths:
        with p.open("r", encoding="utf-8") as f:
            scenes.extend(json.load(f))
    return scenes


def test_baseline_loads():
    events = _file_events()
    scenes = _file_scenes()
    assert isinstance(events, dict) and len(events) > 0
    assert isinstance(scenes, list) and len(scenes) > 0
    # 锁定默认场景位置语义：当前 INTRIGUE_SCENES[1] 的 scene_id
    assert scenes[1]["scene_id"] == "han_baideng_court"
