---
id: "0037"
title: "战略减法 — OC 主动不做的 8 件事(收口防 AI 新闻驱动二次入坑)"
status: accepted
date: 2026-06-20
deciders: [founder, architect]
consulted: [oc-revolution]
informed: [dev, qa, devops]
tags: [strategy, architecture, anti-pattern, subtraction, governance]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "Sprint 4 — Loop 增强 plan 收尾(战略减法集中钉死)"
trigger: "Loop 增强 plan 复用度盘点过程中,8 条已被各 ADR/MEMORY 反模式分别钉死的'不做'散落难追,需要一份集中收口"
supersedes: null
superseded_by: null
depends_on: ["0002", "0009", "0011", "0021", "0029", "0031", "0032", "0033"]
related_to: ["0019", "0034", "0036"]
kanban: ""
---

# 0037. 战略减法 — OC 主动不做的 8 件事

> **Y-statement**:在 Sprint 4 Loop 体系增强 plan 完整完成的 context 下,面对"AI 行业新闻每月都推一波新框架/新协议、容易二次入坑已经实证过的陷阱"的治理问题,我们决定**把 8 条已被分散在多个 ADR + MEMORY 反模式里的'OC 主动不做'明示集中到一份 ADR**,放弃"每条不做都散落在原 ADR 难追溯"。以达成**收口防误读、决策可一查、PR 必须先废止本 ADR 才能引入这 8 条之一**,接受**单一 ADR 列 8 条不做的形式略重(每条原 ADR 仍是真相源)**。

## Context and Problem Statement

OC 演化到现在(0001-0036 共 35 份正式 ADR)过程中,反复识别并拒绝了 8 条"按行业新闻看应该做"的进化路径。每条都有对应 ADR/MEMORY 反模式记录,但**分散难追**:新 PR / 新 agent 想"加个 Mem0 / 上个 LangGraph / 引 SELF Protocol" 时,需要分别翻多个 ADR 才能识别"这是被否过的"。

Loop 增强 plan 复用度研究(`docs/research` 临时分析 + plan 文件本身)明示要"把 8 条不做集中收口"。

## Decision Drivers

- **AI 行业新闻噪声大**:每月有新框架/新协议涌出,部分被实证为陷阱;OC 已踩过的坑需要清晰可查
- **新 agent 易误读**:oc-revolution / chief-consultant 等 meta agent 评估时,需要一个清单"先看这里有没有,有就别提"
- **PR 流程门**:对 PR 引入这 8 条之一时,要求**先废止本 ADR**(显式决议,不是默默接入)
- **不重写真相**:每条原 ADR/MEMORY 仍是真相源,本 ADR 只做指针

## Decision — 8 条 OC 主动不做的事

