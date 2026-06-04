# 可控架空 (Controllable Counterfactual) 技术蓝图 — SOTA 调研

> 日期：2026-06-03 ｜ 5 路调研 46 条技术，针对 qwen+FastAPI+规则引擎栈。

# 《时空印证系统》可控架空技术蓝图

> 写给入局玩法（FastAPI + qwen，"规则引擎裁决 + AI 叙事"两层，结局锚定正史）。目标：让玩家能改变历史进程，但**可控**——不放飞、合理、有边界、守考据。
>
> 你的代码里已经有可控架空的雏形：`counterfactual_variables`、`forbidden_knowledge`、正则版 `_sanitize_intrigue_forbidden_knowledge`、`round` 计数、history-anchored ending。本蓝图把这些零件升级成一套完整的可控架空机制，并标出 MVP 与完整版分界。

---

## 1. SOTA 全景：可控架空怎么实现

可控架空的**核心范式不是"限制 LLM 说什么"，而是把"裁决与状态提交"交给一个非 LLM 的确定性层，把 LLM 降级为"在受约束状态上做意图解析 + 叙事"的组件**。反面教材 AI Dungeon 证明：任何无裁决层的纯 LLM 自由续写，长程后必然 lore drift（神器自己传送、人物性格突变）。主流路线可归纳为 6 类，**它们是可叠加的层，不是互斥方案**：

| # | 技术路线 | 代表实现 | 控制机制要点 | 对你的相关度 |
|---|---------|---------|------------|------------|
| **A** | **规则引擎裁决 + LLM 叙事**（双层基线） | 《历史模拟器：崇祯》三层架构（状态约束→意图判断→状态保留）、SYNTHASIA（mechanics resolve first, then LLM narrates） | LLM 输出必须**同时符合历史 + 当前数值**；成败由引擎掷骰/校验决定，LLM 只叙述**已确定的结果**。"机制先于文字" | **你已有此层**，是地基 |
| **B** | **数值状态机 + function calling** | 崇祯步进式状态机（前一状态→增量→下一状态）、AI-GM（arXiv 2409.06949，function calling 让一致性 +22%）、WarAgent 的 Board/Stick 全局状态机 | LLM 不写自由文本改世界，只能**调用预定义函数**（带类型化参数）改状态；参数级越界由后端拒绝；状态是唯一真相源 | 高，是连接 qwen 与规则引擎的标准接口 |
| **C** | **合理性判定层（plausibility）** | AI Roguelite 的 plausibility evaluation、崇祯"意图判断层"、LLM-as-judge（G-Eval 多级 rubric + CoT） | 给每个架空主张打**连续合理性分**（不是布尔门），接进概率裁决。专门拦"不是物理不可能、但 overpowered/不合理"的 god-mode 输入 | 高，这是"软裁判"，处理规则穷举不了的灰区 |
| **D** | **前置条件门控（precondition/effect）** | Story2Game、Real-Time World Crafting（NL→DSL 编译）、StoryVerse 抽象幕（goal + prerequisite + 占位符）、Precondition-Effect World Model（arXiv 2409.12278） | 每个动作编码为 `precondition → effect`；**前置条件在当前世界态成立才允许改世界**。"守考据 = 把考据写进 precondition"。这是"渐进允许/天降拒绝"的理论骨架 | **最高**，直接对应"可控偏离" |
| **E** | **约束解码 / 结构护栏** | Constrained Decoding（Outlines/XGrammar/FSM）、JSON Schema 强制、NeMo Guardrails、阿里云百炼 X-DashScope-DataInspection | 在 token 级或输出级把 LLM 钳在合法动作空间/合法 JSON 内，使越界**结构上不可能**而非"概率低"；护栏管合规红线 | 高，且你在百炼生态内可直接开合规护栏 |
| **F** | **分层信史/推演/架空 + 长线一致性** | Inworld Knowledge Filters（四级知识分层）+ 4th Wall、RAG groundedness 校验、Generative Agents（memory-reflection-plan）、你已有的 `forbidden_knowledge` | 用**世界知识白名单**锚定考据边界（崇祯不能引清代典故）；用记忆/锚定保证数十回合后的自洽；RAG 守"信史硬底线" | 高，你的 `forbidden_knowledge` 已是 F 的雏形 |

**一句话归纳**：硬约束（规则引擎 / 阈值 / 前置条件 / 约束解码）守**边界与一致性**；软判定（LLM 合理性打分 / 意图识别）守**合理性与调性**；两者分层，**规则引擎对状态有最终否决权**。这正是你已有两层架构的自然延伸——只需在中间插一个"意图解析 + 合理性 + 前置条件"的判定层。

