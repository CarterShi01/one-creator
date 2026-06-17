---
id: "0020"
title: "交互面落手 / 控制面落脑:手(CC)升为主座舱、大脑 webui 降为仪表盘+审批;新增 plan_request/plan_commit 意图通道 + consult 咨询面"
status: superseded
superseded_note: "plan_request + HITL 门已退役(②拆解改借 CC 的 Opus,§2.6;HITL 移除 §9.2);核心(控制面落脑 / plan_commit 单写者 / persona 失明 / CC 座舱)仍现行,并入 docs/design/system-model §2.6。本文当历史读,现状看设计文档。"
date: 2026-06-13
deciders: [founder, architect]
consulted: [dev, devops]
informed: [pm, qa]
tags: [architecture, interaction-plane, control-plane, brain-mcp, claude-code, hitl, planning, persona, operations]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-13 交互面落手 / 控制面落脑 调研 + P0-P5 实施"
trigger: "创始人要把主交互从大脑 webui 翻到外部手:webui 只看板审批,重的执行-审批-交互闭合在手"
supersedes: null
superseded_by: null
depends_on: ["0009", "0011", "0013"]
related_to: ["0007", "0010"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代(plan_request + HITL 门已退役(②拆解改借 CC 的 Opus,§2.6;HITL 移除 §9.2);核心(控制面落脑 / plan_commit 单写者 / persona 失明 / CC 座舱)仍现行,并入 docs/design/system-model §2.6。本文当历史读,现状看设计文档。)——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 🔧 **工具名注(2026-06-18)**:本 ADR 提及的 brain-mcp 工具(plan_commit→team_commit、consult→team_roster(question=…) 等)已按三层纵切重构为意图名。老名→新意图名完整映射见 [`docs/design/interaction-alignment.md` §9](../design/interaction-alignment.md)。

# 0020. 交互面落手 / 控制面落脑

> **Y-statement**:在"权威模型已对(ADR 0009/0010/0011:Hermes 唯一规划者 + board 控制结构唯一写者,
> 手=report-only 异步 subagent),但**人的座位放错**——厚对话在大脑 webui、手只是'切过去异步干活'"
> 的背景下,面对"创始人要交互以手为核心、决策以脑为核心,把重的执行-审批-交互闭合在手上"的诉求,
> 我们决定:**把控制面(plan/board/roster/skill/DAG/审批权)和交互面(人注意力 + 执行-审批-迭代环)
> 拆开**——手(CC)升为**主座舱**,大脑 webui 降为**仪表盘 + 审批屏**;补上唯一缺的结构件**"手发起→
> 大脑规划"的意图通道**(`plan_request` 出草案写 NOTHING → 手审 → `plan_commit` 由大脑单写者落卡)+
> **`consult` 决策信息只读面**;放弃"webui 当主聊天座舱""每个审批都绕大脑",**接受**手面从纯执行扩成
> "执行 + 请求规划 + 咨询"(只在 founder 座舱实例,打工手仍失明),以达成**少切窗口、重审批就地闭合、
> 大脑只管它该管的(决策/团队/skill/图)**。

## Context and Problem Statement

之前的隐含假设:所有交互以大脑 webui 为主,人在里面先操作,再切到外部手异步干活。问题:

1. **座位放错**。最厚的对话(规划来回磨、执行中审批)发生在 webui,而真正的工具、文件、最佳执行 UX
   都在手(CC:permission 提示、plan mode、IDE 集成)。人不停在"webui 想 / 切手做"之间来回。
2. **手缺一条腿**。今天 brain-mcp 手面(`server.py`)全是 `claim/work/complete` 纯执行,**没有任何
   "把目标交给大脑拆解"的入口**。人想从手发起一件事,只能回 webui 跟大脑聊——交互闭不到手上。
3. **审批过度集中**。执行中每个 HITL 门都倾向绕回 webui,而 CC 本就有原生 permission——大量审批本该就地闭合。

权威模型(单写者 / run-id / 失明)本身没错,**不动**。错的只是人的座位和这条缺的意图通道。

## Decision Drivers

- 交互以手为核心、决策以脑为核心(创始人诉求,第一性 = 控制面 ⟂ 交互面)。
- glue-only / 不锁死:骑开源手最好的执行 UX,别把 Hermes webui 做成跟 CC 竞争的座舱。
- 不破五条铁律:单写者 / 三层成本 / run-id / 在飞不可变 / board 真相源(ADR 0009/0010)。
- ADR 0011 失明的**真意**(被派干一张卡的 subagent 不能编排)要守住。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)拆面 + 补意图通道** | 权威不动、改动小、重审批就地闭合、骑 CC 原生 UX | 手面要扩(请求/咨询);要加 founder 座舱实例 | 扩面若失控→手能编排(用 persona 实例隔离化解) |
| B 维持 webui 主座舱 | 零改动 | 不解决座位/来回切;违背诉求 | — |
| C 让手直接写 board 结构(手当编排器) | 交互最闭合 | **破单写者铁律** + 破 0011 失明 | 双写者 race / 一致性崩 |

