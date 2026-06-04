# 赤壁旗舰入局 MVP 设计

- 状态：设计已与用户对齐，待终审
- 日期：2026-06-03
- 作者：Claude（与 tim 协作）
- 上游：`docs/research/2026-06-03-strategy-memo-bluewater-wedge.md`（方向 D）、`docs/research/2026-06-03-flagship-gap-and-richmedia.md`（gap）

## 1. 目标

把现有赤壁入局场景 `three_kingdoms_chibi_council`「赤壁战前的江东朝议」打磨成**可验证假设**的旗舰 MVP：验证"多立场决策 + 严肃考据"这个全市场空位**有留存、有付费意愿**。**不是铺量，是证明假设。**

成功标准（验证 5 指标）：入局完成率 / 复访留存 / 分享率 / 解锁转化 / 单局(token+TTS)成本可观测。

## 2. 现状（已核查代码，~70% 就位）

- 赤壁场景数据完整：roles(孙权/周瑜/鲁肃/张昭)、4 条 branch_axes(联刘抗曹/降曹/据江拖延/独自迎战，均带 impact)、orthodox_history、3 条 historical_anchor、forbidden_*。
- 后端入局：talk/choose/talk_stream + `_classify_intrigue_turn` + 大臣轮流发言 + 规则裁决雏形 `_intrigue_resolution_text`（每结局已强制接 `正史中，{orthodox_history}`）。
- 内容安全 sanitize/repair、基础埋点 `time_travel` start/choose/talk/decision、邮箱登录、content_store 热重载、analytics 双模 DB。

## 3. 决策（已确认）

| 项 | 决定 |
|---|---|
| 付费墙 v1 | **登录解锁 / 内测码**（验证意愿，不接真支付） |
| 分享卡 | **服务端 Pillow 生成 PNG** |
| 结局数量 | **3 个主线**（联刘抗曹/降曹/据江拖延），独自迎战保留为彩蛋 |
| 范围 | **严格单场景端到端** |
| 语音 | **L1 纳入本期**：固定台词预生成缓存 + 动态追问实时 TTS |
| 出图 | gpt-image-2(codex) 出名场面底图；立绘复用现有资源 |

## 4. 架构与组件

依赖方向：`api.py` → `share_card.py` / `tts.py` / `content_store.py`，新模块互不依赖、单一职责。

### 4.1 结局收口（数据驱动，去硬编码）
- 现状：`_intrigue_resolution_text` 按 scene_id 硬编码（仅 qin/han），赤壁落通用兜底。
- 改为**数据驱动**：结局文案 = `branch.ending`(新增字段，缺失时回落 `branch.impact`) + 强制接 `正史中，{orthodox_history}`。
- 旧场景兼容：无 `ending` 字段时行为不变（回落现有逻辑）。
- 数据：给赤壁 3 条主 branch 各补一段 `ending`（结局推演文案，锚定史实，遵守"结局不可改写、过程可探索"）。**纯内容，不动机制。**

### 4.2 分享卡 `share_card.py`（服务端 Pillow）
- 接口 `POST /time_travel/share_card`：入参 `{session_id}`（或 `{scene_id, branch_key, plan}`）。
- 渲染：名场面底图 + "我以孙权身份：{branch.label}" + 一句结局史评（取自 ending 首句）+ 站点水印。输出 `static/images/share/<uuid>.png`，返回 `{url}`。
- 依赖：Pillow、打包 1 个 CJK 字体（思源/Noto Sans CJK，放 `static/fonts/`）、名场面底图（gpt-image-2 生成，放 `static/images/`）。
- 容错：渲染异常 → 返回 `{url:null, text:<纯文本结局>}`，不阻断；埋点记失败。

### 4.3 语音 `tts.py`（阿里百炼 CosyVoice，与 qwen 同 key）
- 角色音色映射：旁白/孙权/周瑜/张昭/鲁肃。
- **固定台词预生成 + 缓存**：前情提要、任务、大臣开场陈述、3 个结局——内容上线/reload 时批量合成 mp3 存 `static/audio/`，运行时按文本 hash 命中缓存、零 TTS 成本。
- **动态追问实时 TTS**：玩家自由追问触发的 AI 回复，仅在用户开了语音时合成，带字数上限。
- 接口：对话/结局响应附 `audio_url`（命中缓存或实时生成）；新增 `POST /tts`（文本→缓存查找→命中直返/未命中合成存缓存返 url）。
- 容错：TTS 失败 → 降级纯文字，不阻断。