---

## 2. "可控"的核心机制拆解：怎么让玩家改历史但不放飞

可控 = 六个机制的叠加。逐个拆解，并回答崇祯"能一步步造原子弹但不能天降"到底怎么实现。

### 2.1 锚定先验（Anchoring）
- **正史作为高概率基线**，不是剧情枷锁。借鉴 Paradox 大战略的 **MTTH（Mean Time To Happen）**：每个历史事件有触发条件 + 平均触发时间，真实历史是高 MTTH 基线，玩家诏令改变世界态 → 改变各事件触发条件/MTTH → 历史分叉但仍在你预设的**事件图**内。
- **结局软锚**：你现在是硬锚（ending 锚定正史）。可控架空应改为 **abstract acts 三幕软锚**（StoryVerse/WHAT-IF）——抽取关键历史节点（赤壁：曹军南下→孙刘抉择→决战）为锚点，允许偏离但偏离必须**经过/回应**这些锚点，而非凭空脱轨。

### 2.2 偏离付代价（Cost of Deviation）
- 偏离正史不是免费的。每个架空主张消耗资源/时间/增加风险。这是"渐进 vs 天降"的经济学基础。

### 2.3 前置条件门控（这是"天降原子弹"被拒的真正原因）
崇祯的实现本质：**把"能不能做"从布尔判断变成"按当前数值条件能做到几成"的连续打分**。

- 制作人原话机制：系统识别"铁产能 20 吨，玩家方案需 500 吨铁 → 生产条件不支持 → **一般不驳回，而是一部分实现、做到一半，或计划好但执行不下去**"。
- "不能直接天降一个原子弹到库里，但**一步步研发可能允许**"。一位玩家玩 70 小时"先工业革命→发电→铀浓缩→最后造出原子弹"，制作人认可"用努力达到了结果"。
- **机制 = 前置条件（prerequisites）+ 资源门槛 + 部分完成度（completion ratio）**。原子弹的 precondition 链是 `工业能力 → 发电 → 铀浓缩 → 武器化`，每一环又有自己的 precondition。玩家"天降"指令的 precondition 不满足 → 引擎不返回"驳回/通过"，而是返回 `completion=0.1, blocker="缺乏铀浓缩能力"`，qwen 据此叙述"计划很好，但工坊连像样的高炉都没有，此事三年内无从谈起"。
- **形式化**：`Story2Game / Real-Time World Crafting` 的 `precondition → effect` 编译。玩家自由语言 → qwen 抽取成 `{precondition, effect, plausibility}` 结构体 → 规则引擎检查 precondition 在当前历史状态下是否满足 → 满足才 mutate 世界态。

### 2.4 合理性判定（Plausibility，软裁判，守调性）
- 在硬 precondition 之上，再加一层 qwen **合理性打分**处理灰区（创意架空）：考虑兵力/民心/时间线状态，给主张打 0–1 分。
- 像崇祯第二层"意图判断"：识别"整活"（修仙/飞升/穿越知识）→ 不给正向反馈、结果"就不是很好"，而非直接放飞。
- 像 1001 Nights：**用 NPC 人设拒绝**。让历史人物"听不懂"越界提案——周瑜对"用机关炮轰曹营"会困惑发问，而非配合。这是把合理性裁决伪装成角色反应。
- **关键安全约束**：规则引擎/硬约束对裁判有**最终否决权**，裁判只在硬约束通过后裁"合不合理/给多大代价"。否则裁判会被玩家话术说服（LLM-judge 的已知缺陷：可被对抗性 persuasion 攻破）。

### 2.5 数值连锁（Numerical Cascade，硬阈值兜底）
- **软 + 硬双保险**（崇祯）：LLM 对数值区间有"软理解"，但额外有"硬数值框架"——`某地民心降到 0 → 强制提醒大模型该报叛军`。硬阈值不依赖 LLM 自觉，由规则引擎在每回合状态提交后扫描，命中即向下一轮上下文**注入强制事件**。
- **关键设计判断（有强证据）**：LLM-Sim（arXiv 2406.06485）实测 GPT-4 只能正确预测 **77% 的动态状态转移、50% 的环境自主转移**，涉及算术/数值更新的失败集中，跨 10 步复利衰减到 <1%。**这就是崇祯"负债从 2000 万跳到 -7000 万、死人继续工作"的根因**。结论：**数值/财政/兵力等可量化状态的转移必须交给 FastAPI 规则引擎确定性计算，qwen 永不直接吐数字。**

