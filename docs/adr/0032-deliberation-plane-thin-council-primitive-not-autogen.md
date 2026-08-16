---
id: "0032"
title: "议事面缺口:新增薄 council/deliberate 原语(真 profile 经 brain-mcp 状态机轮流议事),偷 AutoGen 的 speaker-selection + termination,不接 AutoGen 框架"
status: accepted
date: 2026-06-19
decision: "为 OC 补上缺失的【议事面】:新增一个薄自建原语 team_discuss(question, panel, rounds, mode)(或等价的 ADR-0019 workflow 模板 council-discuss)——由一个 moderator profile 主持,按 speaker-selection 轮流调用 panel 里的【真 Hermes profile】(经 brain-mcp,带各自 SOUL/记忆/skill),共享 transcript 喂下一位,每轮判 termination,收敛后产出【议事纪要(共识 + 保留意见/分歧点)】作为 artifact 落卡/进 notebook/回流记忆。只偷 AutoGen 的两个模式(speaker-selection 谁下一个说 + termination condition 何时停),不把 AutoGen(或 CrewAI)当框架接进来。议事面与编排面并列、都落脑、都让 Hermes 当单写者;议事面只产出决策建议,不自己派活、不路由手。"
why: "OC 有编排面(kanban orchestrator,回答'谁来干',形状=DAG handoff)但没有议事面(回答'我们该怎么决定',形状=多方轮流发言、循环到收敛)。现状只有 chief-consultant(单个顾问)+ plan_tools(单个规划者意图通道)+ kanban(卡间是 handoff summary,不是辩论)——没有任何'多 profile 围坐互驳到共识'的原语。这块能力是真缺口(ADR 评审、idea-factory 魔鬼代言人 critique、设计取舍都在等它)。AutoGen 的独特价值恰好就是这个形状,但接 AutoGen 当框架有结构性失分:要让【真 profile】参与辩论,每轮发言必须是一次真实 Hermes profile 调用,而 AutoGen 只能把 agent 降成 system-prompt+model——于是要么把 profile 掏空成空壳(丢记忆/身份/skill,违背'多 profile 讨论'本意),要么让 AutoGen 每轮回调真 profile、自己退化成 loop 驱动器(而 loop 驱动器 OC 已有=ADR-0019 workflow 层 + brain-mcp profile 调用)。叠加 glue-only / 单写者 / 学习回流三条硬约束:AutoGen 里跑的辩论对 kanban/记忆/run-id 不可见,绕过单写者、断学习回流(护城河)。故借模式不接框架。"
design_refs: ["interfaces"]
deciders: [founder, architect]
tags: [architecture, deliberation-plane, control-plane, multi-agent, autogen, build-vs-buy, glue-only, brain-mcp, council]
project: "one-creator"
depends_on: ["0020", "0019"]
related_to: ["0009", "0010", "0021", "0012", "0011"]
agent: architect
model: claude-opus-4-8
session: "2026-06-19 多 profile 议事能力缺口调研 + AutoGen build-vs-buy"
trigger: "创始人:总觉得体系里缺一个'多个 profile 讨论、基于状态机、像 loop'的能力;问 AutoGen 要不要接、接到哪里"
---

# 0032. 议事面缺口:薄 council 原语,不接 AutoGen 框架

> **一句话(Y-statement)**:在"OC 已有编排面(kanban orchestrator,DAG handoff)但缺议事面(多方轮流发言、循环到收敛),而 AutoGen 的独特价值恰好就是这个形状"的背景下,面对"要不要把 AutoGen 接进来、接到哪里"的问题,我们决定**在 OC 内新增一个薄自建议事原语 `team_discuss`(让真 Hermes profile 经 brain-mcp 状态机轮流议事),只偷 AutoGen 的 speaker-selection + termination 两个模式**,放弃"把 AutoGen/CrewAI 当框架接入",以达成**补上缺失的议事面、参与者是带记忆/身份的真 profile、纪要回流脑、零新增编排器/服务**,接受**自己实现 speaker-selection/termination 的薄成本**。

## Context and Problem Statement

OC 当前两个"面"只补齐了一个:

| 面 | 回答的问题 | 现状 | 形状 |
|---|---|---|---|
| **编排面**(orchestration) | "谁来干这活" | ✅ Hermes kanban orchestrator(ADR 0009) | DAG 交接,顺序/并行,**不对话** |
| **议事面**(deliberation) | "我们该怎么决定" | ❌ **缺** | 多方轮流发言,循环到收敛 |

实证(2026-06-19 brain-mcp/team 现状核实):
- Hermes 卡间信息 = `build_worker_context` 的 **handoff summary**——是"交接",不是"辩论"。
- `chief-consultant` = **单个**顾问的只读咨询(`team_roster(question=…)`),不是 panel。
- `plan_tools`(`plan_request`/`plan_commit`,ADR 0020)= **单个**规划者的意图通道。

→ "让 architect、security、oc-revolution 三个 profile 就一个设计取舍互相驳、循环到共识/明确分歧"——这个能力 OC **没有**。这是创始人反复要做架构取舍时真正缺的工具。

## Decision Drivers

- **议事面 ⟂ 编排面**(第一性):议事产出"决策建议",编排产出"任务派发";两者不同面,议事原语**不得**自己派活/路由手(否则变成第二个编排器,撞 ADR 0009/0010 单写者)。
- **参与者必须是真 profile**:带 SOUL/记忆/身份/skill 才叫"多 profile 讨论";空壳角色不算。
- **glue-only / 不锁死**(CLAUDE.md 总纲):能借模式就借模式,别吞框架。
- **学习护城河不能断**(ADR 0021):议事过程/纪要要回流脑,不能跑在大脑看不见的地方。
- **五条铁律不破**(ADR 0009/0010):board 单写者、run-id、三层成本、在飞不可变、board 真相源。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)薄自建 `team_discuss` 原语 + 偷 AutoGen 两模式** | 参与者=真 profile(经 brain-mcp);纪要回流脑;复用 ADR-0019 workflow + 现有 profile 调用;零新增编排器;议事面 ⟂ 编排面清爽 | 要自己实现 speaker-selection/termination(薄,~一两百行) | 议事原语若失控自己派活→撞单写者(用"只产出 artifact、不落结构卡"约束化解) |
| B 接 AutoGen 当框架 | 成熟 GroupChat/speaker-selection/termination,对话模式最丰富 | 要让真 profile 议事须每轮回调 Hermes→AutoGen 退化成 loop 驱动器(已有);否则 profile 被掏空成壳;辩论对 kanban/记忆/run-id 失明,**断学习回流** | 第二个会话编排器 / 护城河漏粮 / 锁死 |
| C 不做 / 临时 prompt 拼 | 零改动 | 缺口仍在;每次手搓、不可复用、不回流 | 决策质量长期靠人单点 |
| D 上 LangGraph 跑状态机 | 状态机/checkpoint 最强 | 同 B 的失明问题;且它是图引擎不是"多方对话",speaker-selection 还得自己写;重 | 同 B + 上手最重 |

**为什么不是 AutoGen(build-vs-buy 关键)**:这次和 ADR 0031(workflow 引擎)、CrewAI 评估同构——外部框架在硬约束上结构性失分。AutoGen 的真价值是 **speaker-selection + termination 两个模式**;但要让**真 profile**(而非角色壳)参与,每轮必须经 brain-mcp 调真 Hermes profile,AutoGen 就只剩一个 loop 外壳,而 loop 外壳 OC 已有(workflow 层 + profile 调用)。把模式偷过来(读其 GroupChat 设计)即可,依赖不必背——同 team-ops "借 harness 方法论不吞框架" 的先例。

## Decision(落地机制)

