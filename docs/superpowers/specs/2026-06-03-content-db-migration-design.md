# 内容动态加载设计：文件=SOT → 内存缓存 → 热重载（DB 留接缝）

- 状态：设计 v2（经 CR 修订），待用户终审
- 日期：2026-06-03
- 作者：Claude（与 tim 协作）
- 相关：本地 Docker stack（PR #2）、auth P0 修复（PR #1）

## 0. 设计取舍记录（为什么不是 DB 方案）

初版（v1）设计把内容迁入 Postgres（JSONB）+ 部署期 sync + 后台 CRUD。经多视角 CR 后**改为 Variant A：不为内容引入 DB**。

决定性理由（CR §4，已对照代码核实）：

- 运行时真需求只有一条——**改内容不重启**；它由"内存缓存 + reload 端点重跑现有 loader"即可满足（读文件 <1 秒）。
- spec 未列出任何**真需要 SQL 的查询**；按 key/顺序 get/list 用纯 dict/list 原生即可。
- git 已是 SOT；DB 的主要独有价值（跨进程一致性）被"单进程 / 不做多 worker"前提排除。
- v1 引入 DB 会带来 M1(阻塞事件循环)/M5(fallback 未校验)/M6(哈希)/M7(事务)/M8(缓存一致) 等一连串风险，**全部源自 DB 派生层**，去掉即消失。

**何时再上 DB**：当出现真实查询需求，或 **UGC（用户生成内容）**——UGC 内容没有 repo 文件、SOT 只能是可写的 DB。届时作为独立 spec 重新设计，且 schema 带 `source`（`repo` vs `ugc`）判别符，让本设计的访问层接缝无缝接入（见 §8）。当前 UGC 为"以后也许"，不提前付费。

## 1. 背景与目标

内容（历史事件 + 入局场景）当前在 **import 时一次性加载进全局变量**：

- `events.yaml`（261KB）→ `load_data.py:load_events()` → `EVENTS_DB`
- `data/intrigue_scenes*.json` → `api.py:_load_intrigue_scenes()` → `INTRIGUE_SCENES`

问题：加新/改内容必须**重启进程**；15+ 处代码直接 `EVENTS_DB[...]`/`INTRIGUE_SCENES[...]` 耦合在加载方式上。

目标：
1. 改内容**不重启即生效**（热重载）。
2. 文件保持 SOT（git 可 review/回滚/AI 批量生成）。
3. 访问层与加载方式解耦，**将来 DB/UGC 可零改动下游接入**。
4. 顺手修 CR 指出的、与存储无关的内容模型缺陷（M2/M3/M4）。

## 2. 架构

```
repo 文件 (SOT, git)  ──启动预热 / reload 时重读──>  内存缓存 (dict + list)  ──访问层──>  运行时
events.yaml                                          原子 rebind                get_/list_*
intrigue_scenes*.json                                                          （同步、纯结构）
```

无 DB 参与内容。DB 仍只用于已有的统计/鉴权。

## 3. 组件

### 3.1 内容存取模块 `content_store`（新增，独立文件）
把"加载 + 校验 + 缓存 + 访问"收拢到一个小模块，作为**唯一接缝**（将来换 DB/UGC 只改这里）。

- 模块级缓存（两个变量）：`_events_cache: dict | None`、`_scenes_cache: list | None`。
- `_build() -> (events_dict, scenes_list)`：复用 `load_events()` + `_load_intrigue_scenes()` 读文件 → 跑校验（§4）→ 返回构建好的结构。**不原地改活缓存**。
- **启动预热**：FastAPI startup 事件里调用一次，同步填充缓存（events 仅 261KB，全量入内存可接受）。稳态纯内存，访问无 miss、不触磁盘。
- 访问层（**同步**，返回纯结构，兼容现有同步调用点）：
  - `list_events() -> dict`：返回当前缓存 dict（支持 `name in ...`、`[name]` miss 抛 KeyError、`.items()`、`.values()`，与旧 `EVENTS_DB` 行为一致）。
  - `get_event(name) -> dict | None`
  - `list_scenes() -> list`：返回当前缓存 list，**顺序 = `_load_intrigue_scenes()` 拼接顺序**（base → sorted glob）。
  - `get_scene(scene_id) -> dict | None`：按 scene_id 键查找。
