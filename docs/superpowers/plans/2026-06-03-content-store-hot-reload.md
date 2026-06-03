# 内容热加载（content_store / Variant A）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把历史事件 + 入局场景从 import 时全局加载，改为经 `content_store` 模块的内存缓存 + 同步访问层提供，支持热重载（改文件→调接口→不重启即生效），并修复 CR 指出的与存储无关的内容模型缺陷。

**Architecture:** 新增单一接缝模块 `content_store.py`（加载文件→校验→缓存→`get_/list_` 访问）。`api.py` 启动时预热缓存，所有 `EVENTS_DB[...]`/`INTRIGUE_SCENES[...]` 直接索引替换为访问层调用。文件保持唯一 SOT，无 DB 参与内容（DB/UGC 留作未来，仅需改 `content_store`）。

**Tech Stack:** Python 3.11、FastAPI、pytest + `fastapi.testclient.TestClient`（依赖已有的 httpx）、PyYAML。

**Spec:** `docs/superpowers/specs/2026-06-03-content-db-migration-design.md`

---

## 文件结构

- 新建 `content_store.py` —— 内容加载/校验/缓存/访问的唯一模块。依赖方向单向：`api.py → content_store → load_data`，`content_store` **绝不** import `api.py`。
- 修改 `api.py` —— 删除 import 时的内容全局与 intrigue 加载块（1197–1362）；改为 import `content_store` 并在 startup 预热；替换 17 处调用点；新增 reload 端点（Phase 3）。
- 修改 `load_data.py` —— 仅保留 `load_events()` 函数；删除模块级 `EVENTS_DB = load_events()`（改由 content_store 调用），避免双重加载。
- 新建 `tests/` —— `conftest.py` + 各阶段测试。
- 修改 `requirements.txt` —— 加 `pytest`。

---

## Phase 1：content_store 模块 + 调用点迁移 + 默认场景去位置化

### Task 1：测试基础设施 + 黄金基线 ✅

**Files:**
- Modify: `requirements.txt`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `tests/test_golden_baseline.py`

- [ ] **Step 1：加 pytest 依赖**

Modify `requirements.txt`，在末尾追加一行：

```
pytest
```

- [ ] **Step 2：安装**

Run: `pip install pytest`
Expected: 成功安装（httpx 已在 requirements，TestClient 可用）。

- [ ] **Step 3：创建 conftest（导入 api 前注入占位环境变量）**

Create `tests/__init__.py`（空文件）。

Create `tests/conftest.py`：

```python
import os

# api.py 在 import 时构造 AsyncOpenAI 客户端，需要 key 才能 import。
os.environ.setdefault("DASHSCOPE_API_KEY", "test-dummy")
os.environ.setdefault("WEB_API_KEY", "test-dummy")
os.environ.setdefault("ADMIN_ANALYTICS_KEY", "test-admin-key")
os.environ.setdefault("AUTH_SECRET", "test-secret")
```

- [ ] **Step 4：写黄金基线测试（先按"旧路径"取真相，留待迁移后对比）**

Create `tests/test_golden_baseline.py`：

```python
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
```

- [ ] **Step 5：运行**

Run: `python -m pytest tests/test_golden_baseline.py -v`
Expected: PASS（2 个断言均通过；确认 scenes[1] 确为 han_baideng_court）。

- [ ] **Step 6：提交**

```bash
git add requirements.txt tests/__init__.py tests/conftest.py tests/test_golden_baseline.py
git commit -m "test: bootstrap pytest infra + content golden baseline"
```

---

### Task 2：创建 content_store 模块（加载 + 缓存 + 访问层）✅

**Files:**
- Create: `content_store.py`
- Create: `tests/test_content_store.py`

- [ ] **Step 1：写访问层测试（先失败）**

Create `tests/test_content_store.py`：

```python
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
```

- [ ] **Step 2：运行，确认失败**

