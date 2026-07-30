---
doc: design
title: "Task Plane（已被 WorkItem × Hermes 执行模型取代）"
status: current
summary: "迁移指针：ADR 0081 已取代本地 A2A Task Plane；WorkItem/Task/Run/Workflow/A2A 的 current 边界见 workitem-execution.md，本文不再拥有 canon"
canon_ref: workitem-execution
adrs: ["0081", "0077"]
last_reconciled: "2026-07-30"
---

# Task Plane（迁移指针）

> **ADR 0077 已被 ADR 0081 取代。** 原设计把 WorkItem 等同于 Brain-owned A2A Task，并在 Hermes
> Kanban 之外建立第二套本地 Task/DAG/Attempt/Artifact authority。代码尚未部署生产，但已经造成
> WorkItem、Task、Card、Workflow 三层边界重叠。

Current canon：[`workitem-execution.md`](workitem-execution.md)。

实施与删除顺序：
[`workitem-hermes-execution-context-realignment-plan.md`](../briefs/workitem-hermes-execution-context-realignment-plan.md)。

迁移完成前的事实边界：

- 生产执行仍以 Hermes Card + `task_links` + `task_runs` + bridge 为准；
- `task/`、Brain Task Store、`task_*` MCP、TaskProjection 是待删除代码，不得新增消费者；
- WorkItem contract/store 尚未落地，不能按“已上线”推理；
- 当前远端能力仍走 agentgateway MCP；没有真实远端 A2A peer。

本页只为保留旧链接和阻止旧 canon 继续扩散，不再重复历史设计正文。决策史仍可查
[`ADR 0077`](../adr/0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md)。