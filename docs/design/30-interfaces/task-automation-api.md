---
doc: design
title: "Task Automation 接口"
status: current
summary: "自动执行调用 Kanboard、Prefect、Omnigent 和 OC Task Context 的稳定接口。"
canon_ref: interfaces
last_reconciled: "2026-08-31"
owns: [automation-interface]
---

# Task Automation 接口

生产自动化使用四个边界：Kanboard JSON-RPC 读写 Task；Prefect deployment/flow API 管理 durable
执行；Omnigent `/v1/sessions` 与 event API 创建并观察 Agent 回合；OC Runtime MCP 的
`work/context` 按 Task 渐进披露执行上下文。OC App 的 Human HTTP 只暴露 Project-scoped Task、
Task Session binding 和 automation attempt 查询/控制，不提供通用远程工具 RPC。

服务凭据来自部署 secret 或只读 token file。Task 只携带 Agent ref 与逻辑 host selector，
不携带机器 token、Host path、context 正文或 transcript。

术语索引：[Host](../glossary.md#host)。

代码锚点：`automation/application.py:1`、`automation/prefect_flows.py:1`、
`hands/task_sessions/application.py:1`、`oc_app/capabilities/work/context_role.py:1`。
