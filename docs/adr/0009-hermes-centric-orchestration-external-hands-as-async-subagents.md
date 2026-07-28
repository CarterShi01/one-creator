---
id: "0009"
title: "回到 Hermes 为中心:chat 即编排环、外部手=异步 subagent、MCP 退化为薄手层(修正 ADR 0002 过切)"
status: superseded
date: 2026-06-11
design_refs: ["execution-model"]
deciders: [founder, architect]
consulted: [dev]
informed: [qa, pm]
tags: [architecture, hermes, orchestration, react-loop, async-hands, mcp, positioning, feedback-loop, revision]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 动态系统深挖(内外环→Hermes 原生机制→定位转向)"
trigger: "把 CC 当中心后出现'执行态 vs chat 两处写看板'的一致性焦虑;追问 Hermes 原生 chat↔kanban↔执行机制后,发现逃离 Hermes 的真因只是 ③ 自动 spawn,而非其推理/编排"
supersedes: "0006"
superseded_by: "0077"
superseded_note: "被 ADR 0077 收窄:Hermes-centric 只在显式选择 Hermes 协调/Kanban backend 时成立;全系统默认改为 Brain MCP 中央协议 + 平级 Agent。"
depends_on: ["0002", "0005", "0008"]
related_to: ["0006", "0007", "0010"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0077](0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0009. 回到 Hermes 为中心:chat 即编排环、外部手=异步 subagent、MCP 退化为薄手层

> ⚠️ **历史决策,已被 ADR 0077 取代。** 本文的 run-id、Hermes Kanban 单写者与 bridge
> 契约继续适用于 **Hermes backend 内部**;“全系统永久以 Hermes 为中心”不再成立。
> 当前模型见 [`../design/task-plane.md`](../design/task-plane.md)。

> **Y-statement**:在"把中心移到 CC(ADR 0002)后,出现'执行态流程 vs chat 编排两处写看板'的一致性
> 焦虑,且深挖 Hermes 原生机制后发现——当初逃离 Hermes 的真因只是 **③ 自动 spawn 封号**,不是它的
> 推理/编排"的背景下,我们决定**把中心收回 Hermes**:**Hermes = ① 推理 + chat 编排环(嘴+脑+外环,
> 跑 LKEAP,不碰封号),是 board 控制结构的唯一写者**;**外部手(CC/Codex/Windows)= 人手动触发的
> 异步 subagent,只 report 不编排,跑 ②/外部**;**board = 反馈通道**(手写状态经薄 MCP,Hermes 对话中
> 原生读 board);**MCP 退化为薄手接入层**(Hermes 原生直连 kanban_db,不经 MCP);保留 ADR 0002 的
> 有效内核(**无 ③ 自动 spawn**、执行在便宜引擎),**退役 ADR 0008 的 headless 自动 reconcile 外环**
> (它其实是偷偷造的第二个编排器);一致性不自造,**嫁接 Hermes 的 run-id 守卫(见 ADR 0010)**。
> 放弃"CC 当嘴 + 降格 Hermes 为纯引擎"(那是对 0002 的二次过切);以达成单一可对话的脑、单写者、
> 无封号、最小侵入,接受"不在场时的推送需外层 poller、Hermes 在 ① 上编排(难推理临时借 ② Opus)"。

## Context and Problem Statement

ADR 0002 把中心从 Hermes 移到 CC、把 Hermes 当被动 MCP 脑。落地后追问"动态系统怎么不失稳",一路推到:

1. **"两处写看板"的一致性焦虑**:执行态流程(brain-mcp)+ chat 触发的编排(Hermes 原生),两个入口写同一块 board,协调难。
2. **深挖发现自动 reconcile 是第二个编排器**:ADR 0008 我建的 headless `reconcile` tick,本质是又一个自主写者——"两写者"换层皮。
3. **关键事实(核码确认)**:`dispatch_in_gateway:false` 已把整个 gateway watcher early-return(`gateway/run.py:5671`),**auto_decompose+promote+spawn 一并停**——Hermes 那条自主写入早已死。剩下的"两写者"其实是**两个人触发的编排入口**(CC-MCP + Hermes-chat),不 race,但心智分裂。
4. **逃离 Hermes 的真因被看清**:是 **③ 自动 spawn(订阅 OAuth 当自动后端→封号,见 [[oauth-haiku-shim-caused-account-ban]])**,**不是** Hermes 的推理/编排。这两者可干净分离。
5. **Hermes 原生流程本就兼容**(ADR 0010 调研):chat → 生成看板 →[审批门]→ 异步执行(dispatcher)。把最后一脚"自动 spawn"换成"审批=派给外部手异步执行",其余 Hermes 都已解过。

## Decision Drivers

- **单一可对话的脑**:"初始问题在哪提/和谁聊"要有干净答案——对 Hermes 聊。
- **单写者**(ADR 0008):控制结构一个作者,杜绝裂脑。
- **无封号 / 成本**(ADR 0002):编排跑 ①(LKEAP),执行在 ②/外部,无 ③ 自动 spawn。
- **最小侵入**:尽量零改 Hermes 核心,只在外层加。
- **不自造一致性**:能接 Hermes 已解的就接。