| # | 不做什么 | 撞哪个 ADR/反模式 | 一句话理由 |
|---|---|---|---|
| 1 | **SELF 集中协议**(把治理收成单一 SELF.md 集中壳) | CLAUDE.md "项目细节灌进全局" 头号反模式 + ADR 0033 反腐层 | OC 是 1→N 联邦式 as-code 治理(ADR + roster + HITL + reflux + 硬门 + validator);SELF 适合 0→1,叠加=反向工程 |
| 2 | **自治 outer reconcile loop**(headless agent 自动 dispatch) | ADR 0009 故意删 headless reconcile | 编排归 Hermes chat(单写者),外部手是异步 subagent;自治 outer loop 是偷偷造的第二个编排器 |
| 3 | **LangGraph / AutoGen 当 orchestrator** | ADR 0031(build vs buy)+ ADR 0032(thin council,not autogen)| 撞单写者大脑;OC 自己的"deterministic shell + agentic core"已是行业上游 |
| 4 | **Mem0 / Graphiti / Letta 记忆层** | ADR 0021(reflux 已是学习闭环)+ `docs/memory-layering-cross-project.md:60-66` 架构错配 | OC 三层联邦记忆 + reflux v2 是 SOTA;Mem0 entity-scope 无 project 原语;Graphiti namespace 软约定有泄漏 bug |
| 5 | **LLM-as-judge 当 stopping condition** | ADR 0002 三层成本铁律 + eval G1 铁律(`docs/research/team-eval-system-research.md:252`)| 凡能 execution validate 的禁 LLM judge;judge 偏差/同底模盲点已实证;hitl-assistant 角色让人当 stopping |
| 6 | **向量召回 / RAG 当主路径** | ADR 0029(三层意图 API,recall_* 直读无向量层)+ glue-only 原则 | OC 记忆是稀疏治理型,RAG 是密集事实型,架构错配;真碰瓶颈先用 SQL LIKE |
| 7 | **headless `claude -p`**(③ 计量池路径) | ADR 0009 + `brain-mcp/kanban_tools.py:11` "this module must never invoke claude -p" + 封号案例 [[oauth-haiku-shim-caused-account-ban]] | 封号实证案例;flat Max 订阅 OAuth token 当 API 后端 = 永久停权(2026-06-15 政策);`cc.sh lock` 守门 |
| 8 | **辩论对抗拓扑**(N agent 互辩 / debate game) | ADR 0032(council 是 thin primitive,not debate)+ 命题 1 研究"辩论一致同意错的结论"实证 | Council 是异议消化(分歧→artifact);多 agent 同底模辩论会 echo chamber + 烧 token + 一致鼓掌 |

## Decision Drivers per Item

- **每条对应一个真实踩过的坑或一个被实证为陷阱的方向**(不是审美驳回);对应 ADR / MEMORY 记录是真相源
- **本 ADR 只做指针 + 集中收口**,不重写每条的论证
- **新 PR/agent 想引入这 8 条之一**,流程:① 先看本 ADR;② 若必须做,先开一份新 ADR 显式废止本 ADR 对该条的禁令;③ PR 描述链接到新 ADR

## Consequences

- ✓ **决策路径单一**:任何"按理应该引入"的新框架/新协议,先在这里查;有则按流程走,没有再单独评估
- ✓ **新 agent 不误读**:oc-revolution / chief-consultant 评估"OC 是否要融入 X"时,本 ADR 是第一站
- ✓ **PR 流程门清晰**:CI 可设 lint 规则,引入相关依赖时提醒"看本 ADR"
- ✗ **形式略重**:每条原 ADR/MEMORY 仍是真相源,本 ADR 是指针;若原 ADR 更新,本 ADR 需手动同步(可接受;CI 守同步度可加,本期不做)
- ✗ **8 条不是排他**:可能漏掉某条已实证陷阱;漏了就补一条 ADR 0037 修订(本 ADR 是 living 文档)

## Re-evaluation Triggers

任何一条不做,可在以下条件下重新评估:
- 该陷阱所基于的事实(技术限制/政策/业界共识)发生明确改变(例:Mem0 加 project 原语、Anthropic 政策放开 OAuth 自动化)
- 重新评估必须通过开一份新 ADR(显式废止本 ADR 对应条款)+ 创始人裁决
- 不接受"行业潮流变了"作为单独理由(潮流不变事实)

## Validation

- 8 条都有对应 ADR/MEMORY 链接,可一查
- CI(可后续加):import lint 规则警告引入相关依赖(langgraph / mem0 / graphiti / letta / 等)
- 周期审计:每季度 oc-revolution 跑一遍本 ADR,核查"事实有没有变"

## Links

- 真相源 plan:`/home/claude-user/.claude/plans/loop-hermes-oc-hermes-hand-agile-scott.md`(§"主动不做的清单(写进 ADR 守住)")
- CLAUDE.md "反模式" 段(头号:项目细节进全局)
- ADR 0002, 0009, 0011, 0021, 0029, 0031, 0032, 0033(各条的真相源)
- MEMORY:[[oauth-haiku-shim-caused-account-ban]](封号实证,第 7 条直接证据)
