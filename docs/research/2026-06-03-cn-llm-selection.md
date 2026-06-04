# 国产大模型选型 — 入局可控架空需求

> 2026-06-03 ｜ 5 维度 43 条评测。结论：保持 Qwen 主力 + 局部混合。

# 《时空印证系统》国产大模型选型报告

> 架构前提：qwen + FastAPI，已封装 AsyncOpenAI client（换模型仅需改 base_url + key）。三层：L1 function calling 解析自由输入→结构化动作；L2 规则引擎 + LLM 合理性打分；L3 多立场历史人物叙事（正史考据、不出时代外知识）。

---

## 1. 模型 × 维度 评分矩阵

数据口径混用多个榜单（BFCL-V3/V4、SuperCLUE-Faith、Vectara HHEM、CharacterEval/SuperCLUE-Role），不同行不完全可横比，依据栏注明来源。

| 模型 | function calling | 正史考据/低幻觉 | 角色扮演质感 | 长上下文 | 价格档 | 国内合规备案 |
|---|---|---|---|---|---|---|
| **Qwen3 / Qwen3.x-Max（阿里）** | **高** — BFCL-V4 家族霸榜前9，Max 0.750；百炼原生 JSON Schema + FC | **中高** — Qwen3-14b/32b 幻觉 5.4%/5.9%(Vectara) 国产最低档；但 SuperCLUE-Faith 通义 29%、reasoning版更差 | **中高** — SuperCLUE-Role qwen1.5-72b 超 GPT-4，但非 RP 专训 | **高** — Qwen-Long/Coder 1M | **可控** — Flash ¥0.3起 / Plus ¥0.8+4.8 / Max ¥2.5+10 | **高** — 已备案+标准符合性评测，小程序最稳 |
| **DeepSeek-V3.2 / V4（深度求索）** | **中** — BFCL有收录但无V4一手分；strict模式有畸形JSON/tool_call退化bug(Issue#1069/#1244) | **高(指令版)** — V3系 3.9–6.3%(Vectara)全场最低；**但 R1 11.3–14.3%必须避开** | **中** — 无RP专项榜单 | **高** — V4 1M / 384K输出 | **极低** — V4-Flash output ~$0.28/M | **中高** — 已备案，建议走已备案云托管 |
| **GLM-4.6（智谱）** | **高** — BFCL-V3 GLM-4.5 Thinking 76.7%居首；推理中原生工具调用 | **中** — Vectara 9.5%；无古文正史专项 | **中** — CharacterGLM专训路线但旗舰RP需复核 | **高** — 200K | **低** — Flash档 ¥0.1/M；Plus ¥5/M | **高** — 2023/8首批备案；MIT开源可私有化自备案 |
| **Kimi K2.x（月之暗面）** | **中** — BFCL-V3 K2.5 仅 64.5%（第9-10）；但 Tau2 agentic 强 | **低** — Vectara K2-0905 17.9% / K2.6 10.8% 偏高 | **中低** — 长文强、RP非主打 | **高** — 256K | **中** — output $4/M 偏高 | **高** — 已备案 |
| **豆包 Doubao-Seed-1.6（字节）** | **中** — 官方支持FC+结构化输出，无公开BFCL | **高** — SuperCLUE-Faith 幻觉率 4% 全球第一；幻觉控制维度国内第一 | **中高** — 人文创作向，无RP榜单 | **高** — 256K | **可控** — 0-32K ¥0.8+8，特惠区output ¥2 | **高** — 云雀首批备案，微信外生态适配好 |
| **文心 ERNIE 4.x/X1（百度）** | **中** — 无BFCL专项；FC文档曝光度低于Qwen | **高** — 幻觉控制国内前三；古文标点100%/古诗词译95.83%(CSSN) | **中高** — SuperCLUE-Role 4.0 超GPT-4；知识图谱利考据 | **中高** — 4.0-turbo 128K | **偏高** — 4.0-turbo ¥20+60；4.5已部分开源 | **高** — 首批第一个备案 |
| **MiniMax M1/abab6.5s** | **中** — TAU-bench开源领先，JSON工程文档弱 | **中** — Vectara M2系 9.1–12.9% | **高** — CharacterEval RP专训档（星野/Talkie） | **极高** — M1 1M | **偏高** — abab6.5s ¥10/M 同价 | **高** — 首批备案；出海产品备案需单独确认 |
| **混元 Hunyuan（腾讯）** | **中** — 开源混合推理，Agent工具调用强，无BFCL分 | **中** — 无第三方幻觉率 | **中** — 无RP榜单 | **高** — 256K，大海捞针99.9% | **中** — standard ¥10同价（含降价/免费档） | **高** — 已备案；微信小程序生态最顺 |

> 空缺/低置信项：豆包/混元/文心无 Vectara 幻觉率第三方数据；GLM-4.6/DeepSeek 无 BFCL-V4 一手 overall 分；正史「文言口吻」无任何公开榜单——全部需自建评测集。

---

## 2. 按可控架空三层分别推荐

### L1 — 意图解析 / function calling（最可靠 + 便宜）
**首选：Qwen-Flash（主）+ 强约束 JSON mode。**
- 理由：BFCL-V4 Qwen 家族霸榜，百炼原生 JSON Schema + FC，与现有架构零迁移，Flash 档 ¥0.3 起高频可承受，已备案。
- **硬约束：必须关闭 thinking 模式**——Qwen thinking 模式不支持 structured output。system prompt 显式锁定 JSON schema，长多步链上 Qwen3-32b 有偶发格式漂移，加 schema 校验 + 失败重试兜底。
- **避雷：DeepSeek strict 模式**（畸形 JSON / tool_call 退化为纯文本 bug）——若用 DeepSeek 做 L1，务必关 strict、自建校验重试。
- 备选：GLM-Flash（BFCL 榜首背书，¥0.1/M 更便宜，但需双栈接入）。

### L2 — 合理性裁判（分类打分 + 便宜）
**首选：DeepSeek-V3.2 指令版（非 R1）。**
- 理由：幻觉率全场最低（5.3–6.3%）、价格极低，judge 是高频低难度分类任务，对 FC 生态要求低，OpenAI 兼容易接。
- 次选：Qwen-Flash（同栈省事，judge 无需切供应商时直接复用 L1 模型）。
- **避雷：DeepSeek-R1 / Qwen-Thinking / QwQ 等 reasoning 版**——幻觉随推理反升，judge 只需打分不需长链推理。

### L3 — 历史人物叙事（考据 + 角色质感 + 文言口吻）
**首选：豆包 Doubao-Seed-1.6（叙事主力）或 Qwen-Plus（同栈主力）二选一。**
- **若把「不穿帮」放第一位 → 豆包**：SuperCLUE-Faith 幻觉率 4% 全球第一，是国产「周瑜不引用唐诗」最强护栏基线。代价是引入第二供应商。
- **若把「零迁移 + 成本」放第一位 → Qwen-Plus/Max 指令版**：128K+ 上下文承载全量状态，角色扮演 SuperCLUE-Role 超 GPT-4，同栈。代价是裸用幻觉高于豆包，必须靠强护栏补。
- **古文质感补强：文心 ERNIE**（古文标点 100% / 古诗词翻译 95.83%，知识图谱利考据）可作文言口吻的 A/B 候选。
- **三层共识护栏（无论选谁，L3 必做）**：
  1. 全量状态注入 + 「只准引用状态内给定事实，禁止补充任何状态外历史细节」强约束——用户放弃 RAG 用全量状态的方向是对的，让模型只做措辞不做回忆。
  2. L3 一律用 **instruct/对话版**，禁用 reasoning 版（R1/QwQ/Thinking 幻觉更高）。
  3. SuperCLUE 数据显示「自由生成」类任务幻觉暴跌（89→43 分），冷僻文史（科举/职官）所有模型普遍崩盘——考据细节不能靠模型记忆，必须写进状态或加考据校验层。

**混合落地组合（推荐）：** L1 = Qwen-Flash；L2 = DeepSeek-V3.2（或 Qwen-Flash 同栈）；L3 = Qwen-Plus 主力 + 豆包做高敏感正史场景的低幻觉兜底。

---

## 3. 是否该换掉 qwen？

**明确建议：保持 Qwen 为主架构，按需混合，不整体迁移。**

**Qwen 够好的项（无需换）：**
- **function calling / JSON 遵从**：BFCL-V4 家族霸榜，百炼原生 JSON Schema——这是 L1 的命门，Qwen 是国产最成熟工程链，没有更优解。
- **合规备案**：已完成生成式 AI 备案 + 标准符合性评测，小程序过审最稳，换厂商要重做备案公示。
- **成本**：Flash ¥0.3 起，分档可控，L1 高频完全可承受。
- **长上下文**：Qwen-Long/Coder 百万级，足够放弃 RAG 用全量状态。
- **低幻觉（中小档）**：Qwen3-14b/32b 5.4%/5.9%（Vectara）已是国产最低梯队。

**可能被超越的项：**
- **正史低幻觉（自由叙事场景）**：SuperCLUE-Faith 通义 29% vs 豆包 4%——L3 裸叙事豆包更稳。这是**唯一**值得引入第二供应商的点。
- **极致低价 judge**：DeepSeek-V3.2 更便宜且幻觉更低，L2 可外挂。
- **纯 RP 沉浸感**：MiniMax/CharacterGLM 专训路线拟人化更强，但 Qwen 角色扮演已超 GPT-4，差距非决定性。

**换模型收益 vs 迁移成本：**
- 迁移成本：**极低**（AsyncOpenAI client 换 base_url + key），但**合规成本不低**——每个新供应商需各自备案公示模型名 + 备案号，多供应商 = 多份合规义务。
- 收益：仅 L3 低幻觉一项有实质提升，且可通过强护栏 + 全量状态注入大幅压缩 Qwen 裸用的幻觉差距。

**结论：保持 Qwen 主力（L1+L3 主），L2 可选 DeepSeek-V3.2 省成本，L3 对高敏感正史场景可选豆包兜底。这是「保持 + 局部混合」，不是迁移。**

---

## 4. 落地选型与风险

### 接入方式
- 现有 AsyncOpenAI 封装直接复用：Qwen 走百炼 OpenAI 兼容端点（`dashscope...compatible-mode/v1`）、DeepSeek 走官方 OpenAI 兼容端点、豆包走火山方舟。三者皆 OpenAI 兼容，多模型路由在应用层用 `model` + `base_url`/`key` 三元组切换即可。
- L1 用 `response_format={"type":"json_object"}` + 传 JSON Schema；**Qwen 必须 `enable_thinking=False`** 才能启用 structured output。

### 价格测算（人民币/百万 token，以官网为准）
| 节点 | 模型 | 频次 | 单价档 |
|---|---|---|---|
| L1 解析 | Qwen-Flash | 高频（每玩家每回合） | 输入 ¥0.3 起 |
| L2 打分 | DeepSeek-V3.2 | 高频 | output ~$0.28/M（约¥2级） |
| L3 叙事 | Qwen-Plus | 低频 | ¥0.8 输入 / ¥4.8 输出 |
| L3 兜底 | 豆包 Seed-1.6 | 极低频 | 0-32K ¥0.8+8 |

> 阶梯计价坑：豆包/Qwen-Max 超 32K 后单价跳档，全量状态注入务必在应用层做 context 长度路由，避免误入高价档。缓存命中（系统提示/角色设定/正史背景常驻）能大幅降本——Qwen/DeepSeek/Kimi 均有 cache hit 低价。

### 合规备案注意（小程序过审硬门槛）
- 所用每个模型都须已完成网信办生成式 AI 备案，且**在产品内公示模型名 + 备案号**。
- Qwen、DeepSeek、豆包/云雀均已备案——可用。最大坑是「用未备案模型」或「未公示备案号」。
- **多供应商 = 多份公示义务**；若想最小化合规面，可全程 Qwen 单供应商（L2/L3 牺牲一点成本/幻觉换合规简单）。
- 私有化自托管（GLM-4.6 / 混元 / ERNIE 4.5 开源）需自行备案，运维成本自担——除非有强数据合规诉求，否则不建议。

### 必须自己跑的 benchmark（公开数据无法替代）
1. **L1 function-calling 遵从率压测（最高优先级）**：用你真实的 L1 prompt + 动作 schema，跑 Qwen-Flash vs DeepSeek-V3.2-Flash vs GLM-Flash，统计 **JSON 合法率 / schema 命中率 / 工具选择准确率 / 多步链格式稳定性**。BFCL 是通用榜，不代表你的 schema。
2. **L3 正史穿帮率自建评测集**：构造「周瑜引用唐诗」「张昭谈科举进士」类陷阱 prompt，跑 Qwen-Plus vs 豆包 vs 文心，人工标注时代外知识 / 编造硬伤率。**无任何公开榜单覆盖三国正史 + 文言口吻**——这块必须自测。
3. **冷僻文史细节抽样**：科举/职官/历法等冷门正史，验证「全量状态注入」是否真能压住模型记忆幻觉。

### 低置信 / 诚实标注
- 🟡 GLM-4.6、DeepSeek-V4 **无 BFCL-V4 一手 overall 分**——FC 排名为旁证推断。
- 🟡 豆包、混元、文心 **无 Vectara 第三方幻觉率**——豆包低幻觉依据是 SuperCLUE-Faith（中文 8000 样本，可信度较高但榜单单一）。
- 🔴 **「文言口吻 / 三国正史质感」零公开榜单**——所有相关判断均为间接推断，confidence 低，**必须以自测为准**。
- 🟡 各家价格随版本频繁波动（DeepSeek 限时折扣、各厂价格战），落地前以官网当前档位为准。

---

### 一句话结论
**保持 Qwen 为主（L1 function calling + L3 叙事主力，合规与零迁移是决定性优势）；L2 合理性打分外挂 DeepSeek-V3.2 省成本；L3 高敏感正史场景用豆包做低幻觉兜底。整体「保持 + 局部混合」，落地前必跑两个自建 benchmark：L1 JSON 遵从率、L3 正史穿帮率。**