## Decision Outcome

### 一、角色重定位(四件事,别再焊在一起)

| 关注点 | 归谁 | 引擎 |
|---|---|---|
| **推理·在场/主** | **CC/Opus ②**(被 Hermes 当 oracle 借,或你直接用) | ② |
| **推理·编排环** | **Hermes**(chat 嘴+脑+外环)——理解你、生成/调整看板 | ①(难处借 ②) |
| **状态/记忆/board** | Hermes 原生(kanban_db)+ brain-mcp 数据 | Zone 0 |
| **执行** | **外部手 = 人触发的异步 subagent**,只 report | ② / 外部 |

### 二、闭环靠共享 board,不另造通道

- **手写状态进 board**(complete/report,经薄 MCP)→ **Hermes 对话中原生读 board** → 进它这轮推理。
- **拉式闭环今天就成立,零 hermes 改**;**推式**(不在场时主动告知)= **外层 poller**(盯 outbox→往 chat 丢消息),**零 hermes 核心**。
- 撤回上轮"解耦 hermes notifier(小改 hermes)"——用外层 poller 更贴最小侵入。

### 三、MCP = 薄手接入层
Hermes ↔ board 原生直连(不走 MCP);手(CC/外部)↔ board 走薄 MCP(my_work 拉卡、report/complete)。board 是共享集成点。

### 四、保留 / 退役
- **保留**(ADR 0002 内核):无 ③ 自动 spawn;执行在便宜引擎;三引擎成本模型。
- **退役**:ADR 0008 的 **headless 自动 reconcile 外环**(=第二编排器)。其确定性杂活(promote/reclaim)留作 Hermes 可调用工具 / idle tick;**编排(路由、re-plan)归 Hermes chat**。outbox + report(手→board 反馈)**保留**。
- **作废**:上轮口头提的"降格 Hermes 为纯引擎/CC 当嘴"方向——那是对 0002 的二次过切,**不写不做**。

### 五、一致性纪律(细节见 ADR 0010)
- **在飞不可变 + supersede 重规划**:调整计划=增量 + archive 旧的,**绝不原地改在跑的活**(Hermes 结构性强制:re-decompose 只接受 triage、running 卡不可改)。
- **Hermes 每轮从 board 刷新**,不信对话记忆里的旧看板(board 是真相,对话是缓存)。
- 跨执行者一致 = **run-id 守卫**(ADR 0010)。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)Hermes 为中心 + 外部手异步 subagent + 薄 MCP** | 单一可聊的脑、单写者、无封号、最小侵入、复用 Hermes 已解机制 | 编排在 ①(弱),要借 ② Opus;不在场推送需外层 poller | 一致性纪律没落实会让 Hermes 拿过期看板 |
| B 维持 CC 为中心 + headless reconcile 外环(ADR 0008 原样) | 已写好 | 第二编排器=两写者;"和谁聊"无干净答案;复杂度高 | 一致性/裂脑 |
| C 降格 Hermes 为纯引擎、CC 当嘴 | 单写者也成立 | 失去单一可聊的脑;对 0002 二次过切;丢 Hermes 已解机制 | 重造一致性轮子 |
| D 回到 Hermes 自动 spawn(原生全开) | 全自动 | **③ 封号**(已被 0002 否) | 已否 |

## Consequences

- **好**:你有一个**单一、可对话、持续的脑(Hermes)**;单写者杜绝裂脑;无封号;近零 hermes 侵入;一致性接现成。
- **坏 / 代价**:编排推理在 ①(弱于 Opus)——靠"难处借 ② Opus oracle"补;不在场的推送要外层 poller;Hermes 必须每轮刷 board(否则拿旧状态)。
- **后续动作**:
  1. 接 **run-id 一致性接缝 + cancel 通道**(ADR 0010,本轮已落 brain-mcp + selftest 12/12)。
  2. **退役** brain-mcp 的自动 reconcile/pulse 外环(降级为 idle reclaim 工具);outbox+report 保留为手→board 反馈。
  3. (可选)**外层 poller**:outbox→chat 推送(不在场闭环)。
  4. 摸清 Hermes 每轮 context 组装(`plugins/memory/*`),决定"board 刷新进 context"走 memory 子系统还是 poller。
  5. 清理被本 ADR 推翻的结论/死代码(随后单独一轮)。

## Links

- depends_on: [[0002]](修正其"CC 为中心"过切,保留无③内核)、[[0005]](OC=可插拔个人上下文)、[[0008]](内外环;退役其 headless 外环,边界/ outbox 保留)
- related_to: [[0006]]、[[0007]]、[[0010]](run-id 一致性机制)
- 记忆:[[oauth-haiku-shim-caused-account-ban]]、[[hermes-dispatcher-scans-all-boards]]
