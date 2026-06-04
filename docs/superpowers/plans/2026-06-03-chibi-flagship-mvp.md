# 赤壁旗舰入局 MVP 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把现有赤壁入局场景打磨成可验证"多立场决策有留存+付费意愿"的旗舰 MVP：数据驱动 3 结局 + 登录/内测码解锁 + 服务端分享卡 + 角色语音 + 验证漏斗埋点。

**Architecture:** 在 FastAPI 单文件 `api.py` 上扩展；新增两个单一职责模块 `share_card.py`(Pillow 合成) 与 `tts.py`(CosyVoice+缓存)，被 api.py 调用、互不依赖。解锁/分享/语音三者全 best-effort 降级，绝不阻断"决策→结局"主干。

**Tech Stack:** Python 3.11、FastAPI、qwen/阿里百炼(qwen + CosyVoice TTS)、Pillow、pytest + TestClient、原生静态前端。

**Spec:** `docs/superpowers/specs/2026-06-03-chibi-flagship-mvp-design.md`

---

## 文件结构
- `api.py` — 数据驱动结局；新接口 `/time_travel/unlock`、`/time_travel/share_card`、`/tts`；结局解锁检查；漏斗埋点 + 成本 tally。
- `share_card.py`（新）— 纯函数 `render_share_card(...)`，Pillow 合成 PNG。
- `tts.py`（新）— `synthesize(text, voice)` + 缓存 + 角色音色映射。
- `data/intrigue_scenes_batch_01.json` — 赤壁 3 主 branch 补 `ending`。
- `static/`：解锁/分享/语音前端；`static/fonts/`(CJK字体)、`static/images/`(名场面底图)、`static/audio/`+`static/images/share/`(运行时产物,gitignore)。
- `requirements.txt`：+`pillow`。
- `tests/`：各模块测试。

测试约定：`python -m pytest`（conda 环境）；`tests/conftest.py` 已设占位 env（含 `ADMIN_ANALYTICS_KEY=test-admin-key`）。

---

## Phase 1：结局收口（数据驱动 + 赤壁 3 ending）

### Task 1：`_intrigue_resolution_text` 支持数据驱动 ending（旧场景兼容）✅

**Files:** Modify `api.py`（`_intrigue_resolution_text`，~2191）；Test `tests/test_resolution.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_resolution.py`:
```python
import tests.conftest  # noqa: 设置占位 env
import api


def _scene(ending=None):
    branch = {"key": "ally_liubei_fight", "label": "联刘抗曹", "impact": "IMPACT文本"}
    if ending:
        branch["ending"] = ending
    return {
        "scene_id": "three_kingdoms_chibi_council",
        "user_role": {"name": "孙权"},
        "branch_key": "ally_liubei_fight",
        "branch_axes": [branch],
        "orthodox_history": "孙权联刘抗曹，赤壁退曹。",
        "player_plan": "联合刘备，命周瑜督水军拒曹。",
    }


def test_resolution_uses_branch_ending_when_present():
    text = api._intrigue_resolution_text(_scene(ending="江东与刘备合力，于赤壁以火攻破曹军"), "联合刘备拒曹")
    assert "江东与刘备合力" in text          # 用了 ending
    assert "正史中，" in text and "赤壁退曹" in text  # 锚定正史
    assert "孙权" in text                      # 用 user_role 名


def test_resolution_falls_back_to_impact_without_ending():
    text = api._intrigue_resolution_text(_scene(ending=None), "联合刘备拒曹")
    assert "正史中，" in text  # 仍锚定正史（回落 impact 路径）


def test_legacy_scene_unchanged():
    # 旧场景 qin_shaqiu_edict 无 ending，应仍走原硬编码分支
    cur = {"scene_id": "qin_shaqiu_edict", "branch_axes": [], "orthodox_history": "扶苏未死则秦或不同。",
           "hidden_truth": "诏书有诈。", "player_plan": "先验诏书真伪。"}
    text = api._intrigue_resolution_text(cur, "先验诏书真伪")
    assert "正史中，" in text
```

- [ ] **Step 2: 跑，确认失败**

Run: `python -m pytest tests/test_resolution.py -v`
Expected: `test_resolution_uses_branch_ending_when_present` FAIL（当前未读 ending，赤壁落通用兜底，不含 ending 文本）。

- [ ] **Step 3: 实现数据驱动分支**

在 `api.py` 的 `_intrigue_resolution_text` 中，定位到解析出 `branch`、`orthodox`、`plan` 之后、`if scene_id == "qin_shaqiu_edict":` **之前**，插入：
```python
    ending = str((branch or {}).get("ending") or "").strip()
    if ending:
        ruler = str((current.get("user_role") or {}).get("name") or "决策者")
        return (
            f"本局推演：{ruler}采纳了你的方案，{plan}。"
            f"{_trim_sentence_end(ending)}。"
            f"正史中，{orthodox}"
        )
```
（其余 scene_id 硬编码块与通用兜底保持不变 → 旧场景行为不变。）

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_resolution.py -v`
Expected: 3 passed。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_resolution.py
git commit -m "feat(intrigue): data-driven resolution ending (backward-compatible)"
```