- `reload() `：在锁内重跑 `_build()`，成功后**原子 rebind** 两个缓存变量（指针交换，单进程 GIL 下安全），失败则保留旧缓存并抛错。访问函数每次读当前绑定，故 reload 后立即生效、无半填充窗口。

### 3.2 `POST /admin/content/reload`（热重载端点）
- 作用：触发 `content_store.reload()`。
- **阻塞处理**：`_build()` 含 261KB YAML 解析 + per-scene `re.compile` 校验，是同步 CPU/IO 工作；端点为 async，须 `await run_in_threadpool(content_store.reload)`，避免阻塞事件循环。
- **single-flight**：进程级锁，重入的并发 reload 直接返回 409，防惊群。
- **鉴权加固**（CR）：复用 `ADMIN_ANALYTICS_KEY`，但用 `secrets.compare_digest` 常量时间比较、**仅接受 Header 不接受 query 参数**、加 `check_rate_limit`。建议**就地加固 `_require_admin_key`**（`api.py:669` 现为裸 `!=`），让现有 analytics 端点一并受益，而非为 reload 分叉。
- **不接受任何路径参数**：reload 固定走 loader 的固定路径，杜绝路径遍历。

### 3.3 校验器（§4 详述）

## 4. 校验与内容模型修复（CR 必修项，与存储无关）

校验在**每次加载/reload 时跑**（启动预热与 reload 共用 `_build()`，因此 fallback/dev 改文件也必经校验；解决 CR-M5）。校验失败 → 整体中止、保留旧缓存、大声报错。

### 4.1 入局场景校验（复用 + 收紧）
- 复用现有 `_validate_intrigue_scenes()`。

### 4.2 历史事件校验（新增，schema-aware）— 修 CR-M4
`EVENTS_DB` 是**异构**的：既有真事件（含 `title`/`story`/`characters`），也有 `summary_type=='dynasty_skeleton'` 的骨架摘要行（消费于 `api.py:3223-3231`，骨架无事件字段）。校验器须：
- `summary_type=='dynasty_skeleton'`：跳过事件字段检查，改校验 `skeleton_nodes` 为 `list[{event,...}]`、`nav_type`/`nav_title` 形状（`api.py:3253`）。
- 否则按事件校验：`title`、`story`、`characters`（且 `characters` 为 list，`api.py:2934` 依赖）。

### 4.3 引用完整性校验（新增）— 修 CR-M3
- 每个事件的 `next_event` 目标（events.yaml 共 55 处）必须解析到一个存在的事件键。
- 每个 `dynasty_skeleton.skeleton_nodes[].event`（4 个骨架）必须解析到存在的事件键。
- 任一悬空引用 → 校验失败（按"整体中止"哲学），避免导航静默断裂。

### 4.4 默认场景去位置化 — 修 CR-M2（BLOCKING）
- 现状：`_travel_default_payload()` 用 `INTRIGUE_SCENES[1]`（`api.py:1568`）——硬编码"第二个场景"为语义默认；`_pick_intrigue_scene` 用 `INTRIGUE_SCENES[seed % len]`（`api.py:1366`）。
- 改法：把 `[1]` 默认改为**按显式 scene_id 键查找** `get_scene("han_baideng_court")`（即当前 `INTRIGUE_SCENES[1]`=「白登之后的朝议」，提为模块常量 `DEFAULT_INTRIGUE_SCENE_ID`），使其不随顺序/数量漂移。
- `_pick_intrigue_scene` 继续用 `list_scenes()` 的 `seed % len`，但由 §3.1 保证顺序/长度与文件加载一致。

## 5. 调用点迁移