Run: `python -m pytest tests/test_content_store.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'content_store'`）。

- [ ] **Step 3：创建 content_store.py（整块迁移 intrigue 逻辑 + 缓存 + 访问层）**

Create `content_store.py`：

```python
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


def _build():
    """读文件并构建内容结构。Phase 2 会在此加入校验。"""
    events = load_events()
    scenes = _load_intrigue_scenes()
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
```

- [ ] **Step 4：运行测试，确认通过**

Run: `python -m pytest tests/test_content_store.py -v`
Expected: PASS（4 个测试全过；含原子 rebind 保留旧缓存）。

- [ ] **Step 5：提交**

```bash
git add content_store.py tests/test_content_store.py
git commit -m "feat: add content_store (file load + cache + sync accessors)"
```

---

### Task 3：api.py 接入 content_store + 删除旧全局与 intrigue 块 ✅

**Files:**
- Modify: `api.py:36`（import）、`api.py:1197-1362`（删除迁移块）、startup 事件
- Modify: `load_data.py`

- [ ] **Step 1：load_data.py 删除模块级全局加载**

Modify `load_data.py`，删除最后一行 `EVENTS_DB = load_events()`（保留 `load_events()` 函数定义）。文件结尾应为 `load_events` 函数定义结束。

- [ ] **Step 2：api.py 改 import**

Modify `api.py:36`：把

```python
from load_data import EVENTS_DB
```

改为

```python
import content_store
```

- [ ] **Step 3：删除 api.py 中迁移到 content_store 的整块**

删除 `api.py` 第 1197–1362 行（`INTRIGUE_SCENES_PATH` 定义、`_load_intrigue_scenes`、`INTRIGUE_SCENES = _load_intrigue_scenes()`、`INTRIGUE_DECISION_MAKERS`、`INTRIGUE_REQUIRED_TEXT_FIELDS`/`INTRIGUE_ROLE_FIELDS`/`INTRIGUE_BRANCH_FIELDS`、`_validate_intrigue_scenes`、`INTRIGUE_SCENES_VALID = ...`）。

> 注意：`_validate_intrigue_scenes` 与字段常量本 Phase 暂不在 content_store 中被调用（Phase 2 会在 content_store 内重建并接入 `_build`）。本步骤直接删除 api.py 内的旧副本即可，行为与现状一致（旧 `INTRIGUE_SCENES_VALID` 只是个未被使用的 flag）。

- [ ] **Step 4：注册 startup 预热**

在 `api.py` 中 `app = FastAPI(...)` 之后、首个路由之前，新增：

```python
@app.on_event("startup")
def _warm_content_cache():
    content_store.warm()
```

- [ ] **Step 5：运行已有测试 + 确认 api 可 import**

Run: `python -m pytest tests/ -v`
Then run: `python -c "import tests.conftest, api; print('api import OK')"`
Expected: 测试通过；打印 `api import OK`（证明删除/改 import 后模块仍可加载）。

- [ ] **Step 6：提交**

```bash
git add api.py load_data.py
git commit -m "refactor: load content via content_store, warm at startup"
```

---

### Task 4：迁移 EVENTS_DB 调用点（11 处）✅

**Files:**
- Modify: `api.py`（行号以删除迁移块后为准，用符号定位）

- [ ] **Step 1：替换全部 `EVENTS_DB` 引用为 `content_store.list_events()`**

在 `api.py` 中，把下列各处的 `EVENTS_DB` 整体替换为 `content_store.list_events()`（语义不变：真 dict 支持 `in`/`[]`/`.items()`/`.values()`）：