### Task 2：赤壁 3 主 branch 补 `ending` 字段 ✅

**Files:** Modify `data/intrigue_scenes_batch_01.json`（`three_kingdoms_chibi_council` 的 branch_axes）；Test `tests/test_chibi_scene.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_chibi_scene.py`:
```python
import json, content_store


def _chibi():
    for s in content_store.list_scenes():
        if s["scene_id"] == "three_kingdoms_chibi_council":
            return s
    raise AssertionError("赤壁场景缺失")


def test_three_main_branches_have_ending():
    branches = {b["key"]: b for b in _chibi()["branch_axes"]}
    for key in ("ally_liubei_fight", "submit_to_cao", "defend_river_delay"):
        assert branches[key].get("ending"), f"{key} 缺 ending"
        assert len(branches[key]["ending"]) >= 20
```

- [ ] **Step 2: 跑，确认失败**

Run: `python -m pytest tests/test_chibi_scene.py -v`
Expected: FAIL（branch 暂无 ending）。

- [ ] **Step 3: 给 3 条 branch 加 ending**

编辑 `data/intrigue_scenes_batch_01.json` 中 `three_kingdoms_chibi_council` 的 branch_axes，给以下 3 条各加 `"ending"` 字段（锚定史实、"结局不可改写、过程可探索"基调）：
```json
{ "key": "ally_liubei_fight", "label": "联刘抗曹", "ending": "你下定决心联刘抗曹，命周瑜、程普督水军逆江而上。曹军远来疲敝、不习水战，又值疫病，孙刘联军于赤壁纵火大破之。江东转危为安，三分之势由此奠定——这正是史书所载的走向；而那些主降的声音，则被这一战彻底压下。" },
{ "key": "submit_to_cao", "label": "降曹保族", "ending": "你采纳张昭之议，遣使纳款于曹。短期内江东免于刀兵，但孙氏自立的根基迅速瓦解，江东豪族被纳入北方的政治安排，你从一方之主沦为受制于人的属臣。史书中孙权并未如此——正因他拒绝了这条看似稳妥、实则交出命运的路。" },
{ "key": "defend_river_delay", "label": "据江拖延", "ending": "你既不决战也不投降，凭长江天险据守观望。江东保住了一时的回旋余地，但曹军一旦在荆州站稳水师，压力将与日俱增，主动权悄然流失。正史里，孙权最终没有选择拖延，而是抓住战机联刘决战——犹豫往往比抉择更昂贵。" }
```

- [ ] **Step 4: 跑，确认通过（含热重载读到）**

Run: `python -m pytest tests/test_chibi_scene.py tests/test_resolution.py -v`
Expected: 全 passed（content_store 读到新 ending）。

- [ ] **Step 5: 提交**
```bash
git add data/intrigue_scenes_batch_01.json tests/test_chibi_scene.py
git commit -m "content(intrigue): add anchored endings to赤壁 3 main branches"
```

### Task 3：端到端快照（赤壁 3 结局各异且锚定正史）✅

**Files:** Test `tests/test_chibi_endings.py`

- [ ] **Step 1: 写测试**

Create `tests/test_chibi_endings.py`:
```python
import content_store, api


def _chibi():
    return next(s for s in content_store.list_scenes() if s["scene_id"] == "three_kingdoms_chibi_council")


def test_three_endings_distinct_and_anchored():
    scene = _chibi()
    texts = {}
    for b in scene["branch_axes"]:
        if b["key"] not in ("ally_liubei_fight", "submit_to_cao", "defend_river_delay"):
            continue
        cur = {"scene_id": scene["scene_id"], "user_role": {"name": "孙权"},
               "branch_key": b["key"], "branch_axes": scene["branch_axes"],
               "orthodox_history": scene["orthodox_history"], "player_plan": "（玩家方案）"}
        texts[b["key"]] = api._intrigue_resolution_text(cur, "（玩家方案）")
    assert len(set(texts.values())) == 3          # 三个结局互不相同
    for t in texts.values():
        assert "正史中，" in t                      # 都锚定正史
```

- [ ] **Step 2: 跑，确认通过**

Run: `python -m pytest tests/test_chibi_endings.py -v`
Expected: PASS。

- [ ] **Step 3: 提交**
```bash
git add tests/test_chibi_endings.py
git commit -m "test(intrigue): 赤壁 3 endings distinct + anchored snapshot"
```

---

## Phase 2：解锁墙 + 漏斗埋点

