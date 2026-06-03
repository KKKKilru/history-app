# 内容库迁移设计：repo=SOT → Postgres 派生 → 按需服务

- 状态：设计已与用户对齐，待评审
- 日期：2026-06-03
- 作者：Claude（与 tim 协作）
- 相关：依赖本地 Docker stack（PR #2）提供的 Postgres；与 auth P0 修复（PR #1）独立

## 1. 背景与问题

`时空印证系统` 当前的内容（历史主线事件 + 入局玩法场景）全部是**进程启动时从文件一次性加载进全局变量**：

- `events.yaml`（261KB）→ `load_data.py:load_events()` → `EVENTS_DB`（dict，键为事件名）
- `data/intrigue_scenes*.json` → `api.py:_load_intrigue_scenes()` → `INTRIGUE_SCENES`（list）

后果：

- 加载只发生在 import 时，**加新内容/改内容必须重启进程**才生效（线上单进程要重启容器）。
- 没有 DB 存内容、没有查询能力、没有"改完即时生效"的机制。
- 代码里有 15+ 处直接 `EVENTS_DB[...]` / `INTRIGUE_SCENES[...]` 索引，耦合在加载方式上。

目标：让内容可被动态加载/刷新（不重启）、可查询，同时**保留 git 作为内容真相源**（内容是策展的、版本控制的、AI 批量生成的，git 天然契合 review/回滚/批量生成）。

## 2. 核心决策

| 决策点 | 结论 | 理由 |
|---|---|---|
| 数据库 | **Postgres + JSONB**，不引入 MongoDB | 项目已有 Postgres；JSONB 提供文档型存储；SOT 在 repo 后 DB 仅为派生层，无需第二引擎（YAGNI） |
| 真相源 | **repo 文件 = SOT** | 内容版本控制、可 review/回滚、AI 可批量生成 |
| DB 角色 | **派生的服务层**，部署期从文件 sync | 拿到动态/可查询，同时保留文件兜底 |
| 加载方式 | **按需 + 渐进式**：DB 持久 + 进程内懒缓存 | 用到才取并缓存；避免全量入内存；不破坏现有同步调用 |
| 后台 | **只读/预览**，无在线回写 | SOT 是 repo，编辑走文件+git，避免 DB 与 repo 分叉 |
| 迁移范围 | 入局场景 + 历史事件**都迁** | 内容管理统一 |

## 3. 架构

```
repo 文件 (SOT, git)  ──部署期 sync(幂等)──>  Postgres            ──懒加载缓存──>  运行时按需服务
events.yaml                                  content_items 表                   访问层 get/list_*
intrigue_scenes*.json                        (JSONB / SQLite TEXT)              内存缓存 + invalidate
```

## 4. 数据模型

统一一张表，用 `kind` 区分两类内容（存储模式相同，schema 不同的部分都进 `payload`）：

```sql
CREATE TABLE content_items (
  kind         TEXT NOT NULL,        -- 'event' | 'intrigue_scene'
  item_key     TEXT NOT NULL,        -- 事件名（如 '秦朝·焚书坑儒'）或 scene_id
  payload      JSONB NOT NULL,       -- 原始对象，形状完全不变；SQLite 下为 TEXT
  title        TEXT,                 -- 反范式，列表/检索用
  sort_order   INTEGER DEFAULT 0,    -- 保留文件原始顺序（入局列表按序号取）
  enabled      BOOLEAN DEFAULT TRUE,
  source_file  TEXT,                 -- 来源文件名
  content_hash TEXT,                 -- payload 哈希，sync 时跳过未变项
  updated_at   TEXT,
  PRIMARY KEY (kind, item_key)
);
CREATE INDEX idx_content_kind ON content_items(kind, enabled, sort_order);
```

双模式：沿用现有 `_is_postgres()` 分支——PG 用 `JSONB`，SQLite 用 `TEXT`。访问层读取时，PG 的 JSONB 由驱动直接返回 dict，SQLite 的 TEXT 经 `json.loads`，对上层统一。

## 5. 组件

### 5.1 `_init_content_db()`
幂等建表，仿现有 `_init_*_db` 风格。**只在启动 / sync 时调用一次**，不沿用"每请求建表"的旧坏味道（见 §9 风险）。

### 5.2 `sync_content_from_files()`（文件 → DB，幂等导入）
- 复用 `load_data.load_events()` 读 events.yaml；复用 `api._load_intrigue_scenes()` 读入局场景。
- 校验：复用现有 `_validate_intrigue_scenes()`；为 events 增加一个轻量校验（至少校验键、必需字段如 `title`/`story`/`characters`）。
- 对每条算 `content_hash`，与库中比较，**未变跳过**；变了/新增则 upsert（`ON CONFLICT (kind,item_key) DO UPDATE`，SQLite 用 `INSERT OR REPLACE`）。
- 文件中已删除的项：标记 `enabled=FALSE`（软删，保留审计），不物理删除。
- **校验失败整体中止**，保留 DB 旧内容，大声报错，绝不半写。
- 暴露三种触发：
  1. CLI/脚本（部署期跑）：`python -m sync_content` 或等价脚本；
  2. 可选启动钩子（FastAPI startup）；
  3. 鉴权端点 `POST /admin/content/reload`（热重同步，见 5.4）。

