---
doc: design
title: "L2 通用平台 — 特性与约束(可投影/可移植性模型)"
status: current
adrs: ["0024", "0009", "0016"]
last_reconciled: "2026-07-04"
---

# L2 通用平台 · 特性与约束

> **OC 当前状态设计章节。** L2 = 三层能力栈(见 [`system-model.md`](system-model.md) §工具层抽象)里的**通用平台层**:
> Claude Code · OpenAI Codex · Cursor · Windsurf · Cline · GitHub Copilot · Google Antigravity · Gemini CLI · OpenCode · Goose … 这类**配置文件驱动的编码助手**(~30 个,ruler 名单)。
> 本章定义它们的共性特征、约束,以及"把一只手(如 CC)的能力平移到另一平台"的可移植性判据。

## 0. 一页结论

- **L2 = 一个闭环的强力 LLM 外脑(内核碰不到)+ 一套可投影的 `profile × project` 网格(挂 MCP/skill/rules)。**
- **能跨平台投影的核心只有两根正交轴:`profile`(谁/agent,有些平台叫 subagent)× `project`(在哪/作用域)。** skill/mcp/rules 是填进网格的内容(1.5 公民),不是轴。
- **定义性内核 = 每个 L2 自带独立 LLM loop**(闭、看不进、改不了)——它是"借力点",也是所有约束的根源。
- **可移植性两梯队**:① 能投影核心(MCP + profile/subagent + rules + skill)**普遍可平移**(MCP 是总闸:支持 MCP=12 意图能注入=能当 OC 手);② **自动化层(hooks + slash 命令)是平移悬崖**(无跨平台标准,各平台自有或没有)。

## 1. 定义性内核:独立 LLM loop

每个 L2 平台**自带一个闭环 agent loop**(读上下文 → 推理 → 调工具 → 循环),用自己的模型。这决定了它的位置:
- **vs L3**:L3 是无脑端点(没 loop);L2 是**会推理的外脑**——OC"借力"的对象。
- **vs L1**:L1(Hermes)的 loop 是 OC 能控的**开环**;L2 的 loop 是**闭的、看不进去的**(闭源)。

→ OC 碰得到的只有它的**外围配置**(profile/project/能力),**碰不到它的 loop**。"借它的脑、用 reflux 把学到的捞回 L1"——正源于此。

## 2. 两根正交轴:profile × project(投影核心)

除"配置文件驱动"(介质)外,L2 平台在结构上最大的两个特征 = 两根正交轴,**与 Hermes 的组织法一一对齐**:

| 轴 | 是什么 | L2 平台里 | Hermes 里 |
|---|---|---|---|
| **profile** | 谁 / 哪个 agent(人格/角色) | subagents + rules(`.claude/agents/`、`.cursor/…`) | roster 角色(全局复用) |
| **project** | 在哪 / 哪个域(作用域:项目级 vs 全局) | 配置落点:repo 内(`./.claude`、`AGENTS.md`)vs 全局(`~/.claude`、`~/.codex`) | 一脑 N 项目 + `project:` 标签(ADR 0004/0024) |

- **正交**:一个 profile 跨多 project;一个 project 用多 profile → 一张 `profile × project` 网格。**Hermes 的核心组织 = 一脑 × 全局 profile 花名册 × N project。**
- **这是"投影"成立的根本**:OC 的两根轴 1:1 映到每个平台的两个配置维度(profile→subagent 配置;project→项目级 vs 全局落点)。**所有平台都是这同一套两轴结构,所以一处声明能投到任意平台。**

## 3. 能力 = 填进网格的 1.5 公民(不是第三根轴)

`skill / mcp / rules` 是**放进 `profile × project` 网格格子里的装备/内容**,不是组织轴(它被 profile 携带,不与之正交)。
**现状落点**:scope 由 `team/core/resources.yaml` 的 labels(`project` / `division`)+ `team/core/roster.yaml` 的 bind 承载 —— 即 1.5 公民的作用域,正是用 `(project × profile/role)` 两轴坐标表达的。详见 [`team-roster.md`](team-roster.md) 1.5 公民 + [`capability-projection-plan`](../research/capability-projection-plan.md)。

## 4. 五特征 / 五约束

**特征(是什么):**
| # | 特征 | 性质 |
|---|---|---|
| 1 | 自带独立 LLM loop(闭环、自有模型) | ★定义性内核 = 借力点 |
| 2 | profile 轴(可配 agent/subagent) | 投影核心·谁 |
| 3 | project 轴(项目级 vs 全局落点) | 投影核心·在哪 |
| 4 | 可配能力(MCP/skill/rules,填进网格) | 投影内容·what |
| 5 | 配置文件驱动(AGENTS.md/.mcp.json/…) | 介质=让 2–4 可投影 |

**约束(碰不到 / 要让步,全部源自"loop 是闭的"):**
| # | 约束 | 根因 |
|---|---|---|
| 1 | loop 内部不可见、不可改——只能用 config + 喂的任务影响它 | 闭源闭环 |
| 2 | 它的学习/记忆是自己的,不进 Hermes loop → **必须 reflux 回流**(护城河命门,ADR 0021) | loop 各自独立 |
| 3 | 扩展机制各不同(hooks/commands/生命周期)——别指望统一 | 无跨平台扩展标准 |
| 4 | 能力暴露必须收窄(不铺平)——调不到它的工具选择,工具多它就退化 | 碰不到它的 loop |
| 5 | 不灵活、适配性差一级,它说了算——OC 适配它而非反过来 | 不是你的 |

## 5. 跨平台对齐分层(评估"是否支持"前必须分清三类)