### Task 1：内测码配置 + 解锁判定 helper ✅

**Files:** Modify `api.py`（env 解析 + 新 helper，放在入局区附近）；Test `tests/test_unlock.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_unlock.py`:
```python
import importlib, os


def test_unlock_helper(monkeypatch):
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "alpha, beta")
    import api; importlib.reload(api)
    monkeypatch.setattr(api, "_get_user_by_token", lambda t: {"id": 1} if t else None)  # 模拟登录用户
    assert api._intrigue_unlocked(session={"unlocked": False}, token="", code="alpha") is True
    assert api._intrigue_unlocked(session={"unlocked": False}, token="", code="WRONG") is False
    assert api._intrigue_unlocked(session={"unlocked": True}, token="", code="") is True
    assert api._intrigue_unlocked(session={"unlocked": False}, token="some-logged-in-token", code="") is True
    importlib.reload(api)  # 复位
```

- [ ] **Step 2: 跑，确认失败**

Run: `python -m pytest tests/test_unlock.py -v`
Expected: FAIL（无 `_intrigue_unlocked`）。

- [ ] **Step 3: 实现**

在 `api.py` 配置区（其它 env 旁，~138）加：
```python
INTRIGUE_ACCESS_CODES = {c.strip() for c in os.environ.get("INTRIGUE_ACCESS_CODES", "").split(",") if c.strip()}
```
在入局 helper 区加：
```python
def _intrigue_unlocked(session: Dict, token: str = "", code: str = "") -> bool:
    """登录用户、已解锁会话、或有效内测码 任一即解锁。"""
    if session.get("unlocked"):
        return True
    if token and _get_user_by_token(token):
        return True
    if code and code.strip() in INTRIGUE_ACCESS_CODES:
        return True
    return False
```

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_unlock.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_unlock.py
git commit -m "feat(intrigue): unlock helper (login / beta code / session flag)"
```

### Task 2：`POST /time_travel/unlock` 接口 ✅

**Files:** Modify `api.py`（新接口 + 请求模型）；Test `tests/test_unlock_endpoint.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_unlock_endpoint.py`:
```python
import importlib, os
from fastapi.testclient import TestClient


def test_unlock_endpoint(monkeypatch):
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "letmein")
    import api; importlib.reload(api)
    client = TestClient(api.app)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    bad = client.post("/time_travel/unlock", json={"session_id": sid, "code": "nope"})
    assert bad.json()["success"] is False
    ok = client.post("/time_travel/unlock", json={"session_id": sid, "code": "letmein"})
    assert ok.json()["success"] is True
    importlib.reload(api)
```

- [ ] **Step 2: 跑，确认失败** — 404。

Run: `python -m pytest tests/test_unlock_endpoint.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

在 `api.py` 模型区加：
```python
class TimeTravelUnlockRequest(BaseModel):
    session_id: str
    code: Optional[str] = ""
```
在入局路由附近加：
```python
@app.post("/time_travel/unlock")
async def time_travel_unlock(req: TimeTravelUnlockRequest,
                             authorization: Optional[str] = Header(None),
                             x_auth_token: Optional[str] = Header(None, alias="X-AUTH-TOKEN"),
                             x_client_id: Optional[str] = Header(None, alias="X-CLIENT-ID")):
    session = _get_travel_session(req.session_id)
    token = _get_auth_token(authorization, x_auth_token)
    if _intrigue_unlocked(session, token=token, code=req.code or ""):
        session["unlocked"] = True
        _safe_record_analytics("time_travel", x_client_id or "unknown_player",
                               session.get("payload", {}).get("title", "入局"), "", "intrigue_unlock")
        return {"success": True}
    return {"success": False, "hint": "请登录或输入有效内测码解锁完整结局。"}
```

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_unlock_endpoint.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_unlock_endpoint.py
git commit -m "feat(intrigue): POST /time_travel/unlock (code/login)"
```

### Task 3：结局 gating（未解锁返回 locked）+ complete 埋点 ✅

**Files:** Modify `api.py`（talk 决策路径，~2620-2640；以及 ~1780 视觉决策路径）；Test `tests/test_resolution_gating.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_resolution_gating.py`:
```python
import importlib
from fastapi.testclient import TestClient


def test_decision_locked_without_unlock(monkeypatch):
    monkeypatch.setenv("INTRIGUE_ACCESS_CODES", "code1")
    import api; importlib.reload(api)
    client = TestClient(api.app)
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    # 未解锁直接拍板 → 期望 locked，不出结局
    r = client.post("/time_travel/talk", json={"session_id": sid, "message": "我意已决，按当前判断拍板执行。"})
    body = r.json()
    assert body.get("locked") is True
    # 解锁后再拍板 → 出结局
    client.post("/time_travel/unlock", json={"session_id": sid, "code": "code1"})
    r2 = client.post("/time_travel/talk", json={"session_id": sid, "message": "我意已决，按当前判断拍板执行。"})
    assert r2.json().get("locked") is not True
    importlib.reload(api)