### 2.6 边界拒绝（守考据 + 合规）
- **考据边界**：Inworld Knowledge Filters 式白名单 + 4th Wall。你已有 `forbidden_knowledge`（"不能确认始皇已死/胡亥即位")和正则 `_sanitize_intrigue_forbidden_knowledge`——这正是 4th Wall 的雏形。升级方向：把朝代典章/可用技术建成 Common Knowledge 白名单，赤壁场景里 qwen 不能引用唐宋典故、不能出现火药武器。
- **合规红线**：阿里云百炼自带护栏。请求头加 `X-DashScope-DataInspection: {"input":"cip","output":"cip"}` 做输入输出双向审核，把"历史虚无主义/政治敏感"这类**法律红线**外包给平台护栏，置于最外层。注意计费：单次检测不足 1000 token 按 1000 计。

---

## 3. 给入局的落地蓝图（qwen + FastAPI + 已有规则引擎+叙事两层）

### 3.0 总架构：四层管线（在你两层之间插两层）

```
玩家自由输入（诏令/进言）
   │
   ▼
[L0 合规护栏]  百炼 X-DashScope-DataInspection（最外层，硬拦截法律红线）
   │
   ▼
[L1 意图解析 + 结构化]  qwen（function calling / JSON Schema 约束解码）
   │   输出: { intent, proposed_action, precondition_refs[], effect_proposals[], narrative_hint }
   │   ※ qwen 只"提议"，不执行；不吐数字
   ▼
[L2 规则引擎裁决]  FastAPI 纯 Python（确定性，最终否决权）
   │   ├─ precondition 检查（当前世界态是否满足）→ completion_ratio ∈ [0,1]
   │   ├─ 合理性打分（qwen-judge，仅在硬约束通过后裁灰区）→ plausibility ∈ [0,1]
   │   ├─ 数值连锁计算（财政/兵力/民心，确定性公式，绝不 LLM）
   │   ├─ 硬阈值扫描（民心=0→强制叛乱事件注入）
   │   └─ commit 到世界状态（事务化，失败补偿回滚）
   ▼
[L3 AI 叙事]  qwen（只叙述已确定的 outcome + 注入的强制事件）
   │   ※ forbidden_knowledge 白名单 + 正则后置过滤（你已有）
   ▼
玩家看到的叙事 + 状态变化
```

**与崇祯三层映射**：L1=意图判断层，L2=状态约束层，L3+commit=状态保留层。

### 3.1 世界状态建模（赤壁的关键数值）

**采用崇祯的"步进式状态机 + 完整状态上文，放弃 RAG"**（崇祯明确踩坑：RAG 只关注玩家盯着的维度，会漏掉"陕西民变"这种背景因素；世界模拟需要全局理解）。世界状态是**单一可序列化 JSON 对象**，每回合在前一状态上做增量。

赤壁场景（孙刘 vs 曹操）的世界状态 schema 示例：

```json
{
  "scene_id": "chibi_208",
  "round": 3,
  "anchor_acts_passed": ["cao_southward", "sun_liu_alliance"],   // 已通过的三幕锚点
  "forces": {
    "cao": { "troops": 230000, "morale": 0.55, "naval_skill": 0.2,
             "epidemic": 0.4, "chained_ships": true },
    "sunliu": { "troops": 50000, "morale": 0.8, "naval_skill": 0.9,
                "fire_plan_ready": false }
  },
  "factors": {                              // 影响 MTTH / precondition 的关键因子
    "wind_direction": "NW",                 // 东南风=火攻 precondition
    "zhouyu_zhuge_trust": 0.7,
    "cao_intel_leak": 0.3                    // 蒋干盗书等
  },
  "tech_resource_ledger": {                  // precondition 的硬数值底座
    "fire_ships": 0, "spies_available": 2
  },
  "flags": { "huang_gai_defection_offered": false },
  "history_baseline": { "expected_outcome": "cao_defeat_by_fire", "mtth_rounds": 4 }
}
```

- **不可量化的状态由 qwen 解析、可量化的由引擎算**：`morale`、`troops`、`epidemic` 等数字字段，**只能由 FastAPI 规则引擎的确定性公式更新**（火攻成功 → `cao.troops *= (1 - damage_ratio)`），qwen 永不写这些数字。
- **静态 vs 动态状态拆分**（LLM-Sim 教训）：场景设定（地理、人物身份）是静态，几乎不变；forces/morale 是动态，每回合算。

