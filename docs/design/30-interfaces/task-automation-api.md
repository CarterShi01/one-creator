---
doc: design
title: "Task Automation 接口"
status: current
summary: "自动执行调用 Kanboard、Prefect、Omnigent 和 OC Task Context 的稳定接口。"
canon_ref: interfaces
last_reconciled: "2026-09-08"
owns: [automation-interface]
---

# Task Automation 接口

生产自动化使用四个边界：Kanboard JSON-RPC 读写 Task；Prefect deployment/flow API 管理 durable
执行；Omnigent `/v1/sessions` 与 event API 创建并观察 Agent 回合；OC Runtime MCP 的
Work 返回的 execution descriptor 按 DAG 身份选择 `work/task-execution` 或 `work/root-task-execution`，
并通过各自 Publication 渐进披露结果发布合同。OC App 的 Human HTTP 只暴露 Project-scoped Task、
Task Session binding 和 automation attempt 查询/控制，不提供通用远程工具 RPC。

Task 规划经 Runtime MCP 的 `work/planning` 进入：预览和提交都显式携带 `root_key + tasks`，只接受唯一
汇点等于 `root_key` 的无环计划。提交完成全部 Task、依赖和 brief 后才整批发布 automatic Task；Root、
成员和执行顺序始终从 Kanboard 原生依赖推导，Prefect 不接收或保存第二份 DAG。规范合同见
[`20-modules/work.md`](../20-modules/work.md)。

服务凭据来自部署 secret 或只读 token file。Task 只携带 Agent ref 与逻辑 host selector，
不携带机器 token、Host path、context 正文或 transcript。

术语索引：[Host](../glossary.md#host)。

代码锚点：`automation/application.py:1`、`automation/prefect_flows.py:1`、
`hands/task_sessions/application.py:1`、`oc_app/capabilities/work/execution.py:1`、
`oc_app/capabilities/work/publication.py:1`。
