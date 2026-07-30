---
id: "0081"
title: "WorkItem 业务层 + Hermes 单一 Task authority + A2A 按需边界"
status: accepted
date: 2026-07-30
deciders: [founder, architect]
tags: [workitem, context, hermes, kanban, task, workflow, mcp, a2a, agentgateway, cockpit]
decision: "把 WorkItem 重定义为一次完整业务改变及其共享 Context/整体验收的权威对象；本地 Task、DAG、Run 全部回归 Hermes Kanban 单一 authority，Card 是本地 Task 的物理形态而非第三个业务层；Workflow 只保留为生成 Hermes Task DAG 的可复用模板；Role/Profile 与 Hand/Engine 的交接复用同一 Card worker context；删除一级 task/、Brain Task Store、HermesTaskBackend、Task receipts 与 8 个 task_* MCP 工具。当前远端执行默认经 agentgateway MCP，只有真实远端独立 Task authority 出现时才在 worker-lane adapter 内采用 agentgateway A2A，不恢复本地 A2A Task Plane。Cockpit 只展示业务 WorkItem 与压缩执行摘要，细粒度 Task 管理仍归 Hermes WebUI；公网 Cockpit 到私域 WebUI 的访问摩擦另题处理。"
why: "ADR 0077 把 WorkItem 直接封装成 Brain-owned A2A Task，并为本地执行新增 tasks/task_dependencies/task_attempts/task_artifacts，再用 HermesTaskBackend 映射 Hermes 已有的 tasks/task_links/task_runs/attachments。代码因此为同一执行事实维护两套状态机、两套 DAG、两套 Attempt 与同步 saga；Workflow 又绕过 Brain 直接写 Hermes DAG，形成第三条运行表达。真实使用中，跨 Role 或跨 Engine 并不等于跨独立 Agent authority：Hermes 原生按 profile description 拆卡，dispatcher 通过 worker lane 把同一 Card 交给 Hermes、Claude Code 或 Codex，父卡 handoff 和 build_worker_context 已解决上下文交接。A2A 只有在远端系统自己持有长期 Task ID、状态、取消、订阅和 Artifact 时才有必要，而 agentgateway 已提供 A2A 代理、安全和观测。glue-only 要求删掉重复内核、复用 Hermes 与 agentgateway，而不是继续维护尚无真实 peer 的协议运行层。"
design_refs: ["workitem-execution", "task-plane", "concept-hierarchy", "context-plane", "opc-cockpit", "workflow", "control-plane", "team-meta-model"]
project: "one-creator"
supersedes: "0077"
superseded_by: null
depends_on: ["0010", "0019", "0044", "0061", "0080"]
related_to: ["0034", "0065", "0072", "0079"]
kanban: ""
---

# 0081. WorkItem 业务层 + Hermes 单一 Task authority + A2A 按需边界

## Context

ADR 0077 的出发点是对的：不能把外部 Agent 锁死在 Hermes 内部对象上，也不应自造与行业标准冲突
的远端协议。但其落地把“未来可能出现的远端 A2A authority”提前实现成了**第二套本地 Task 内核**。

当前代码中的同构关系是：

| Brain Task Plane | Hermes Kanban |
|---|---|
| `tasks` | `tasks` / Card |
| `task_dependencies` | `task_links` |
| `task_attempts` | `task_runs` |
| Task status/revision/lease | Card status/current_run_id/heartbeat |
| `task_artifacts` | result/run metadata/attachments |
| Hermes backend binding | dispatcher/worker lane |

与此同时，`workflows/scripts/workflow.py` 直接把模板实例化为 Hermes Card DAG，现有生产执行手也通过
`work_next/work_context/work_signal` 使用 Hermes 原生生命周期。这证明本地真正运行的 kernel 一直是
Hermes，而 Brain Task Store 尚未成为生产 authority。

概念混乱还来自三个本来正交的轴被串成一条升级链：

- Role/Profile 回答“以什么职责做”；
- Hand/Engine 回答“用什么执行”；
- A2A 回答“是否跨独立 Agent authority”。

PM 到 Dev 是跨 Role，但二者可以都由 Claude Code 执行；Dev 到 Dev-Codex 可以跨 Engine，但只要仍由
同一个 Hermes dispatcher 管 Card/Run，就没有跨 A2A authority。

## Decision