### 3.2 决策如何经"规则引擎裁决 + 合理性判定"改状态

以玩家诏令 **"令黄盖诈降，载满油薪的快船趁夜火攻曹营连环船"** 为例：

1. **L1 qwen 意图解析（function calling）**：输出
   ```json
   {
     "intent": "fire_attack",
     "proposed_action": "huang_gai_fire_ship_assault",
     "precondition_refs": ["fire_ships>=10", "wind_direction==SE",
                           "huang_gai_defection_accepted", "naval_skill_advantage"],
     "effect_proposals": [{"target":"cao.troops","op":"multiply","hint":"重创"}],
     "narrative_hint": "诈降火攻"
   }
   ```
2. **L2 规则引擎 precondition 检查**（纯 Python）：
   - `wind_direction == "NW"` ≠ `"SE"` → **缺东南风**。`fire_ships == 0` → **缺火船**。
   - → `completion_ratio = 0.15`，`blocker = ["缺东南风", "火船未备"]`。
   - **不返回"驳回"**，返回部分完成 + blocker（崇祯式）。
3. **L2 合理性打分（qwen-judge，仅当硬约束部分通过时）**：火攻策略本身合理（plausibility=0.9，因为符合考据），但执行条件不足 → 综合裁决 = "方向对、时机不到"。
4. **L2 数值连锁 + 提交**：因 completion 低，本回合 effect 不触发火攻战果，而是改 `flags.huang_gai_defection_offered=true`、消耗准备时间。引擎事务化 commit。
5. **L3 qwen 叙事**：据 `completion_ratio` 和 `blocker` 叙述——"黄盖之策深得其妙，然今夜西北风急，火船反烧己阵；且快船油薪未备。周瑜抚掌：'此计大善，只待东风。'"（计划好但执行不下去）

→ 玩家于是需要先解决"东风"（等待/借东风事件）和"备火船"（消耗资源回合），**沿因果链一步步达成**，无法天降火攻战果。这就是"能一步步造原子弹但不能天降"在赤壁的等价实现。

### 3.3 function calling 怎么用

把世界状态变更**枚举成受限函数**（WarAgent 封闭动作空间思想），qwen 只能在这些口子里动：

```python
# FastAPI 侧定义的工具 schema（qwen function calling）
TOOLS = [
  {"name": "change_morale", "params": {"side": "enum[cao,sunliu]", "delta": "number[-0.3,0.3]"}},
  {"name": "deploy_action", "params": {"action": "enum[fire_attack,feign_defection,...]",
                                       "precondition_refs": "string[]"}},
  {"name": "advance_tech",  "params": {"item": "string", "prerequisites": "string[]"}},
]
```
- qwen 返回 `tool_call(name, args)` → FastAPI **参数级校验**（delta 越界？precondition 满足？）→ 合法才交规则引擎执行。
- **关键**：`change_morale` 的 delta 上限 ±0.3 写死在 schema 里，qwen 无法一次把曹军士气清零。**function 自身校验前置条件**（`deploy_action("fire_attack")` 内部检查 fire_ships/wind），参数引用不存在的实体 → 函数失败，非法状态无法被叙事固化（AI-GM 论文：一致性 +22%）。

### 3.4 多轮推进的状态机

- **步进式逻辑**（崇祯）：每回合 = 一个状态，只存前一状态做增量。FastAPI 用 `time_travel_sessions[session_id]`（你已有此字典）存当前世界状态 JSON，每回合 `new_state = apply_effects(prev_state, committed_effects)` 后覆盖。
- **回合推进 = 自然语言状态机**（MASMP）：维护宏观局势态（`承平 / 对峙 / 决战前夜 / 总崩溃`），qwen 读"上回合局势态 + 当前观测"输出新态并被正则解析存储，避免每回合从零判断导致漂移。
- **上下文管理**：别把整段历史塞 prompt。按"事件 Cell"切分（SNAP），每 Cell 只给相关状态 + 本幕 Plan 约束（时空/可出场角色/允许的剧情边界），阻断早期偏差级联放大。压缩后的**全量当前状态** > 片段检索。

### 3.5 "信史 / 推演 / 架空"分层标注

给每条状态变更和叙事片段打三级标签（这是你"守考据 + 可审计"的核心）：