```

- [ ] **Step 2: 跑，确认失败** — 当前无 gating，locked 不存在。

Run: `python -m pytest tests/test_resolution_gating.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现 gating**

在 `time_travel/talk` 路由内、**调用 `_intrigue_resolution_text` 之前**（~2628 附近，`_intrigue_is_player_decision` 为真的分支里），加解锁检查。先确认 talk 路由已接收 `authorization`/`x_auth_token` Header（没有则加形参，仿 unlock）。插入：
```python
        token = _get_auth_token(authorization, x_auth_token)
        if not _intrigue_unlocked(session, token=token, code=""):
            return {"success": True, "session_id": req.session_id, "locked": True,
                    "hint": "拍板结局需登录或输入内测码解锁。", "ended": False}
        # —— 已解锁，正常出结局 ——
        resolution_text = _intrigue_resolution_text(current, player_plan)
        _safe_record_analytics("time_travel", player_id, current.get("title", "入局"), "", "intrigue_complete")
```
对 ~1780 的视觉决策路径同样处理（同一解锁判定 + complete 埋点）。

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_resolution_gating.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_resolution_gating.py
git commit -m "feat(intrigue): gate ending behind unlock + intrigue_complete event"
```

### Task 4：单局成本 tally（best-effort）✅

**Files:** Modify `api.py`（session 累计 + complete 时记录）；Test `tests/test_cost_tally.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_cost_tally.py`:
```python
import api


def test_cost_tally_accumulates():
    session = {"cost": {"model_calls": 0, "tts_chars": 0}}
    api._intrigue_add_cost(session, model_calls=1, tts_chars=120)
    api._intrigue_add_cost(session, model_calls=2, tts_chars=30)
    assert session["cost"]["model_calls"] == 3
    assert session["cost"]["tts_chars"] == 150
```

- [ ] **Step 2: 跑，确认失败**

Run: `python -m pytest tests/test_cost_tally.py -v`
Expected: FAIL（无 `_intrigue_add_cost`）。

- [ ] **Step 3: 实现**

在 `api.py` 入局 helper 区加：
```python
def _intrigue_add_cost(session: Dict, model_calls: int = 0, tts_chars: int = 0) -> None:
    cost = session.setdefault("cost", {"model_calls": 0, "tts_chars": 0})
    cost["model_calls"] += int(model_calls)
    cost["tts_chars"] += int(tts_chars)
```
并在 talk/choose 每次成功调用 `_call_travel_model` 后 `_intrigue_add_cost(session, model_calls=1)`；在 `intrigue_complete` 埋点处把成本写入 detail：
```python
        _cost = session.get("cost", {})
        _safe_record_analytics("time_travel", player_id, current.get("title", "入局"),
                               "", f"intrigue_complete|calls={_cost.get('model_calls',0)}|tts={_cost.get('tts_chars',0)}")
```

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_cost_tally.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_cost_tally.py
git commit -m "feat(intrigue): per-session cost tally recorded on complete"
```

---

## Phase 3：分享卡（服务端 Pillow）

### Task 1：加 Pillow 依赖 + 打包 CJK 字体 + 名场面底图 ✅

**Files:** Modify `requirements.txt`；新增 `static/fonts/`、`static/images/chibi-share-bg.png`

- [ ] **Step 1: 加依赖并安装**

`requirements.txt` 追加 `pillow`。Run: `pip install pillow`（conda 环境已可能有；确保可 `python -c "import PIL"`）。

- [ ] **Step 2: 放置 CJK 字体**

下载思源黑体/Noto Sans CJK 的一个 `.otf`/`.ttf` 到 `static/fonts/NotoSansCJKsc-Regular.otf`（若系统已有 `/System/Library/Fonts/PingFang.ttc` 可临时用，但**生产要打包字体**，故放入仓库）。验证：`python -c "from PIL import ImageFont; ImageFont.truetype('static/fonts/NotoSansCJKsc-Regular.otf', 40)"` 不报错。

- [ ] **Step 3: 生成名场面底图（gpt-image-2 / codex）**

Run:
```bash
bash ~/.claude/skills/gpt-image-2/scripts/gen.sh \
  --prompt "中国历史题材黑金暗红色调，电影级，赤壁战前江东朝议大殿全景作为分享卡背景，下方留出大片暗色空间放文字，无文字水印" \
  --out /Users/shuyizhang/Documents/code/history-app/static/images/chibi-share-bg.png
```
验证文件存在且为 PNG。

- [ ] **Step 4: 提交（字体+底图+依赖）**
```bash
git add requirements.txt static/fonts/ static/images/chibi-share-bg.png
git commit -m "chore(share): add pillow, bundle CJK font + 赤壁 share background"
```