### 4.4 登录解锁墙（复用邮箱登录 + 内测码）
- 免费：前情提要 + 任务 + 朝议开场 + 多轮大臣对话/追问（完整体验感）。
- **解锁后才给：拍板结局 + 分享卡**（高光时刻）。
- 解锁条件：已登录（已有邮箱 token）**或**有效内测码（env `INTRIGUE_ACCESS_CODES`，逗号分隔）。
- 实现：结局接口先查解锁；未解锁返回 `{locked:true, hint:...}`，前端弹解锁引导（登录 or 输码）；解锁后标记 session 已解锁并出结局。
- 新增 `POST /time_travel/unlock`：校验内测码 → 标记 session 解锁。

### 4.5 漏斗埋点（扩 analytics）
- 新事件：`intrigue_complete`（到达结局）、`intrigue_share`（生成分享卡）、`intrigue_unlock`（登录/码解锁）。
- **单局成本统计**：每局累计 qwen token + TTS 字符数，写 analytics（best-effort，失败不影响主流程）。
- 对应 5 指标：完成率(complete/start)、留存(visitor 复访)、分享率(share/complete)、解锁转化(unlock/start)、成本/人次。

## 5. 数据流

免费玩到拍板 → 结局接口查解锁 → 未解锁弹引导(登录/码) → 解锁 → 规则裁决出 3 选 1 结局(锚定正史) → 附结局语音 → 生成分享卡 → 埋点 complete/share + 成本 tally。

## 6. 错误处理

- 分享卡渲染失败 → 降级纯文本结局。
- TTS 失败 → 降级纯文字。
- 未登录/无码 → 明确 locked 文案，非报错。
- 成本统计失败 → best-effort 忽略。
- 三者都不阻断核心"决策→结局"主干。

## 7. 测试策略

- **结局数据驱动**：赤壁 3 条 branch → 3 个不同且都锚定正史的结局；旧场景(qin/han)无 ending 字段时行为不变（回归）。
- **分享卡**：接口返回合法 PNG（magic bytes + 非空 + 渲染无异常）；渲染失败降级返回 text。
- **TTS**：固定台词命中缓存（第二次零合成）；TTS 失败降级纯文字；动态追问关语音时不合成。
- **解锁**：无登录无码 → `locked:true`；有效码/登录 → 出结局。
- **埋点**：complete/share/unlock 事件 + 成本 tally 落库。

## 8. 文件

- `api.py`：数据驱动结局；新接口 `/time_travel/share_card`、`/time_travel/unlock`、`/tts`；结局解锁检查；埋点 + 成本 tally。
- 新 `share_card.py`（Pillow 渲染）、`tts.py`（CosyVoice + 缓存）。
- `data/intrigue_scenes_batch_01.json`：赤壁 3 branch 补 `ending`。
- `static/`：解锁 UI + 分享按钮 + 结局卡展示 + 语音播放/静音；`static/fonts/`(CJK 字体)、`static/images/`(名场面底图)、`static/audio/`(预生成,gitignore)、`static/images/share/`(生成卡,gitignore)。
- `requirements.txt`：+`pillow`、+`dashscope`(若 CosyVoice 需要;否则复用 openai 兼容/ httpx)。
- env：`INTRIGUE_ACCESS_CODES`。

## 9. 分阶段（供 writing-plans 拆解）

- **P1 结局收口**：数据驱动 resolution + 赤壁 3 ending + 测试。
- **P2 解锁墙 + 埋点**：unlock 接口 + 结局 gating + complete/unlock 事件 + 成本 tally。
- **P3 分享卡**：share_card.py + 接口 + 名场面底图 + share 事件。
- **P4 语音**：tts.py + 固定台词预生成 + 动态 TTS + 前端播放。

## 10. 非目标（YAGNI）

真微信支付、视频/数字人(L2)、多场景、UGC、平台化、第 4 条 branch 的完整结局（彩蛋可后补）。