- `if self.event_name not in EVENTS_DB:` → `if self.event_name not in content_store.list_events():`
- `event_characters = EVENTS_DB[self.event_name].get("characters", [])` → `... content_store.list_events()[self.event_name].get(...)`
- `event_data = EVENTS_DB[request.event_name]`（2 处）→ `event_data = content_store.list_events()[request.event_name]`
- `if name in EVENTS_DB:` → `if name in content_store.list_events():`
- `"data": EVENTS_DB[name]` → `"data": content_store.list_events()[name]`
- `for full_name, data in EVENTS_DB.items():`（2 处）→ `... content_store.list_events().items():`
- `for summary in EVENTS_DB.values():` → `... content_store.list_events().values():`
- `if event_name not in EVENTS_DB:` → `if event_name not in content_store.list_events():`
- `if self.event_name not in EVENTS_DB:` → `if self.event_name not in content_store.list_events():`

定位命令：`grep -n "EVENTS_DB" api.py`（替换后应只剩 0 处）。

- [ ] **Step 2：确认无残留**

Run: `grep -n "EVENTS_DB" api.py || echo "no EVENTS_DB left"`
Expected: 打印 `no EVENTS_DB left`。

- [ ] **Step 3：确认 import 正常**

Run: `python -c "import tests.conftest, api; print('OK')"`
Expected: 打印 `OK`。

- [ ] **Step 4：提交**

```bash
git add api.py
git commit -m "refactor: route EVENTS_DB access through content_store.list_events()"
```

---

### Task 5：迁移 INTRIGUE_SCENES 调用点 + 默认场景去位置化 ✅

**Files:**
- Modify: `api.py`（`_pick_intrigue_scene`、`_decision_maker_name`、`_travel_default_payload`、time_travel 路由两处）

- [ ] **Step 1：替换选取器与遍历**

- `_pick_intrigue_scene`（原 1366 行）：
  ```python
  return INTRIGUE_SCENES[seed % len(INTRIGUE_SCENES)]
  ```
  改为
  ```python
  scenes = content_store.list_scenes()
  return scenes[seed % len(scenes)]
  ```
- time_travel_start 路由内（原 2398 行）：
  ```python
  scene = next((item for item in INTRIGUE_SCENES if item.get("scene_id") == req.scene_id), None) or _pick_intrigue_scene(seed)
  ```
  改为
  ```python
  scene = content_store.get_scene(req.scene_id) or _pick_intrigue_scene(seed)
  ```
- time_travel_scenes 路由内（原 2423 行）：
  ```python
  for scene in INTRIGUE_SCENES
  ```
  改为
  ```python
  for scene in content_store.list_scenes()
  ```

- [ ] **Step 2：默认场景去位置化（修 CR-M2）**

`_travel_default_payload`（原 1568 行）：
```python
return _build_intrigue_payload(INTRIGUE_SCENES[1], "default")
```
改为
```python
return _build_intrigue_payload(content_store.get_scene(content_store.DEFAULT_INTRIGUE_SCENE_ID), "default")
```

- [ ] **Step 3：决策者表改用 content_store 常量**

`_decision_maker_name`（原 1369 行）：
```python
return str(scene.get("decision_maker") or INTRIGUE_DECISION_MAKERS.get(scene.get("scene_id", ""), ""))
```
改为
```python
return str(scene.get("decision_maker") or content_store.INTRIGUE_DECISION_MAKERS.get(scene.get("scene_id", ""), ""))
```

- [ ] **Step 4：确认无残留**

Run: `grep -nE "INTRIGUE_SCENES|INTRIGUE_DECISION_MAKERS" api.py || echo "clean"`
Expected: 打印 `clean`（所有引用已走 content_store）。

- [ ] **Step 5：确认 import 正常**

Run: `python -c "import tests.conftest, api; print('OK')"`
Expected: `OK`。

- [ ] **Step 6：提交**

```bash
git add api.py
git commit -m "refactor: route scene access through content_store; de-positional default scene"
```

---

### Task 6：端点快照测试（迁移前后等价 + 默认/选取器稳定）✅

**Files:**
- Create: `tests/test_endpoints_snapshot.py`

- [ ] **Step 1：写端点快照 + 稳定性测试**

