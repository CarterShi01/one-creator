---
doc: design
title: "Task Automation 接口"
status: current
summary: "旧 Runner Machine API 已删除；自动化只调用 Kanboard、Prefect 和 Omnigent 的标准接口。"
canon_ref: interfaces
last_reconciled: "2026-08-30"
owns: [automation-interface]
---

# Task Automation 接口

旧 `/v1/runner/*` claim、heartbeat、context、block、complete 和 credential 接口已删除。

生产自动化使用三个协议边界：Kanboard JSON-RPC 读写 Task；Prefect deployment/flow API 管理 durable
执行；Omnigent `/v1/sessions` 与 event API 创建并观察 Agent 回合。OC App 的 Human HTTP 只暴露
Project-scoped Task、Task Session binding 和 automation attempt 查询/控制，不提供通用远程工具 RPC。

服务凭据必须来自部署 secret 或只读 token file。Task 只携带 Agent ref 与逻辑 host selector，
不携带机器 token、Host path 或 transcript。
