# content_store.py
# 内容加载/校验/缓存/访问的唯一接缝（Variant A：文件=SOT，无 DB）。
# 依赖方向单向：api.py -> content_store -> load_data。本模块绝不 import api.py。
import json
import threading
from pathlib import Path
from typing import Dict, List, Optional

from load_data import load_events

# ---- 常量（从 api.py 迁移而来）----
INTRIGUE_SCENES_PATH = Path(__file__).with_name("data") / "intrigue_scenes.json"
DEFAULT_INTRIGUE_SCENE_ID = "han_baideng_court"  # 原 INTRIGUE_SCENES[1] 的语义默认场景

INTRIGUE_DECISION_MAKERS = {
    "qin_shaqiu_edict": "扶苏",
    "han_baideng_court": "刘邦",
    "han_tui_en_ling": "汉武帝",
}

# ---- 加载器（从 api.py 1200-1224 迁移，逻辑不变）----
def _load_intrigue_scenes() -> List[Dict]:
    paths = [INTRIGUE_SCENES_PATH]
    paths.extend(sorted(INTRIGUE_SCENES_PATH.parent.glob("intrigue_scenes_*.json")))
    scenes: List[Dict] = []
    missing_base = False
    for path in paths:
        if not path.exists():
            if path == INTRIGUE_SCENES_PATH:
                missing_base = True
            continue
        try:
            with path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Invalid intrigue scene JSON in {path}: {exc}") from exc
        if not isinstance(data, list):
            raise RuntimeError(f"Intrigue scene file must contain a list: {path}")
        scenes.extend(data)
    if missing_base:
        raise RuntimeError(f"Intrigue scene file not found: {INTRIGUE_SCENES_PATH}")
    if not scenes:
        raise RuntimeError("No intrigue scenes loaded")
    return scenes


def validate_events(events: Dict) -> None:
    """校验事件库：真事件需 title/story/characters(list)；dynasty_skeleton 行另校验。失败抛 ValueError。"""
    if not isinstance(events, dict) or not events:
        raise ValueError("events 必须是非空 dict")
    for name, data in events.items():
        if not isinstance(data, dict):
            raise ValueError(f"事件 {name} 不是对象")
        if data.get("summary_type") == "dynasty_skeleton":
            nodes = data.get("skeleton_nodes")
            if not isinstance(nodes, list):
                raise ValueError(f"骨架 {name} 的 skeleton_nodes 必须是 list")
            for i, node in enumerate(nodes):
                if not isinstance(node, dict) or not node.get("event"):
                    raise ValueError(f"骨架 {name} 第 {i} 个节点缺少 event")
            continue
        for field in ("title", "story", "characters"):
            if field not in data:
                raise ValueError(f"事件 {name} 缺少字段 {field}")
        if not isinstance(data.get("characters"), list):
            raise ValueError(f"事件 {name} 的 characters 必须是 list")


def validate_references(events: Dict) -> None:
    """校验跨引用完整性：next_event 与 skeleton_nodes[].event 必须指向存在的事件键。失败抛 ValueError。"""
    keys = set(events.keys())
    for name, data in events.items():
        if not isinstance(data, dict):
            continue
        nxt = data.get("next_event")
        if nxt and nxt not in keys:
            raise ValueError(f"事件 {name} 的 next_event 指向不存在的 {nxt}")
        if data.get("summary_type") == "dynasty_skeleton":
            for node in data.get("skeleton_nodes") or []:
                target = node.get("event")
                if target and target not in keys:
                    raise ValueError(f"骨架 {name} 引用不存在的事件 {target}")


def _build_raw():
    """只读文件，不校验（供测试注入）。"""
    return load_events(), _load_intrigue_scenes()


def _build():
    """读文件 + 校验。任何校验失败抛 ValueError，调用方据此保留旧缓存。"""
    events, scenes = _build_raw()
    validate_events(events)
    validate_references(events)
    return events, scenes


# ---- 缓存 + 访问层 ----
_lock = threading.Lock()
_events_cache: Optional[Dict] = None
_scenes_cache: Optional[List] = None


def warm() -> None:
    """启动时同步预热缓存。"""
    global _events_cache, _scenes_cache
    events, scenes = _build()
    _events_cache, _scenes_cache = events, scenes


def reload() -> None:
    """重读文件并原子替换缓存；_build 失败则保留旧缓存。"""
    global _events_cache, _scenes_cache
    with _lock:
        events, scenes = _build()  # 失败抛错，下面不执行替换
        _events_cache, _scenes_cache = events, scenes


def _ensure() -> None:
    if _events_cache is None or _scenes_cache is None:
        warm()


def list_events() -> Dict:
    """等价旧 EVENTS_DB：真 dict，支持 in / [] / .items() / .values()。"""
    _ensure()
    return _events_cache


def get_event(name: str) -> Optional[Dict]:
    _ensure()
    return _events_cache.get(name)


def list_scenes() -> List:
    """等价旧 INTRIGUE_SCENES：保持 base->sorted glob 顺序。"""
    _ensure()
    return _scenes_cache


def get_scene(scene_id: str) -> Optional[Dict]:
    _ensure()
    return next((s for s in _scenes_cache if s.get("scene_id") == scene_id), None)