机械替换（保持数据形状）：
- `EVENTS_DB` → `content_store.list_events()`（dict 行为一致，`in`/`[]`/`.items()`/`.values()` 零额外改动）。
- `INTRIGUE_SCENES` → `content_store.list_scenes()`。
- `INTRIGUE_SCENES[1]` 默认 → `content_store.get_scene(DEFAULT_INTRIGUE_SCENE_ID)`（=`han_baideng_court`，§4.4）。
- `INTRIGUE_SCENES_VALID = _validate_intrigue_scenes(...)`（import 时校验）→ 移入 `_build()`。
- `load_data.py` 的 `EVENTS_DB = load_events()` 不再被 `api.py` 直接 import 使用（改经 content_store）；保留 `load_events()` 函数供 content_store 复用。

KeyError-vs-None 契约：`list_events()` 返回真 dict（miss `[]` 抛 KeyError，配合现有 `name not in ...` 判断，`api.py:2932/3193/3323/3343`）；`get_*` 返回 None 留给新代码。

## 6. 数据流

- **启动**：FastAPI startup → `content_store` 预热（读文件+校验+填缓存）。
- **请求**：路由调 `list_events()[name]` / `get_scene(id)` → 纯内存读。
- **热更**：改文件（dev 挂载卷 / 线上 redeploy 后）→ 调 `POST /admin/content/reload` → 线程池重建+原子 rebind → 即时生效，不重启。

## 7. 容错

- 校验/加载失败 → 保留旧缓存、大声报错、reload 返回 5xx；**绝不**用半态或未校验内容替换。
- 启动预热若文件就缺失/非法 → 与现状一致（现在 import 即抛错），fail-fast。
- 无 DB，故无"DB-down 双路径 fallback"——CR-M1/M5/M6/M7 相关复杂度整体消失。

## 8. DB / UGC 未来接缝（非本期目标）

`content_store` 是唯一加载来源。将来要上 DB/UGC，只改 `content_store`：
- `_build()` 改为"从 DB 读（含 `source='repo'` 同步自文件 + `source='ugc'` 运行时写入）"。
- 访问层 `get_/list_*` 签名不变 → **下游 15+ 调用点零改动**。
- 那时再引入：`content_items` 表（带 `source` 判别符）、正式 db init + migration、文件 sync（批量 upsert）+ UGC insert（单条）双写入路径、规范 `content_hash`、事务原子性。这些都是 DB 期的设计，不在本期。

## 9. 分阶段实施

- **Phase 1**：新建 `content_store`（缓存 + 同步访问层 + 启动预热）；迁移**入局场景与历史事件全部**调用点（Variant A 体量小，可一次做）；修 §4.4 默认场景去位置化。黄金测试 + 快照测试。
- **Phase 2**：校验器 —— events schema-aware 校验（§4.2）+ 引用完整性（§4.3）+ 校验并入 `_build()`（§4.1/§4.2 共用）。
- **Phase 3**：`POST /admin/content/reload`（single-flight + 线程池 + 鉴权加固，§3.2）+ `_require_admin_key` 就地加固；可选后台只读查看器。

## 10. 测试策略

- **黄金测试**：`content_store` 加载产出的 `list_events()` / `list_scenes()` 与"旧 import 方式"深度相等——**键集完整（含 dynasty_skeleton）**、**`list_scenes()` 元素顺序一致**、`list_scenes()[1]['scene_id']` 与迁移前相同。
- **默认/选取器等价**：固定 seed 下 `_pick_intrigue_scene` 选出同一 scene_id；默认场景 `_travel_default_payload` 指向同一 scene_id（即便重排/增删场景仍稳定，因已键化）。
- **校验**：缺字段事件、骨架行误判、悬空 `next_event`/`skeleton_nodes[].event`、坏场景 → 全部被拒且不污染活缓存。
- **快照**：`/events_list`、`/event?name=...`、`/time_travel/scenes`、`/time_travel/start` 迁移前后响应一致。
- **reload**：鉴权（错 key 拒、query 参数不被接受、限速、并发 409）+ 重载后改动即时可见 + 线程池不阻塞（reload 期间其他请求仍响应）。

## 11. 非目标（YAGNI）

- 内容入 DB（本期明确不做，留接缝，见 §8）。
- UGC、在线编辑/回写、内容多版本/草稿/审批。
- MongoDB 或任何第二数据库引擎。
- 多 worker / 跨进程缓存一致性（单进程；多 worker 时 reload 需广播，留作未来）。