Create `tests/test_endpoints_snapshot.py`：

```python
from fastapi.testclient import TestClient

import api
import content_store


client = TestClient(api.app)  # 触发 startup 预热


def test_events_list_ok():
    r = client.get("/events_list")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list) and len(body) > 0


def test_event_detail_known():
    r = client.get("/event", params={"name": "秦朝·焚书坑儒"})
    assert r.status_code == 200
    assert r.json()["found"] is True


def test_time_travel_scenes_ok():
    r = client.post("/time_travel/scenes", json={})
    assert r.status_code == 200


def test_default_scene_is_stable_by_id():
    # 默认场景按 id 取，等于 list_scenes 中 scene_id==DEFAULT 的那条
    scenes = content_store.list_scenes()
    by_id = content_store.get_scene(content_store.DEFAULT_INTRIGUE_SCENE_ID)
    assert by_id is not None
    assert by_id["scene_id"] == "han_baideng_court"


def test_pick_scene_deterministic_for_seed():
    s1 = api._pick_intrigue_scene("seed-abc")
    s2 = api._pick_intrigue_scene("seed-abc")
    assert s1["scene_id"] == s2["scene_id"]  # 同 seed 选同一场景
```

> 注：`/time_travel/scenes` 与 `/event` 的请求体/参数若与现网签名不同，按 `api.py` 实际签名调整（用 `grep -n "time_travel/scenes\|@app.get(\"/event\")" api.py` 核对）。`/event` 用 query 参数 `name`（见 `get_event_details`）。

- [ ] **Step 2：运行全部测试**

Run: `python -m pytest tests/ -v`
Expected: PASS（黄金基线 + content_store + 端点快照全过）。

- [ ] **Step 3：提交**

```bash
git add tests/test_endpoints_snapshot.py
git commit -m "test: endpoint snapshots + default/picker stability"
```

---

## Phase 2：校验器（schema-aware + 引用完整性，接入 _build）

### Task 1：events schema-aware 校验（修 CR-M4）✅

**Files:**
- Modify: `content_store.py`
- Create: `tests/test_validators.py`

- [ ] **Step 1：写测试（先失败）**

Create `tests/test_validators.py`：

```python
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
```

- [ ] **Step 2：运行确认失败**

Run: `python -m pytest tests/test_validators.py::test_validate_events_accepts_real_event_and_skeleton -v`
Expected: FAIL（`AttributeError: module 'content_store' has no attribute 'validate_events'`）。

- [ ] **Step 3：实现 validate_events**

在 `content_store.py` 的 `_build` 之前新增：

```python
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
```

- [ ] **Step 4：运行测试通过**

Run: `python -m pytest tests/test_validators.py -v`
Expected: 3 个 events 测试 PASS。

- [ ] **Step 5：提交**

```bash
git add content_store.py tests/test_validators.py
git commit -m "feat: schema-aware events validator (events + dynasty_skeleton)"
```

---

### Task 2：引用完整性校验（修 CR-M3）✅

**Files:**
- Modify: `content_store.py`
- Modify: `tests/test_validators.py`

- [ ] **Step 1：追加测试（先失败）**

在 `tests/test_validators.py` 末尾追加：

```python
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
```

- [ ] **Step 2：运行确认失败**

Run: `python -m pytest tests/test_validators.py::test_reference_integrity_passes_when_targets_exist -v`
Expected: FAIL（无 `validate_references`）。

- [ ] **Step 3：实现 validate_references**

在 `content_store.py` 中 `validate_events` 之后新增：

```python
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
```

- [ ] **Step 4：运行测试通过**

Run: `python -m pytest tests/test_validators.py -v`
Expected: 全部 PASS。

- [ ] **Step 5：提交**

```bash
git add content_store.py tests/test_validators.py
git commit -m "feat: reference-integrity validator (next_event + skeleton nodes)"
```

---