1. **新增议事原语**:brain-mcp 工具 `team_discuss(question, panel=[role…], rounds=K, mode)`,或等价 ADR-0019 workflow 模板 `council-discuss`(运行态=kanban 卡,webui 既有看板即其 UI)。二选一以最小 glue 为准(倾向先 workflow 模板,复用 0019 引擎、零新常驻件)。
2. **moderator + panel**:一个 **moderator profile**(可复用 `chief-consultant` 或新设 `council-chair`)主持 → 按 **speaker-selection**(round-robin / moderator-LLM 选 / 状态机转移,**偷自 AutoGen**)轮流调用 panel 里的**真 profile**(经 brain-mcp,带各自记忆/身份/skill)→ 每轮把**共享 transcript** 作为上下文喂下一位。
3. **termination**(偷自 AutoGen):到 K 轮 / moderator 判达成共识 / 检出死锁僵局 → 停。防跑飞:`rounds` 硬上限 + 三层成本计量(议事=多次 profile 调用,计量纪律照旧)。
4. **产物 = 议事纪要**:共识 + 保留意见/分歧点 + 建议。作为 **artifact 落卡 / 进 notebook / 回流记忆**(ADR 0021),供创始人拍板。**议事面只产出建议,不派活、不路由手、不写 board 控制结构。**
5. **骑现有决策面**:议事面接在 ADR 0020 的决策面(plan_tools / consult)那条线上,不另起孤岛;`team_discuss` 入 `HAND_SURFACE`(只读决策辅助),落卡仍归大脑单写者。

立即吃掉它的场景(=缺口为真的证据):
- **ADR 评审**:`oc-revolution` 提案 → council 让 architect/security/finance 驳一轮 → 出共识+分歧 → 创始人拍板。
- **idea-factory 魔鬼代言人 critique**:proposer vs skeptic = 一个 2-agent 状态机辩论 = 议事原语的最小实例。
- **设计取舍 / 选型**:多角色围辩 + 收敛纪要(即创始人近期反复在做的事)。

## Consequences

- **正**:补上议事面;参与者是带记忆/身份的真 profile;纪要回流脑(护城河不断);复用 ADR-0019 + 现有 profile 调用,零新增编排器/服务;议事面 ⟂ 编排面,职责清爽。
- **负 / 接受**:自己实现 speaker-selection/termination(薄);多一个 moderator 角色;议事=多次 profile 调用,有 token 成本(靠 `rounds` 上限 + 三层成本门约束)。
- **不变量(验收红线)**:① 议事原语**只产出 artifact,绝不写 board 控制结构、不派活**(否则=第二个编排器,撞 0009/0010);② panel 成员是**真 profile**(经 brain-mcp 调用),非空壳;③ 议事过程/纪要回流脑(0021),不跑在大脑看不见处;④ 三层成本 / run-id / 单写者不动。
- **记忆模型(2026-06-19 定,a 案)**:`hermes chat -q --quiet` 无 skip-memory flag → 各轮以 `skip_memory=False` 跑,**不强求 skip_memory=True**。后果=各 panelist 记自己那部分、主持人 chief-consultant 累积全局议事史(=主持人记得它主持过的会),接受 background_review 据此造 skill。判定:低频"开会"功能下**无害且有用**(角色按视角积累经验),非污染。最终 memo 仍经 `learn_deposit` 回流项目记忆(v1)。
- **AutoGen-依赖 tripwire(主动留的复查条件)**:仅当辩论参与者**不是真 profile 而是大量一次性可抛弃角色**(典型=idea-factory 源③ 的"深度模拟用户专家组",见该项目演进岔路),且需要成熟 auto speaker-selection、不在乎 Hermes 记忆/身份时,再评估把 AutoGen 作为**那一个有界黑盒 worker**(L3,藏在一个 MCP tool 后面)接入——**仍不作编排器**。现在不需要,别提前上。
- 改了设计章节(=`design_refs`):accept 时在 `docs/design/2-interfaces/interfaces.md` 补"议事面"节(与 §2.6 控制面并列),或新建 `docs/design/deliberation.md`;同 PR 落地。

## Verification(accept 时补)

- 离线:`team_discuss` selftest——草案纪要写 artifact 而 `kanban_list(ready)` 不含其派生结构卡(证"不派活");panel 调用确为真 profile;`rounds` 上限生效;termination 在共识/死锁/到顶三条件下各停。
- 在线:对一个真设计取舍跑一轮 council(panel=architect/security),webui 看到议事卡 + 纪要 artifact;创始人据纪要拍板,落卡仍走 `plan_commit`(大脑单写者)。
- 反例守门:thin 手面调 `team_discuss` 只能拿建议、拿不到派活能力(议事面 ⟂ 编排面)。

> 注:这是**决策档案(proposed,待 accept)**,不是现状参考。议事面**现在/将来**怎么设计的看 `docs/design/`;本文过期会被加历史 banner。
