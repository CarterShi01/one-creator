---
doc: design
title: "Task Plane(迁移指针:WorkItem × Backlog × oc.db 已取代旧 Task Store/Hermes Kanban)"
status: current
summary: "迁移指针:WorkItem/Task/Run/Workflow/A2A 的 current 边界见 workitem-execution.md;本页不再拥有 canon。"
canon_ref: workitem-execution
adrs: ["0113", "0112", "0110", "0081", "0077"]
last_reconciled: "2026-08-11"
---

# Task Plane(迁移指针)

ADR 0077 把 WorkItem 等同为 Brain-owned A2A Task,但该本地 Task Store 从未部署,
并已在 ADR 0081 中删除。后续 Hermes Kanban 也在 ADR 0112 中退役。

Current canon:[`workitem-execution.md`](workitem-execution.md)。

当前事实边界:

- WorkItem 拥有业务改变、共享 Context 与整体验收;
- Card/DAG 在 Storage `work.unit` 中的 Backlog Markdown;
- lease/run event 在 principal-scoped Storage `work.runtime-db`;
- `task/`、Brain Task Store、`task_*` MCP、TaskProjection 与 Hermes `kanban.db` 都不是 current authority;
- 远端能力仍经 agentgateway MCP,当前没有真实远端 A2A peer。

本页只为保留旧链接和阻止旧 canon 扩散。