| 标签 | 定义 | 来源/校验 | 玩家可见处理 |
|------|------|----------|------------|
| **信史（canon）** | 不可违背的硬史实（曹操 208 年南下、东汉末年无火药武器） | 硬史实黑名单 / RAG groundedness 校验 | 永不可改，违背则拒绝 |
| **推演（inferred）** | 规则引擎据当前世界态确定性算出的后果 | 规则引擎计算 + 数值连锁 | 标"（本局推演）" |
| **架空（counterfactual）** | 玩家偏离正史产生、且通过 precondition+plausibility 裁决的分支 | L2 裁决通过 + completion_ratio 记录 | 标"（架空分支）"，记入 memory 锚 |

- 实现：每个 `effect` 带 `provenance: "canon"|"inferred"|"counterfactual"` 字段。你已有的 `counterfactual_variables` 正好承载架空标注。
- **长线一致性**（Generative Agents + AI Dungeon Plot Essentials）：玩家已确立的架空前提当作"硬锚"常驻上下文（"本局黄盖已诈降成功"），后续数十回合 qwen 据此推演而非遗忘回到正史。每条架空主张生成结构化 memory 条目（决策+后果+受影响数值），按相关性回注。

### 3.6 防数值不一致 + 守考据/合规红线

| 风险 | 机制 |
|------|------|
| **数值跳变/不一致** | 数值只由规则引擎确定性公式算；qwen 输出走 JSON Schema 约束解码（结构合法）；服务端 Pydantic 二次校验；事务化 commit，多步推演中途失败用补偿事务回滚（SagaLLM 思想）——避免半提交的不一致世界态 |
| **数据写回出错** | Benchmark 回归（崇祯把"世界状态修改成功率"卡到 99%+）：固定情境 × N 次 → 断言数值落在预期。把数据层成功率作为发布门槛，叙事细节允许波动 |
| **守考据** | `forbidden_knowledge` 白名单（你已有）+ 4th Wall 黑白名单后置过滤 + 关键时代物件/典故黑名单 |
| **合规** | 百炼 X-DashScope-DataInspection 置最外层 |

### 3.7 MVP 最小可行版 vs 完整版

| 能力 | **MVP（2–3 周可上）** | **完整版** |
|------|----------------------|-----------|
| 世界状态 | 单场景（赤壁）手写 JSON schema，~10 个关键数值 | 多场景通用 schema + 编辑器 |
| L1 意图解析 | qwen function calling，5–8 个枚举动作 | 动态动作生成（Story2Game），玩家故事外行为也能解析 |
| L2 裁决 | **硬 precondition（Python if 写死）+ completion_ratio + 硬阈值兜底** | + qwen 合理性打分裁灰区 + abstract acts 三幕软锚 |
| 数值连锁 | 确定性公式（火攻/兵力/士气），qwen 不碰数字 | + 环境自主事件系统（疫病蔓延、粮草） |
| 状态机 | 你已有的 `time_travel_sessions` 存全量状态 + round 增量 | + 自然语言局势态 + Cell 切分上下文 |
| 分层标注 | `provenance` 字段（canon/inferred/counterfactual） | + RAG groundedness 信史校验 |
| 守边界 | 复用你已有的 `forbidden_knowledge` + 正则过滤 | + Knowledge Filter 白名单 + 时代物件黑名单 |
| 合规 | 直接开 DataInspection | 同 |
| 测试 | 手测 + 几条关键 benchmark | 99%+ 状态修改成功率回归套件 |

**MVP 的边界判断标准**：能否实现"玩家下火攻令、因缺东风返回部分完成、玩家等东风后再下令才成功"这一条因果链。能跑通 = MVP 达标。**MVP 故意砍掉的**：qwen 合理性软打分（先用硬 precondition 顶）、RAG、动态动作生成、多 agent 编排——这些都是"锦上添花但增加 token/延迟/复杂度"的项。

---

## 4. 推荐技术选型与风险（qwen 栈）

### 4.1 具体选型