### 5.3 访问层（替换所有直接全局索引）
新增统一访问函数，**返回数据形状与旧全局完全一致**：

- `get_event(name) -> dict | None`
- `list_events() -> dict`（等价旧 `EVENTS_DB`，键为事件名）
- `get_scene(scene_id) -> dict | None`
- `list_scenes() -> list`（等价旧 `INTRIGUE_SCENES`，保持顺序）

实现：进程内内存缓存（plain dict/list），**懒加载**——首次访问某 `kind` 时从 DB 拉取并填充缓存；`invalidate_content_cache()` 清空。访问层对外是**同步**的（缓存是普通结构），以兼容现有同步调用点（如 `ChatRequest.validate_inputs()`、`_pick_intrigue_scene()`）。填充缓存用的 DB 读取走现有同步 DB helper 风格。

替换范围（已知 ~15+ 处）：`api.py` 中所有 `EVENTS_DB[...]` / `EVENTS_DB.values()` / `INTRIGUE_SCENES[...]` / `INTRIGUE_SCENES` 遍历，逐处改为对应访问函数。

### 5.4 `POST /admin/content/reload`（热重新同步）
- 作用：重新跑 `sync_content_from_files()` + `invalidate_content_cache()`，无需重启即生效。
- 鉴权：复用 `ADMIN_ANALYTICS_KEY`，但**修掉前次审查发现的 P1**：`secrets.compare_digest` 常量时间比较；仅接受 Header 不接受 query 参数；加 `check_rate_limit`。
- 用"构建新缓存→原子替换"避免中间态。

### 5.5 后台只读查看器（Phase 3）
扩展 `static/admin.html`：内容清单（kind/标题/启用状态/来源文件/更新时间）+ 单条预览 + 一个"重新同步"按钮（打 5.4 端点）。**只读**，不提供在线编辑。

## 6. 数据流

- **部署**：git pull → `sync_content_from_files()`（容器启动命令里跑一次）→ DB 更新 → 应用从 DB 服务。
- **请求**：路由调 `get_event(name)` → 缓存命中 / 懒查 DB 填缓存 → 返回。
- **热更**：dev（挂载卷）改文件 → 调 `/admin/content/reload` → 清缓存+重 sync → 即时生效；线上 redeploy 自动重 sync。

## 7. 容错

- sync 校验失败 → 保留 DB 旧内容、大声报错，不半导入。
- **DB 不可用 / content_items 为空 → 访问层自动回退直接读文件**（SOT 本就是文件，此 fallback 让 DB 故障时网站照常存活）。
- reload 原子替换缓存，避免读到半态。

## 8. 分阶段实施

- **Phase 1**：`content_items` 表 + `sync_content_from_files()`（先只处理入局场景）+ 访问层 `get_scene/list_scenes`，替换入局场景调用点；事件暂留文件。端到端打通、验证模式与黄金测试。
- **Phase 2**：sync + 访问层扩展到历史事件，替换全部 `EVENTS_DB` 调用点；events 校验器。
- **Phase 3**：`/admin/content/reload` 端点 + 鉴权加固 + 后台只读查看器 + docker 部署期 sync 接线。

## 9. 已知风险与缓解

- **同步访问 vs 异步 DB**：现有内容访问多在同步函数里。缓解：访问层对外同步、缓存为普通结构，DB 仅在缓存未命中时读取，不在热路径每请求查库。
- **数据形状漂移**：下游强依赖原始 schema。缓解：payload 原样存取 + 黄金测试（文件加载 vs DB 加载深度相等）。
- **每请求建表旧味道**：现有 `_record_*` 每次调 `_init_*_db()`。本设计的 `_init_content_db()` 只在启动/sync 时调用，不重蹈覆辙（不在本 spec 范围内修旧的）。
- **大表入缓存内存**：events 261KB 全量进缓存可接受；渐进式按 kind/按需填充进一步降低首次成本。

## 10. 测试策略

- **sync 幂等性**：连跑两次 → 无重复、未变项 `content_hash` 命中跳过。
- **校验**：坏数据（缺字段、重复 key、非列表）被拒，且不污染 DB。
- **黄金测试**：同一份内容经"文件加载"与"DB 加载"产出深度相等（保证形状不变）。
- **快照测试**：`/events_list`、`/event?name=...`、`/time_travel/scenes`、`/time_travel/start` 迁移前后响应一致。
- **fallback**：清空/断开 DB 时访问层回退读文件，接口仍 200。
- **reload**：鉴权（错误 key 拒绝、query 参数不被接受、限速生效）+ 重同步后新内容即时可见。

## 11. 非目标（YAGNI）

- 后台在线编辑/回写文件（SOT 是 repo，明确不做）。
- 内容多版本/草稿/审批工作流。
- 引入 MongoDB 或任何第二数据库引擎。
- 多 worker / 分布式缓存一致性（当前单进程；如未来多 worker，reload 需广播——留作未来）。
