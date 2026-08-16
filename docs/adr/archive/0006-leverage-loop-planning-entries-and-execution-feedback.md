---
id: "0006"
title: "杠杆环:plan 双入口(在场=CC/Max,离场=可插拔①/Opus-API)+ 主厨边做边写的看板回流"
status: superseded
date: 2026-06-10
deciders: [founder, architect]
consulted: [dev]
informed: [qa, pm]
tags: [architecture, kanban, planning, leverage, hitl, brain-mcp, engines]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-10 杠杆环讨论(plan 双入口 + 执行回流)"
trigger: "完成 #1 杠杆环后讨论:plan 该用哪个引擎拆卡 + 关自动驾驶后执行状态如何回流看板"
supersedes: null
superseded_by: "0009"   # plan 双入口(brain-mcp 编排面 plan_stage/prepare_goal/delegate/think_*)已删:编排归 Hermes(ADR 0009),手面收窄按 ADR 0011 重建;执行回流(outbox/report)re-home 到 ADR 0008/0010
depends_on: ["0002", "0004"]
related_to: ["0005"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0009](0009-hermes-centric-orchestration-external-hands-as-async-subagents.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 🔧 **工具名注(2026-06-18)**:本 ADR 提及的 brain-mcp 工具已按三层纵切重构为意图名(work_*/team_*/learn_*/recall_*),写/家务原语下沉 cockpit。老名→新意图名完整映射见 [`docs/design/interaction-alignment.md` §9](../design/interaction-alignment.md)。

# 0006. 杠杆环:plan 双入口 + 主厨边做边写的看板回流

> **Y-statement**:在 #1 杠杆环(目标→①前置拆卡→你②执行)已落地、且确认"人在环"必须**关掉自动 spawn**
> 的背景下,面对"拆卡该用哪个引擎(便宜①还是强 Opus)"与"关了自动驾驶后执行状态怎么回流看板"两问,
> 我们决定:**(A) 保留 plan 的两个入口,它们是同一个函数、只是入口不同**——在场=你在 CC 里问、CC 走
> **Max 订阅(②)** 现场拆;离场=无人值守预备菜,引擎**可插拔**(默认 **① LKEAP**,创始人可显式接 **Opus
> API key**),**离场绝不用订阅 OAuth 当后端**(=封号 shim);**(B) 执行回流走"主厨边做边写"**——看板是
> 单一共享真相源,CC 执行时用 brain-mcp kanban 工具回写 claim/comment/complete/block,**关自动驾驶=关
> spawn、留 promote**(`complete` 内部 `recompute_ready` 自动放行下游)。放弃"只用①拆卡(质量天花板低)"
> 与"两块板做同步"两条路;以达成**成本最优 + 质量按需 + 免封号 + 全局可见**,接受**离场要质量就得创始人
> 自付 Opus API + 队列推进但永不自动开炒(等你拉)**。

## Context and Problem Statement

#1 杠杆环(`brain-mcp/plan_tools.py`)已合并:它复用 hermes `kanban_decompose`(①拆解,不重写)+ 真 kanban +
slice-4 治理,**prepare-only**(铺卡+HITL 门叠加,永不执行)。两个遗留问题需定调:

1. **拆卡引擎**:plan 默认让便宜①拆,但 Opus 明显拆得更好。为何不都交给 Opus?
2. **执行回流**:人在环要求**关自动驾驶**(`dispatch_in_gateway`);关掉后,主厨(CC)执行的状态怎么回到
   备菜小工的看板,好让创始人/① 掌握整体进度?

## Decision Drivers

- **成本/封号物理(ADR 0002 三引擎)**:① LKEAP 便宜、不可封、可无人值守;② 交互式 CC=flat Max,要你在场;
  ③ headless 订阅=计量+封号红线。
- **质量按需**:拆卡质量直接决定下游执行质量;能用强模型时就该用。
- **人在环**:关自动 spawn 是 #1/ADR 0002 的前提;但创始人仍需"看板=全局态"。
- **单一真相源**:看板已是 webui/dispatcher/plan 共用的 kanban.db,不应再造第二份要同步。

## Decision Outcome

### A. plan 双入口,一个函数(拆卡),入口由"你在不在"决定

**不变的函数**:`目标 → 拆解 + 角色路由 + 7 硬门叠加 → 铺成被审过的看板卡(prepare-only,永不执行)`。
下游(执行)对两个入口完全一致——产出都是中性 kanban 卡。

| 入口 | 何时 | 谁动脑 / 引擎 | 计费 / 封号 |
|---|---|---|---|
| **在场入口(主路径)** | 你在 | 你在 CC 里问 → **CC 原生 Opus,走 Max 订阅(②)** 现场拆,质量最高 | flat,不受 6-15 |
| **离场入口(可选)** | 你不在,要预备菜 | **可插拔**:默认 **① LKEAP**(便宜);创始人可显式接 **Opus API key**(高质量) | ①≈零 / Opus-API=计量自付 |

- **铁律**:离场入口**绝不用订阅 OAuth 当自动化后端**(=封号 shim,见 `oauth-haiku-shim` 复盘 / ADR 0002 引擎③)。
  离场要 Opus = **显式计量 API key**(合法、自付、可预算),不是订阅。这正是 ADR 0002「选项 D:要无人值守就显式预算 API」。
- 两入口**最终功能一致,只是动脑的引擎/时机不同** → 必须**都保留**:在场图质量(免费 Max),离场图"我不在也有队列"(便宜①兜底,或自付 Opus 提质)。
- ⚠️ 现状缺口:在场入口要"Opus 现场拆→直接落卡",还缺一个**"把拆好的卡写进看板"的工具**(否则会绕回①的 `think_decompose_goal`)。列为后续。

### B. 执行回流 = 主厨边做边写(一块共享看板)

- **看板 = 单一共享真相源(kanban.db)**,OC 与 CC 都读都写;**不是两块板同步**。
- CC 执行时用 brain-mcp kanban 工具**把状态写回同一块板**:`kanban_claim`(→running)/`kanban_comment`
  (进展留痕)/`kanban_complete`(→done+结果)/`kanban_block`(→blocked 交回创始人)。
- **关自动驾驶 = 关 spawn、留 promote**:`kb.complete_task` 内部调 `recompute_ready`(已核实,kanban_db.py),
  做完一张,其下游(本 todo 等它)**自动变 ready** → 队列自我推进;但变 ready 后**不再自动开炒,等你来拉**(人在环)。
- 创始人经 **webui / `kanban_list`** 看全局(ready/running/done/blocked);**①可只读看板**出日报/判任务树完成,无需自动驾驶。

## Consequences

- **好**:拆卡质量按需(在场免费 Opus / 离场自付 Opus 或便宜①);离场不踩封号(显式 API key,非订阅);执行
  状态天然回流(同一块板,边做边写);关自动驾驶不卡队列(complete 自动 promote);全局可见 + ①可滚动汇总。
- **代价**:离场要高质量得创始人自付 Opus API;队列只推进不自动执行(变 ready 仍等你拉)——这正是人在环的本意。
- **后续动作 / 待创始人拍板**:
  1. **关 `kanban.dispatch_in_gateway`**(否则 prepare-only 不成立,`plan_tools` 现会拒绝)——config/stack-change 硬门。
  2. **离场引擎择一**:pin `auxiliary.kanban_decomposer` 到①(便宜默认),或配 Opus API key(高质量自付)。
  3. **补在场"落卡工具"**(CC 现场拆→写卡,不绕①);`plan` 的 MCP 注册按 ADR 0004 project-scoped 模式接。
  4. CC 执行须守 kanban-worker 约定(claim→comment→complete),状态才回流——工作约定,非新基建。

## Links

- 依赖 ADR:**0002**(三引擎:想-便宜①/做-flat②/避免③ + 选项D 显式预算 API)、**0004**(project 为单一 scope 轴)。
- 关联 ADR:**0005**(OC=可插拔个人上下文层 + 三层边界)。
- 实现:`brain-mcp/plan_tools.py`(#1 离场入口 prepare-only + 安全外壳)、`brain-mcp/kanban_tools.py`
  (slice 1:claim/comment/complete/block = 回流通道)、`brain-mcp/team_tools.py`(slice 4:治理/7硬门)。
- 复盘:`external/router/oauth-haiku-shim/README.md`(订阅当后端=封号,故离场 Opus 只走 API key)。
- Kanban:(本决策在讨论中直接拍板,无对应卡)