### Task 2：`share_card.py` 渲染纯函数 ✅

**Files:** Create `share_card.py`；Test `tests/test_share_card.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_share_card.py`:
```python
import os, share_card


def test_render_share_card_writes_png(tmp_path):
    out = tmp_path / "card.png"
    ok = share_card.render_share_card(
        out_path=str(out),
        bg_path="static/images/chibi-share-bg.png",
        font_path="static/fonts/NotoSansCJKsc-Regular.otf",
        role_name="孙权", branch_label="联刘抗曹",
        verdict="江东与刘备合力，于赤壁以火攻破曹军。",
        scene_title="赤壁战前的江东朝议",
    )
    assert ok is True
    data = out.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"   # PNG magic
    assert len(data) > 5000


def test_render_returns_false_on_bad_bg(tmp_path):
    ok = share_card.render_share_card(
        out_path=str(tmp_path / "x.png"), bg_path="nope.png",
        font_path="static/fonts/NotoSansCJKsc-Regular.otf",
        role_name="孙权", branch_label="联刘抗曹", verdict="...", scene_title="...")
    assert ok is False
```

- [ ] **Step 2: 跑，确认失败** — 无模块。

Run: `python -m pytest tests/test_share_card.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现 `share_card.py`**

Create `share_card.py`:
```python
# share_card.py —— 入局结局分享卡渲染（Pillow，纯函数，单一职责）
import textwrap
from PIL import Image, ImageDraw, ImageFont