### Task 3：把校验接入 _build（warm/reload 都校验，失败保留旧缓存）✅

**Files:**
- Modify: `content_store.py`
- Modify: `tests/test_content_store.py`

- [ ] **Step 1：追加测试——真实文件应通过校验；坏 events 让 reload 保留旧缓存**

在 `tests/test_content_store.py` 末尾追加：

```python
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
```

- [ ] **Step 2：运行确认失败**

Run: `python -m pytest tests/test_content_store.py::test_reload_with_invalid_events_keeps_old_cache -v`
Expected: FAIL（无 `_build_raw`，或校验未接入）。

- [ ] **Step 3：把校验接入 _build（拆出 _build_raw 便于测试注入）**

Modify `content_store.py`，把 `_build` 改为：

```python
def _build_raw():
    """只读文件，不校验（供测试注入）。"""
    return load_events(), _load_intrigue_scenes()


def _build():
    """读文件 + 校验。任何校验失败抛 ValueError，调用方据此保留旧缓存。"""
    events, scenes = _build_raw()
    validate_events(events)
    validate_references(events)
    return events, scenes
```

- [ ] **Step 4：运行全部测试**

Run: `python -m pytest tests/ -v`
Expected: 全部 PASS（含真实文件通过校验、坏内容 reload 保留旧缓存）。

> 若 `test_real_files_pass_validation` 失败：说明现网 events.yaml 有悬空 `next_event`/骨架引用或缺字段——这是真实内容缺陷，记录并先修内容文件，再继续。

- [ ] **Step 5：提交**

```bash
git add content_store.py tests/test_content_store.py
git commit -m "feat: enforce validation in _build (warm + reload fail-closed)"
```

---

## Phase 3：reload 端点 + 鉴权加固

### Task 1：就地加固 _require_admin_key（修 CR P1）✅

**Files:**
- Modify: `api.py`（`_require_admin_key`，原 ~664-671）
- Create: `tests/test_admin_auth.py`

- [ ] **Step 1：写测试（先失败）**

Create `tests/test_admin_auth.py`：

```python
from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def test_admin_analytics_rejects_wrong_key_via_header():
    r = client.get("/admin/analytics", headers={"X-ADMIN-KEY": "wrong"})
    assert r.status_code == 403


def test_admin_analytics_accepts_correct_key_via_header():
    # conftest 设了 ADMIN_ANALYTICS_KEY=test-admin-key
    r = client.get("/admin/analytics", headers={"X-ADMIN-KEY": "test-admin-key"})
    assert r.status_code == 200
```

- [ ] **Step 2：运行**

Run: `python -m pytest tests/test_admin_auth.py -v`
Expected: 视现状可能 PASS（功能已在），本步用于回归基线；若 `secrets` 比较未引入也不影响这两个断言。先确认当前行为。

- [ ] **Step 3：加固比较为常量时间**

确保 `api.py` 顶部已 `import secrets`（已有）。Modify `_require_admin_key`，把：

```python
    if provided != expected:
```
改为
```python
    if not secrets.compare_digest(str(provided or ""), str(expected)):
```

（保持原有 "未配置 key → 503" 的 fail-closed 分支不变。）

- [ ] **Step 4：运行测试**

Run: `python -m pytest tests/test_admin_auth.py -v`
Expected: PASS。

- [ ] **Step 5：提交**

```bash
git add api.py tests/test_admin_auth.py
git commit -m "fix: constant-time admin key comparison (CR P1)"
```

---

### Task 2：POST /admin/content/reload（single-flight + 线程池 + 限速）✅

**Files:**
- Modify: `api.py`（新增端点 + import）
- Create: `tests/test_reload_endpoint.py`

- [ ] **Step 1：写测试（先失败）**

Create `tests/test_reload_endpoint.py`：

