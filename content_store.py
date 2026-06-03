# content_store.py
# 内容加载/校验/缓存/访问的唯一接缝（Variant A：文件=SOT，无 DB）。
# 依赖方向单向：api.py -> content_store -> load_data。本模块绝不 import api.py。
import json
import re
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


# ---- 入局场景必填字段常量（从 api.py 1233-1238 迁移）----
INTRIGUE_REQUIRED_TEXT_FIELDS = (
    "scene_id", "title", "era", "year", "location", "brief", "public_state",
    "hidden_truth", "stakes", "npc_context", "orthodox_history"
)
INTRIGUE_ROLE_FIELDS = ("name", "identity", "power", "goal")
INTRIGUE_BRANCH_FIELDS = ("key", "label", "keywords", "plan", "impact")


def validate_scenes(scenes: List[Dict]) -> bool:
    """校验入局场景卡（从 api.py _validate_intrigue_scenes 迁移，逻辑不变）。失败抛 RuntimeError。"""
    errors: List[str] = []
    seen_scene_ids = set()
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"第 {index + 1} 个事件不是对象")
            continue

        scene_id = str(scene.get("scene_id") or f"index_{index}")
        label = f"{scene_id} / {scene.get('title') or '未命名'}"
        if scene_id in seen_scene_ids:
            errors.append(f"{label}: scene_id 重复")
        seen_scene_ids.add(scene_id)

        for field in INTRIGUE_REQUIRED_TEXT_FIELDS:
            if not isinstance(scene.get(field), str) or not scene.get(field, "").strip():
                errors.append(f"{label}: 缺少文本字段 {field}")

        roles = scene.get("roles")
        if not isinstance(roles, list) or len(roles) < 3:
            errors.append(f"{label}: roles 至少需要 3 个角色")
            roles = []

        role_names = []
        for role_index, role in enumerate(roles):
            if not isinstance(role, dict):
                errors.append(f"{label}: roles[{role_index}] 不是对象")
                continue
            for field in INTRIGUE_ROLE_FIELDS:
                if not isinstance(role.get(field), str) or not role.get(field, "").strip():
                    errors.append(f"{label}: roles[{role_index}] 缺少 {field}")
            if role.get("name"):
                role_names.append(str(role.get("name")))

        decision_maker = str(scene.get("decision_maker") or INTRIGUE_DECISION_MAKERS.get(scene_id) or "")
        if not decision_maker:
            errors.append(f"{label}: 未配置玩家决策者")
        elif decision_maker not in role_names:
            errors.append(f"{label}: 玩家决策者 {decision_maker} 不在 roles 中")

        openings = scene.get("openings")
        if not isinstance(openings, list) or len(openings) < 2:
            errors.append(f"{label}: openings 至少需要 2 条开场发言")
            openings = []
        for opening_index, opening in enumerate(openings):
            if not isinstance(opening, dict):
                errors.append(f"{label}: openings[{opening_index}] 不是对象")
                continue
            speaker = str(opening.get("speaker") or "")
            text = str(opening.get("text") or "")
            if not speaker or not text.strip():
                errors.append(f"{label}: openings[{opening_index}] 缺少 speaker 或 text")
            if speaker and speaker not in role_names:
                errors.append(f"{label}: openings[{opening_index}] 说话人 {speaker} 不在 roles 中")
            if decision_maker and speaker == decision_maker:
                errors.append(f"{label}: openings[{opening_index}] 不能由玩家决策者预先发言")

        branch_axes = scene.get("branch_axes")
        if not isinstance(branch_axes, list) or not branch_axes:
            errors.append(f"{label}: branch_axes 至少需要 1 个分支轴")
            branch_axes = []
        branch_keys = set()
        for branch_index, axis in enumerate(branch_axes):
            if not isinstance(axis, dict):
                errors.append(f"{label}: branch_axes[{branch_index}] 不是对象")
                continue
            for field in INTRIGUE_BRANCH_FIELDS:
                value = axis.get(field)
                if field == "keywords":
                    if not isinstance(value, list) or not any(str(item).strip() for item in value):
                        errors.append(f"{label}: branch_axes[{branch_index}] 缺少 keywords")
                elif not isinstance(value, str) or not value.strip():
                    errors.append(f"{label}: branch_axes[{branch_index}] 缺少 {field}")
            key = str(axis.get("key") or "")
            if key:
                if key in branch_keys:
                    errors.append(f"{label}: branch key 重复：{key}")
                branch_keys.add(key)

        forbidden_patterns = scene.get("forbidden_patterns")
        if not isinstance(forbidden_patterns, list) or not forbidden_patterns:
            errors.append(f"{label}: forbidden_patterns 至少需要 1 条")
            forbidden_patterns = []
        compiled_patterns = []
        for pattern_index, pattern in enumerate(forbidden_patterns):
            pattern_text = str(pattern or "").strip()
            if not pattern_text:
                errors.append(f"{label}: forbidden_patterns[{pattern_index}] 为空")
                continue
            try:
                compiled_patterns.append((pattern_text, re.compile(pattern_text)))
            except re.error as exc:
                errors.append(f"{label}: forbidden_patterns[{pattern_index}] 正则无效：{exc}")

        if not isinstance(scene.get("forbidden_knowledge"), list) or not scene.get("forbidden_knowledge"):
            errors.append(f"{label}: forbidden_knowledge 至少需要 1 条")

        public_texts = {
            "brief": str(scene.get("brief") or ""),
            "public_state": str(scene.get("public_state") or ""),
        }
        for opening_index, opening in enumerate(openings):
            if isinstance(opening, dict):
                public_texts[f"openings[{opening_index}].text"] = str(opening.get("text") or "")
        for pattern_text, compiled in compiled_patterns:
            for field, text in public_texts.items():
                if text and compiled.search(text):
                    errors.append(f"{label}: 公开字段 {field} 命中禁忌知识正则 {pattern_text}")

        if str(scene.get("proposal_stage") or "") == "未颁布":
            all_patterns = "\n".join(str(item) for item in forbidden_patterns)
            for phrase in ("收回成命", "前功尽弃", "成命"):
                if phrase not in all_patterns:
                    errors.append(f"{label}: 未颁布事件需要禁止“{phrase}”一类措辞")
            npc_context = str(scene.get("npc_context") or "")
            if "尚未" not in npc_context and "未颁布" not in npc_context:
                errors.append(f"{label}: 未颁布事件的 npc_context 需要明确说明尚未颁布")

    if errors:
        raise RuntimeError("入局事件卡校验失败：\n- " + "\n- ".join(errors))
    return True


def _build_raw():
    """只读文件，不校验（供测试注入）。"""
    return load_events(), _load_intrigue_scenes()


def _build():
    """读文件 + 校验。任何校验失败抛 ValueError，调用方据此保留旧缓存。"""
    events, scenes = _build_raw()
    validate_events(events)
    validate_references(events)
    validate_scenes(scenes)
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