## Decision(落地机制)

1. **意图通道(P0,拱心石)**。手面新增受控两步,**不暴露裸 `think_decompose`/`plan_stage`**(ADR 0011 已窄掉):
   - `plan_request(goal)` → 复用 `think_tools.decompose_goal`(引擎①推理,**写 NOTHING**)出有依赖的子任务草案,
     回手在 CC 里渲染、和创始人审/改(**审批在手里**)。board 上此时**没有任何卡**。无状态:手自己拿着草案。
   - `plan_commit(subtasks)` → 复用 `plan_tools.stage_plan`(原生 `kanban_decompose` 结构落卡 + **dispatcher 硬门
     + HITL sticky-block** 安全外壳)。**这是唯一写 board 结构处,仍是大脑做**(经 MCP 工具在脑进程内落)。
   - 不想麻烦①:手(②强模型)自己拆好,直接 `plan_commit`。两条都汇到 `stage_plan`。
2. **persona 两实例 + 扩面**(P0/P4)。`plan_request`/`consult` 入 `HAND_SURFACE`;`plan_commit` 入
   `ORCHESTRATOR_ONLY`(落卡=控制动作)。**founder 自己的 CC 连 orchestrator 实例(`:8932`)= 座舱**,
   打工手/远程手仍连 thin `:8930`(失明、能 `plan_request` 出草案但**不能 commit**)。0011 失明真意不破:
   扩面只在创始人这一台,且谁都不直接写 board 结构。
3. **决策信息只读面 `consult(question)`**(P1)。聚合 `roster_query`(关键词/CJK-bigram 相关度)+
   `governance_check`(7 硬门)+ 缺口提示。不开 webui 也能问"派给谁 / 撞不撞门 / 有没有这能力"。只读不落卡。
4. **HITL 门两分**(P2)。**就地门**(改文件/跑命令/小额、可逆、本卡 scope 内)→ CC 原生 permission,不上 board;
   **升级门**(跨角色/跨项目 / `plan_commit` / 需大脑裁决)→ `kanban_block`/`report 'gate'` 进 webui 队列;
   **7 道永久硬门**→ 恒升级,不因"在手里"降级。见 `docs/inner-outer-loop-contract.md`。
5. **webui 降为仪表盘**(P3,分期)。默认视图 → 看板 + DAG 依赖图 + block/审批队列 + roster/skill/memory;
   chat 保留但降级(pure-chat 兜底)。随上游 kanban dep-graph PR 落地。
6. **日常入口 = 手**(P4)。`team/scripts/oc-cc.sh founder|worker` 一次接线;`cd <项目> && claude` 即按
   roots 自动 scope board(ADR 0004)。

## Consequences

- **正**:少切窗口;重审批就地闭合;大脑只管决策/团队/skill/DAG;权威模型零回归;复用被 0011 窄掉的
  `think_tools`/`plan_tools`(捡回作内部件,非重写)。
- **负 / 接受**:手面变厚(多 3 个工具);多一个常驻 orchestrator 容器(`:8932`);`consult` 的角色相关度
  是粗筛(确定性 bigram,非权威路由——真路由仍归大脑 decompose)。
- **不变量(验收红线)**:① board 控制结构唯一写者仍是大脑(`plan_request` 写 NOTHING,`plan_commit` 经脑落);
  ② 三层成本(规划①/执行② flat/永不③);③ run-id / 在飞不可变 / board 真相源不动;④ 打工手仍失明、不能 commit。
- **待办 / 反对意见**:与并行的 **ADR 0016(原生对齐 native-realignment)** 线合并时,`plan_request` 的预览
  解构器应与"删自造 router、改吃原生 decompose"方向对账——理想做法是若原生出现"dry-run decompose(只拆不落卡)"
  就替掉 `think_tools.decompose_goal`,保持 glue-only。本 ADR 在本支(master 9e516e5,0016 前)成立。

## Verification

- 离线:`brain-mcp/selftest_planreq.py`(plan_request 草案写 NOTHING / consult 只读+缺口 / plan_commit 安全外壳)
  + `selftest_persona.py`(plan_commit 在编排面、被 thin 面拒)+ `selftest_team.py`(consult)+ `selftest_think.py` 全绿。
- 在线(连 `:8932`):`plan_request` 返草案而 `kanban_list(ready)` 不含其卡;`plan_commit` 后卡落 board;
  thin `:8930` 调 `plan_commit` 被 `orchestrator-only` 拒。
- 手感:开一个 CC、不开 webui,跑完"发起→审 DAG→commit→claim→干→complete";webui 仅看 DAG + 审一个升级门。