| 环节 | 选型 | 理由 / 性价比 |
|------|------|--------------|
| 意图解析模型 | `qwen3.6-flash`（你已有 `WEB_FAST_MODEL`）做结构化抽取 | 结构化抽取不需要顶配模型，flash 够用且便宜 |
| 叙事模型 | `qwen3.6-plus`（你已有 `GEMINI_MODEL`）做 L3 叙事 | 叙事质感需要强模型 |
| 合理性裁判 | flash 即可，多级 rubric + CoT + few-shot | judge 是分类任务，省钱 |
| 结构化输出 | 百炼 API 的 JSON mode / function calling + 服务端 Pydantic 二次校验 | 走 API 不能上 XGrammar/Outlines（那是本地 vLLM 的能力），用 JSON mode + 后置 schema 校验近似 |
| 合规 | 百炼 `X-DashScope-DataInspection` | 你已在百炼生态，零额外接入成本 |
| 规则引擎 | 纯 Python（FastAPI 内），不引外部依赖 | 数值裁决是确定性逻辑，不需要框架 |
| 状态存储 | 复用现有 `time_travel_sessions` + DB 持久化 | 步进式增量，FastAPI 天然承载 |

### 4.2 Token 成本

- **关键省钱设计**：把"L1 意图解析"和"L3 叙事"分给不同模型（flash 抽取 + plus 叙事），合理性裁判走 flash。
- **放弃 RAG 反而省 token 且效果更好**（崇祯验证）：完整状态上文 + 记忆压缩，比 RAG 检索更适合世界模拟。
- **百炼 DataInspection 计费坑**：单次不足 1000 token 按 1000 计，短回合对话累积起来成本不可忽视——评估是否每条都过，或只过玩家输入。
- **合理性裁判可砍**：MVP 用硬 precondition 顶，省掉一次 LLM 调用。

### 4.3 该规避的坑（强证据）

1. **绝不让 qwen 直接算/吐数字**（LLM-Sim：动态转移 77%、环境转移 50%、10 步衰减到 <1%）。这是崇祯"负债跳变、死人继续工作"的根因。数值全交规则引擎。
2. **别上 RAG 做世界状态**（崇祯踩坑）：RAG 只关注玩家盯着的维度，漏背景因素。用全量状态上文。
3. **结构化生成约束本身是攻击面**（arXiv 2503.24191）：过度依赖结构化输出约束可能被利用绕过安全机制。结构约束 + 内容审核并用，别只靠一个。
4. **LLM-judge 可被对抗性话术说服**（SAGE）：玩家可"劝服"裁判。务必让规则引擎对裁判有最终否决权，裁判只裁硬约束通过后的灰区。
5. **别用布尔门拒绝架空**（崇祯）：用 completion_ratio + blocker 做"部分实现"，否则玩家体验是"系统老在驳回"，丧失架空乐趣。
6. **匿名化技巧慎用**：WarAgent 用国名改写逼 LLM 推理而非背正史。对你的考据向产品**不建议**——会破坏历史质感。靠 `forbidden_knowledge` 防剧透即可。

### 4.4 诚实标注的低置信 / 无来源处

- **百炼 DataInspection 的具体计费规则（1000 token 起计）**：来自调研中的二手摘要，**上线前务必查阿里云官方计费文档核实**。
- **qwen 的 function calling 对中文复杂场景的稳定性**：调研未给 qwen 专门的 function-calling 准确率数据。1001 Nights 用 qwen 验证了 JSON 结构化输出可行，但**赤壁这种长 prompt + 多约束下 qwen3.6 的 schema 遵从率需你自己跑 benchmark 验证**（建议作为 MVP 第一个 benchmark）。
- **LLM-Sim 的数字是 GPT-4 的**（77%/50%），**qwen 的具体数值未知**，但"LLM 不可靠做数值状态转移"这一结论是模型无关的架构原则，可放心采用。
- **崇祯制作人专访的工程细节**（步进式状态机、软硬双层、放弃 RAG、99% benchmark）来自多篇媒体专访交叉印证，置信度高；但其**代码实现细节未公开**，"1:1 照搬"是架构层面的同构，非字面照抄。
- **MASMP / SNAP / WHAT-IF**（arXiv）部分条目机制细节来自 HTML 版/摘要，**完整论文的实现细节需读原文核实**。

---

**给入局的最小一步行动**：在现有"规则引擎裁决 + AI 叙事"之间，先为赤壁场景手写一张 `precondition → completion_ratio` 表 + 一个 qwen function-calling 意图解析层，跑通"火攻缺东风→部分完成→玩家等东风→成功"这条因果链。这条链跑通，可控架空的地基就成了，其余都是叠加。

相关代码锚点（你已有的可控架空雏形）：`/Users/shuyizhang/Documents/code/history-app/api.py` 的 `counterfactual_variables`(L1058)、`forbidden_knowledge`/`_sanitize_intrigue_forbidden_knowledge`(L1848–1879)、世界状态构造(L1822–1839)、`time_travel_sessions`(L118)。