def render_share_card(out_path: str, bg_path: str, font_path: str,
                      role_name: str, branch_label: str, verdict: str,
                      scene_title: str) -> bool:
    """把名场面底图+玩家身份+抉择+结局史评合成 PNG。失败返回 False（不抛）。"""
    try:
        img = Image.open(bg_path).convert("RGB")
        W, H = img.size
        draw = ImageDraw.Draw(img)
        gold = (212, 175, 55)
        white = (240, 235, 225)
        f_title = ImageFont.truetype(font_path, max(28, W // 24))
        f_role = ImageFont.truetype(font_path, max(24, W // 30))
        f_body = ImageFont.truetype(font_path, max(20, W // 38))
        # 半透明压暗下半部分，保证文字可读
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rectangle([0, int(H * 0.58), W, H], fill=(0, 0, 0, 150))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        y = int(H * 0.62)
        draw.text((int(W * 0.06), y), scene_title, font=f_title, fill=gold); y += f_title.size + 14
        draw.text((int(W * 0.06), y), f"我以{role_name}身份：{branch_label}", font=f_role, fill=white); y += f_role.size + 16
        for line in textwrap.wrap(verdict, width=max(14, W // 36)):
            draw.text((int(W * 0.06), y), line, font=f_body, fill=white); y += f_body.size + 8
        draw.text((int(W * 0.06), H - f_body.size - 16), "时空印证系统 · 入局", font=f_body, fill=gold)
        img.save(out_path, "PNG")
        return True
    except Exception:
        return False
```

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_share_card.py -v`
Expected: PASS（生成合法 PNG；坏底图返回 False）。

- [ ] **Step 5: 提交**
```bash
git add share_card.py tests/test_share_card.py
git commit -m "feat(share): share_card.py Pillow renderer (best-effort)"
```

### Task 3：`POST /time_travel/share_card` 接口 + gitignore 产物 ✅

**Files:** Modify `api.py`、`.gitignore`；Test `tests/test_share_card_endpoint.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_share_card_endpoint.py`:
```python
from fastapi.testclient import TestClient
import api

client = TestClient(api.app)


def test_share_card_endpoint_returns_url_or_text():
    sid = client.post("/time_travel/start", json={}).json()["session_id"]
    r = client.post("/time_travel/share_card",
                    json={"session_id": sid, "branch_key": "ally_liubei_fight"})
    assert r.status_code == 200
    body = r.json()
    assert body.get("url") or body.get("text")   # 成功给 url；降级给 text
```

- [ ] **Step 2: 跑，确认失败** — 404。

Run: `python -m pytest tests/test_share_card_endpoint.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

`.gitignore` 追加：
```
static/images/share/
static/audio/
```
`api.py` 顶部加 `import share_card`、`import uuid`（若无）。模型区加：
```python
class ShareCardRequest(BaseModel):
    session_id: str
    branch_key: Optional[str] = ""
```
接口：
```python
SHARE_DIR = Path("static/images/share").resolve()

@app.post("/time_travel/share_card")
async def time_travel_share_card(req: ShareCardRequest, x_client_id: Optional[str] = Header(None, alias="X-CLIENT-ID")):
    session = _get_travel_session(req.session_id)
    current = session["payload"]
    branches = {b.get("key"): b for b in current.get("branch_axes", [])}
    branch = branches.get(req.branch_key) or branches.get(current.get("branch_key")) or {}
    label = str(branch.get("label") or "我的抉择")
    verdict = _trim_sentence_end(str(branch.get("ending") or branch.get("impact") or "").split("。")[0])
    role = str((current.get("user_role") or {}).get("name") or "决策者")
    title = str(current.get("title") or "入局")
    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4().hex}.png"
    out = str(SHARE_DIR / fname)
    ok = share_card.render_share_card(out_path=out, bg_path="static/images/chibi-share-bg.png",
            font_path="static/fonts/NotoSansCJKsc-Regular.otf",
            role_name=role, branch_label=label, verdict=verdict or "（推演结局）", scene_title=title)
    _safe_record_analytics("time_travel", x_client_id or "unknown_player", title, "", "intrigue_share")
    if ok:
        return {"success": True, "url": f"/static/images/share/{fname}"}
    return {"success": True, "url": None, "text": f"我以{role}身份：{label}。{verdict}"}
```

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_share_card_endpoint.py -v` 然后 `python -m pytest tests/ -q`
Expected: PASS，全量绿。

- [ ] **Step 5: 提交**
```bash
git add api.py .gitignore tests/test_share_card_endpoint.py
git commit -m "feat(share): POST /time_travel/share_card + intrigue_share event"
```

### Task 4：前端结局卡 + 分享按钮 ✅

**Files:** Modify `static/js/app.js`、`static/index.html`、`static/css/styles.css`

- [ ] **Step 1: 结局展示后调分享卡接口**

在 `static/js/app.js` 入局结局渲染处（结局文本展示后），加一个"生成分享卡"按钮，点击调：
```javascript
async function generateShareCard(sessionId, branchKey) {
  const res = await fetch('/time_travel/share_card', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, branch_key: branchKey || '' }),
  });
  const data = await res.json();
  const box = document.getElementById('share-card-box');
  box.replaceChildren();  // 清空，避免 innerHTML 注入
  if (data.url) {
    const img = document.createElement('img');
    img.src = data.url; img.alt = '结局分享卡';
    img.style.maxWidth = '100%'; img.style.borderRadius = '8px';
    const tip = document.createElement('p');
    tip.className = 'share-tip'; tip.textContent = '长按图片保存，分享到朋友圈/小红书';
    box.append(img, tip);
  } else {
    box.textContent = data.text || '分享卡生成失败，可稍后重试。';
  }
}
// 安全：用 createElement + textContent / img.src 构造，绝不用 innerHTML 拼接服务端返回值。
```

- [ ] **Step 2: 加容器与按钮 DOM**

在 `static/index.html` 入局视觉面板结局区加：`<div id="share-card-box"></div>` 和触发按钮（绑定 `generateShareCard`）。更新 `app.js?v=` 缓存版本号。

- [ ] **Step 3: 手动验证（serve）**

启动后访问入局走到结局，点"生成分享卡"，确认图片渲染、含身份/抉择/史评/水印。
Run（本地）：`docker compose up -d` 后浏览器 `http://localhost:8002/#time-travel-dev`。
Expected: 结局后能生成并显示分享卡图片。

- [ ] **Step 4: 提交**
```bash
git add static/js/app.js static/index.html static/css/styles.css
git commit -m "feat(share): 前端结局分享卡生成与展示"
```

---

## Phase 4：语音（CosyVoice + 缓存）

### Task 1：`tts.py` 合成 + 缓存（角色音色映射）

**Files:** Create `tts.py`；Test `tests/test_tts.py`

- [ ] **Step 1: 写失败测试（mock 掉真实合成，只验缓存与降级）**

Create `tests/test_tts.py`:
```python
import tts


def test_voice_map_has_roles():
    for role in ("旁白", "孙权", "周瑜", "张昭", "鲁肃"):
        assert role in tts.VOICE_MAP


def test_cache_key_stable():
    a = tts.cache_key("你好", "孙权")
    b = tts.cache_key("你好", "孙权")
    assert a == b and a.endswith(".mp3")


def test_synthesize_returns_none_on_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(tts, "_call_cosyvoice", lambda text, voice: (_ for _ in ()).throw(RuntimeError("net")))
    monkeypatch.setattr(tts, "AUDIO_DIR", tmp_path)
    assert tts.synthesize("曹操势大，不可轻敌。", "周瑜") is None  # 失败降级 None，不抛
```

- [ ] **Step 2: 跑，确认失败** — 无模块。

Run: `python -m pytest tests/test_tts.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现 `tts.py`**

Create `tts.py`:
```python
# tts.py —— 阿里百炼 CosyVoice 语音合成 + 文件缓存（单一职责，best-effort）
import hashlib, os
from pathlib import Path
import httpx

AUDIO_DIR = Path("static/audio").resolve()
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
# 角色 → CosyVoice 音色（可按实际可用音色调整）
VOICE_MAP = {
    "旁白": "longxiaochun", "孙权": "longwan", "周瑜": "longcheng",
    "张昭": "longshu", "鲁肃": "longhua",
}
_TTS_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"


def cache_key(text: str, voice: str) -> str:
    h = hashlib.sha256(f"{voice}\x00{text}".encode("utf-8")).hexdigest()[:24]
    return f"{h}.mp3"


def _call_cosyvoice(text: str, voice: str) -> bytes:
    """调 CosyVoice 返回音频字节。具体响应字段以 DashScope 文档为准；失败抛异常。"""
    headers = {"Authorization": f"Bearer {DASHSCOPE_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": "cosyvoice-v1", "input": {"text": text}, "parameters": {"voice": voice}}
    r = httpx.post(_TTS_URL, headers=headers, json=payload, timeout=30)
    r.raise_for_status()
    audio_url = r.json()["output"]["audio"]["url"]   # 按文档取音频 URL
    return httpx.get(audio_url, timeout=30).content


def synthesize(text: str, role: str) -> str | None:
    """文本→（缓存命中直返 / 未命中合成存缓存）→ 返回 web 路径；失败返回 None。"""
    try:
        voice = VOICE_MAP.get(role, VOICE_MAP["旁白"])
        AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        fname = cache_key(text, voice)
        fpath = AUDIO_DIR / fname
        if not fpath.exists():
            fpath.write_bytes(_call_cosyvoice(text, voice))
        return f"/static/audio/{fname}"
    except Exception:
        return None
```

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_tts.py -v`
Expected: PASS。

> 注：`_call_cosyvoice` 的响应字段须对照 DashScope CosyVoice 文档核实（音频是 URL 还是 base64）。本任务用 mock 验证缓存/降级逻辑；真实联调在 Task 4 手动验证。

- [ ] **Step 5: 提交**
```bash
git add tts.py tests/test_tts.py
git commit -m "feat(tts): tts.py CosyVoice synth + file cache (best-effort)"
```

### Task 2：`POST /tts` 接口 + 动态追问字数上限

**Files:** Modify `api.py`；Test `tests/test_tts_endpoint.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_tts_endpoint.py`:
```python
import importlib
from fastapi.testclient import TestClient
import api, tts

client = TestClient(api.app)


def test_tts_endpoint_graceful(monkeypatch):
    # 合成失败时端点仍 200，audio_url 为 None
    monkeypatch.setattr(tts, "synthesize", lambda text, role: None)
    r = client.post("/tts", json={"text": "曹操势大。", "role": "周瑜"})
    assert r.status_code == 200
    assert r.json()["audio_url"] is None


def test_tts_endpoint_truncates_long(monkeypatch):
    captured = {}
    monkeypatch.setattr(tts, "synthesize", lambda text, role: captured.setdefault("len", len(text)) or "/static/audio/x.mp3")
    client.post("/tts", json={"text": "字" * 500, "role": "孙权"})
    assert captured["len"] <= api.TTS_MAX_CHARS
```

- [ ] **Step 2: 跑，确认失败** — 404 / 无 `TTS_MAX_CHARS`。

Run: `python -m pytest tests/test_tts_endpoint.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

`api.py` 顶部 `import tts`；配置区加 `TTS_MAX_CHARS = int(os.environ.get("TTS_MAX_CHARS", "180"))`。模型区加：
```python
class TtsRequest(BaseModel):
    text: str
    role: Optional[str] = "旁白"
```
接口：
```python
@app.post("/tts")
async def tts_endpoint(req: TtsRequest):
    text = (req.text or "").strip()[:TTS_MAX_CHARS]
    if not text:
        return {"audio_url": None}
    url = await run_in_threadpool(tts.synthesize, text, req.role or "旁白")
    return {"audio_url": url}
```
（确保顶部已 `from fastapi.concurrency import run_in_threadpool`。）

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_tts_endpoint.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_tts_endpoint.py
git commit -m "feat(tts): POST /tts with char cap + threadpool"
```

### Task 3：固定台词预生成（开场/结局）

**Files:** Modify `api.py`（一个预热函数，启动或 reload 时调）；Test `tests/test_tts_pregen.py`

- [ ] **Step 1: 写失败测试**

Create `tests/test_tts_pregen.py`:
```python
import api, tts


def test_pregenerate_calls_synthesize(monkeypatch):
    calls = []
    monkeypatch.setattr(tts, "synthesize", lambda text, role: calls.append((role, text)) or "/static/audio/x.mp3")
    scene = {"openings": [{"speaker": "周瑜", "text": "曹操虽众，远来疲敝。"},
                          {"speaker": "张昭", "text": "曹公挟天子，不如迎之。"}],
             "branch_axes": [{"key": "ally_liubei_fight", "ending": "赤壁火攻破曹。"}]}
    api._pregenerate_intrigue_audio(scene)
    speakers = {c[0] for c in calls}
    assert "周瑜" in speakers and "张昭" in speakers   # 开场预生成
    assert any("赤壁火攻" in c[1] for c in calls)        # 结局预生成
```

- [ ] **Step 2: 跑，确认失败** — 无函数。

Run: `python -m pytest tests/test_tts_pregen.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**
```python
def _pregenerate_intrigue_audio(scene: Dict) -> None:
    """对固定台词（开场陈述、结局）预生成并缓存音频。best-effort。"""
    try:
        for op in scene.get("openings", []) or []:
            if op.get("text"):
                tts.synthesize(str(op["text"]), str(op.get("speaker") or "旁白"))
        for b in scene.get("branch_axes", []) or []:
            if b.get("ending"):
                tts.synthesize(str(b["ending"]), "旁白")
    except Exception:
        pass
```
（可在 `time_travel/start` 首次进入赤壁时后台触发，或留作运维脚本调用——MVP 阶段在 start 里 `run_in_threadpool` 触发一次即可。）

- [ ] **Step 4: 跑，确认通过**

Run: `python -m pytest tests/test_tts_pregen.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**
```bash
git add api.py tests/test_tts_pregen.py
git commit -m "feat(tts): pre-generate fixed-line audio (openings + endings)"
```

### Task 4：对话/结局响应附 audio_url + 前端播放/静音 + 真实联调

**Files:** Modify `api.py`（dialogue/resolution 响应附 audio_url）、`static/js/app.js`、`static/index.html`

- [ ] **Step 1: 后端响应附 audio_url（best-effort）**

在大臣发言/结局返回的消息结构里，为每条文本补 `audio_url`（命中缓存或实时合成）：在组装单条消息处加
```python
        msg["audio_url"] = await run_in_threadpool(tts.synthesize, msg["text"], msg.get("speaker", "旁白"))
```
（失败为 None 不影响文本。）

- [ ] **Step 2: 前端播放 + 静音开关**

`static/js/app.js`：渲染每条入局消息时，若 `audio_url` 存在则自动播放（队列串行，不打断打字机）；加全局静音按钮（localStorage 记忆），静音时不请求/播放。更新 `app.js?v=` 版本号。
```javascript
let muted = localStorage.getItem('intrigue_muted') === '1';
function playLine(url) { if (muted || !url) return Promise.resolve();
  return new Promise(r => { const a = new Audio(url); a.onended = a.onerror = r; a.play().catch(r); }); }
```

- [ ] **Step 3: 真实联调（需要真实 DASHSCOPE_API_KEY）**

确认 `.env` 有真实 `DASHSCOPE_API_KEY`，按 DashScope CosyVoice 文档核实 `tts._call_cosyvoice` 的响应字段（URL/base64），本地走一遍赤壁入局，确认大臣发言有配音、静音开关生效、失败时降级纯文字不卡。
Run（本地）：`docker compose up -d` → `http://localhost:8002/#time-travel-dev`。
Expected: 大臣发言可听到不同音色；关闭语音后纯文字正常。

> 若 CosyVoice 响应字段与 Task 1 假设不符，在此修正 `_call_cosyvoice` 并补一条针对真实字段的解析单测。

- [ ] **Step 4: 提交**
```bash
git add api.py static/js/app.js static/index.html
git commit -m "feat(tts): attach audio_url to intrigue messages + frontend playback/mute"
```

---

## 自检（写计划后对照 spec）

- **覆盖**：§4.1 数据驱动结局(P1 T1/T2/T3)✓；§4.4 解锁墙(P2 T1/T2/T3)✓；§4.5 埋点 complete/unlock/share + 成本 tally(P2 T3/T4, P3 T3)✓；§4.2 分享卡(P3 全)✓；§4.3 语音(P4 全)✓；出图(P3 T1 S3)✓。
- **占位符**：无 TODO；唯一外部不确定是 CosyVoice 响应字段，已在 P4 T1/T4 显式标注"对照文档核实并补测"，非占位。
- **类型/签名一致**：`_intrigue_unlocked(session,token,code)`、`_intrigue_add_cost(session,model_calls,tts_chars)`、`share_card.render_share_card(out_path,bg_path,font_path,role_name,branch_label,verdict,scene_title)`、`tts.synthesize(text,role)`/`tts.cache_key(text,voice)`/`tts.VOICE_MAP`/`tts.AUDIO_DIR`/`api.TTS_MAX_CHARS` 跨任务一致。
- **降级不阻断主干**：解锁 locked 是正常返回；分享卡/TTS 失败均 best-effort 返回 None/text。
- **产物 gitignore**：`static/audio/`、`static/images/share/`（P3 T3）。