```python
from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def test_reload_requires_admin_key():
    r = client.post("/admin/content/reload")
    assert r.status_code in (401, 403)


def test_reload_with_key_succeeds_and_refreshes():
    r = client.post("/admin/content/reload", headers={"X-ADMIN-KEY": "test-admin-key"})
    assert r.status_code == 200
    assert r.json().get("success") is True
```

- [ ] **Step 2：运行确认失败**

Run: `python -m pytest tests/test_reload_endpoint.py -v`
Expected: FAIL（404，端点不存在）。

- [ ] **Step 3：实现端点**

在 `api.py` 顶部确保有：

```python
from fastapi.concurrency import run_in_threadpool
```

新增模块级锁（放在 content 相关代码附近）：

```python
_content_reload_lock = asyncio.Lock()
```

新增端点（放在其它 `/admin` 路由附近）：

```python
@app.post("/admin/content/reload")
async def admin_content_reload(x_admin_key: Optional[str] = Header(None, alias="X-ADMIN-KEY")):
    _require_admin_key(None, x_admin_key)  # 仅接受 Header，不接受 query 参数
    if _content_reload_lock.locked():
        raise HTTPException(status_code=409, detail="内容正在重载，请稍候")
    async with _content_reload_lock:
        try:
            await run_in_threadpool(content_store.reload)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"内容重载失败：{exc}")
    return {"success": True, "message": "内容已重载"}
```

> `_require_admin_key(None, x_admin_key)`：第一个参数是 query key，传 None 表示不接受 query 来源（与 CR "仅 Header" 要求一致）。确认 `_require_admin_key` 签名为 `(key, x_admin_key)`；若其在 key 与 header 都为空时返回 403/401，则未带 key 的测试通过。

- [ ] **Step 4：运行测试**

Run: `python -m pytest tests/test_reload_endpoint.py -v`
Expected: PASS（无 key 被拒；带 key 重载成功）。

- [ ] **Step 5：全量回归**

Run: `python -m pytest tests/ -v`
Expected: 全绿。

- [ ] **Step 6：提交**

```bash
git add api.py tests/test_reload_endpoint.py
git commit -m "feat: POST /admin/content/reload (single-flight + threadpool + admin auth)"
```

---

### Task 3（可选 / YAGNI）：后台只读内容查看器 ⏭️ 已跳过（用户未要求；reload 端点已满足热更新核心需求）

> 仅当用户明确需要"在网页上看内容清单 + 一键重载按钮"时实施；否则跳过——reload 端点本身已满足热更新核心需求。

**Files:**
- Modify: `static/admin.html`（在现有统计后台加一个"内容"区块：调 `/admin/content/reload` 的按钮 + 调一个只读列表接口展示 title/scene_id）

- [ ] **Step 1：与用户确认是否需要**；需要则补一个 `GET /admin/content/list`（返回 `list_events()` 键 + `list_scenes()` 的 scene_id/title）只读接口及前端展示，并补 1 个端点测试。否则在计划中标记此任务为"已跳过（YAGNI）"。

---

## 自检（写计划后对照 spec）

- **覆盖**：§3.1 content_store（P1 T2）✓；§3.2 reload 端点（P3 T2）✓；§4.2 events 校验（P2 T1）✓；§4.3 引用完整性（P2 T2）✓；§4.4 默认场景去位置化（P1 T5）✓；§5 调用点迁移（P1 T4/T5）✓；§3.2 鉴权加固（P3 T1）✓；§10 黄金/快照测试（P1 T1/T2/T6）✓；§8 接缝（content_store 单一加载源）✓。
- **占位符**：无 TODO；可选 P3 T3 明确标注 YAGNI 条件。
- **类型/签名一致**：`list_events/get_event/list_scenes/get_scene/warm/reload/_build/_build_raw/validate_events/validate_references/DEFAULT_INTRIGUE_SCENE_ID/INTRIGUE_DECISION_MAKERS` 跨任务命名一致。
- **依赖方向**：content_store 不 import api.py（单向），无循环。