| 概念 | 30 平台对齐? | 性质 |
|---|---|---|
| **profile + project** | ✅ 几乎全对齐 | 平台原生结构 = 投影核心 |
| **能力内容(MCP/skill/rules)** | 🟡 普遍但部分 | 有标准(MCP/SKILL.md/AGENTS.md),各平台覆盖不全 |
| **hooks** | ❌ 不对齐 | CC 特有(+少数);各平台自有生命周期或没有 |
| **brain-mcp 12 意图**(work_*/team_*/learn/recall_*) | ❌ 不是平台特征 | **OC 叠加层**:经 MCP 轴注入,任何支持 MCP 的平台都能调,无一平台原生有 |

→ **12 意图不是"平台对齐特征",是 OC 往平台塞的控制/学习面**(走 MCP 轴),把通用 L2 loop 变成"参与 OC 看板/学习的手"。hooks 是 CC 一家扩展机制。

## 6. 可移植性评估(把 CC 的能力平移到其他平台)

> ⚠️ **ruler 表 ≠ 平台真实能力**:ruler 那张表是"ruler 现在能自动投什么"(下界),不是平台原生能力。例 Cline 原生支持 MCP,但 ruler 表 MCP 列是"—"(ruler 没写它的 MCP 配置,≠ Cline 不支持)。评估平移看**平台原生支持**,其次才看 ruler 是否帮投(不投则 OC 自写)。

**CC 能力 → 平移难度:**
| CC 能力 | 平移 | 风险 |
|---|---|---|
| MCP(=12 意图载体 + 外部工具) | 平台支持 MCP 即接 | ✅ 低(**总闸**:支持 MCP = 能当 OC 手) |
| subagent / rules / skill | 标准化,ruler 可投 | ✅ 低 / 🟡 中(skill 覆盖部分) |
| **hooks**(自动化层:开场 surface/board-feedback/reflux/equip-init) | 各平台机制不同/或无 | ❌ **高·平移悬崖** |
| **slash 命令**(/work /team /learn /brain /equip 假肢) | 各平台机制不同/或无 | ❌ **高·平移悬崖** |
| permission 模式 | 各平台档位不同 | 🟡 中 |

**可移植性矩阵**(✓=原生支持/已知可投,?=需逐平台核实;hooks/命令列无硬数据,正是最该查的):
| 平台 | MCP | subagent | skill | rules | hooks | slash命令 |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| Claude Code(基准) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| OpenAI Codex | ✓ | ✓ | ✓ | ✓ | ? 弱/无 | ? |
| Cursor | ✓ | ✓ | ✓ | ✓ | ? 有限 | 部分 |
| Windsurf | ✓ | ?有限 | ✓ | ✓ | ? | ? |
| Cline | ✓原生 | ? | ? | ✓ | ✗ | ✗ |
| Copilot | ✓ | ✓ | ✓ | ✓ | ? | ? |
| Gemini CLI / OpenCode / Goose | ✓ | 部分 | 部分 | ✓ | ? | ? |
| Antigravity | ? | ? | ? | ✓(ruler) | ? | ? |

**两梯队结论:**
- **"当不当得了 OC 的手" 看 MCP**(总闸,多数过)——支持 MCP → 12 意图整套控制+学习面能注入 → 可当手。
- **"能不能复刻 CC 丝滑体验" 看 hooks + 命令**(多数不过或打折)——CC 的自动化层 + 假肢命令**没有跨平台标准**,平移时按平台各自机制重写或降级。
- 平移 = 核心能力(MCP/profile/skill/rules)大多能过 + 自动化/假肢层是真正会断的地方。

## 7. 与 OC 的关系(投影怎么落)

- **投影核心**:`ruler` 投 L2 编码手(profile/skill/mcp/rules → 各平台原生);`gen-profiles`/`install-team` 投 Hermes(它也是配置文件驱动的 agent 平台,但 ruler 名单里没有它 → OC 自投,= Hermes "被管理平台" 的那顶帽子)。详见 [`../research/capability-projection-plan.md`](../research/capability-projection-plan.md)。
- **控制/学习面注入**:brain-mcp 12 意图经 MCP 轴注入任一支持 MCP 的平台(bridge);执行学到的经 **reflux 回 L1**(ADR 0021)——这是"借 L2 脑却不锁死"的命脉。
- **框架不在 L2**:CrewAI/AutoGen/LangChain 等是**代码定义的 agent 框架**(无配置文件靶子),ruler/投影投不了它们;OC 的编排靠 Hermes,不靠这类框架,故非缺口。

## 关联
- **姊妹章 [`platform-projection.md`](platform-projection.md)** —— 互补:**那章讲"投影机制"**(L2 引擎抽象 open-closed、加一只手的代价、命令/hook 物化 adapter、brain-mcp 零改动);**本章讲"平台本身"**(特性/约束/可移植性)。机制怎么落看那章,平台是什么/能不能平移看本章。
- ★ [`resource-model.md`](resource-model.md)(ADR 0047/0048)—— 资源**底座/资源(内容件·服务件)/profile 三层** + profile 自包含分发 + 两使用模式;本章"L2 平台两轴/1.5 公民"在那里被分层精化(底座=普遍前提、不进 roster)。
- [`system-model.md`](system-model.md)(三层能力栈 · profile 第一公民 · 两条投影路径)· [`team-roster.md`](team-roster.md)(1.5 公民)· [`../research/capability-projection-plan.md`](../research/capability-projection-plan.md)(投影层实施)· ADR 0024(能力联邦)· 0009(Hermes 中心 + 外部手)· 0029(L2 引擎抽象)· 0021(reflux)。