### 1. WorkItem 是业务对象，不是 Task 别名

WorkItem 表达一次完整业务改变，持有 Project/Goal 归属、目标、成功判据、约束、标签、共享 Context
指针、执行策略、整体接受状态和 Hermes root Card 引用。

一个 WorkItem 可以包含多个 Role、多个 Card、多个 Hand 和多个 Run。它不保存成员 Card 数组、实际
Role/Hand 数组或第二份 DAG；这些全部从 root Card 子图派生。

### 2. Hermes Kanban 是本地唯一 Task/DAG/Run authority

本地 Task 的物理形态就是 Hermes Card：

```text
WorkItem → root Card → child Card DAG → Run → worker lane → Engine/Hand
```

Task 状态归 Hermes `tasks`，依赖归 `task_links`，执行尝试归 `task_runs`。Brain MCP 只提供 WorkItem
业务操作、Hermes 薄适配和 Cockpit 投影，不保存第二套执行状态。

### 3. Context 最小持久粒度是 Project × WorkItem

WorkItem 的可查询业务索引住 `$HERMES_HOME/projects/<project>/workitems/`；共享 Context 与正式产出
正文住项目 `docs/work/<workitem>/`。两层字段互不复制，只通过稳定引用连接。

Role 与 Hand 的执行交接统一走 Hermes Card：child 自动收到 done parent handoff，重试自动收到 prior
runs，外部 CC/Codex 经 `work_context` 读取与原生 worker 相同的 `build_worker_context`。只有跨 Task、
跨时间、需人审或需长期引用的业务信息才进入 WorkItem 文档。

### 4. Workflow 只描述 Hermes Task DAG

Workflow Definition 是可复用模板。每次触发先产生 WorkItem，再把节点和依赖实例化到该 WorkItem
root 下的 Hermes Card DAG。Workflow 不维护独立运行状态、checkpoint 或 Agent runtime。

### 5. A2A 降为真实远端边界的按需 adapter

删除本地 A2A Task Plane、协议 pin、OC Task extension、Task Store 和 MCP Task binding。普通远端能力
作为 agentgateway 后的 MCP leaf 使用，本地 Hermes 继续持有 Card/Run authority。

只有远端系统自己生成长期 Task ID，并需要独立查询、取消、订阅、补充输入或流式 Artifact 时，才
新增薄 `a2a-worker-lane` adapter，经 agentgateway A2A route 连接远端；本地只保存
`localCardRef ↔ remoteTaskRef`，不恢复第二套 Task Store。

### 6. Cockpit 与 Hermes WebUI 分工

Cockpit 展示 WorkItem 业务目标、整体状态、Context/Artifact 和从 root graph 派生的异常优先摘要。
Hermes WebUI 负责 Card、DAG、Run、reassign、retry、评论和附件等细节管理。

公网 Cockpit 到私域 WebUI 的身份/网络摩擦不在本决策内实现；在没有新的跨区安全设计前，不把 WebUI
反代到公网，也不在 Cockpit 复制 Task 编辑器。

## Consequences

### Positive

- 删除一套本地状态机、DAG、Attempt、Artifact store 和 reconcile saga；
- 真实运行路径与权威重新一致，Cockpit 不再把协议对象冒充业务对象；
- Role/Profile 路由、worker lane、多 Engine 和上下文交接继续复用 Hermes；
- A2A 仍可在真实 peer 出现时通过 agentgateway 接入，没有协议锁死；
- WorkItem Context 能跨多个 Role/Task 积累，而不会复制进每个 Task Store。

### Costs

- 需要跨 `one-creator` 与 `oc-cockpit` 迁移 WorkItem contract/projection/UI；
- 需要把 Artifact carrier 从 Brain Task Store 改到 WorkItem Artifact Index；
- 需要退役 `tasks.md` 与 Workflow v2 runtime；
- Cockpit 与私域 Hermes WebUI 的操作切换仍有摩擦，留待单独设计。

### Migration

实施顺序与逐阶段验收见
[`workitem-hermes-execution-context-realignment-plan.md`](../briefs/workitem-hermes-execution-context-realignment-plan.md)。
在 WorkItem/Context/Workflow/Cockpit 新路径全部绿之前，不删除旧 Task provider 文件；删除时先拆消费者和
注册点，再删实现，最后以零残留搜索和 Hermes bridge 回归作为发布门。
