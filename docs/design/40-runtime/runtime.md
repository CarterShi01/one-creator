---
doc: design
title: "运行时架构"
status: current
summary: "Kanboard、Omnigent、Prefect 与 Resident Hermes 分别拥有 Task、Session、自动尝试和常驻 Agent；OC App 只做业务授权与引用关联。"
canon: runtime
last_reconciled: "2026-08-30"
owns: [runtime]
acceptance_questions:
  - "Kanboard、Prefect、Omnigent 与 OC App 分别拥有哪些运行事实？"
  - "automatic Task 从 Ready 到 Done 经过哪些引用关系？"
  - "Task Context 为什么不进入 Session binding 或 automation attempt 表？"
  - "HITL 怎样阻塞 Task、暂停 Prefect 并由 Workbench 恢复？"
  - "Resident Hermes 与交互式 Omnigent Agent 的责任如何分开？"
---

# 运行时架构

术语索引：[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、
[Runtime Provider](../glossary.md#runtime-provider)、[authority](../glossary.md#authority)、
[Module API](../glossary.md#module-api)、[Object DB](../glossary.md#object-db)、
[Role](../glossary.md#role)。

## 1. 进程与 authority

| 组件 | 拥有 |
|---|---|
| OC App Service Host | Runtime MCP、Human HTTP、认证入口与 Module API 对象图 |
| Architecture Host | 独立只披露 Role 模型与 Brain prompt |
| Kanboard | Project Task、原生生命周期与唯一依赖 DAG |
| Omnigent | Agent/Host/Harness/Session、Workbench、transcript、terminal、files、usage |
| Prefect | 一个 automatic Task turn 的 Flow Run、retry、concurrency、pause/resume |
| Resident Hermes | Provider Home、SOUL、记忆、会话、cron、IM/webhook 与常驻事件循环 |
| Cockpit | 人类业务页面与浏览器直达 Workbench 的入口；不代理运行流量 |

## 2. 自动化链路

Automation 扫描 Kanboard 中 `automatic + ready` 的 Task。每个 Flow Run 只处理一个 Task revision；开始时
创建或复用 Omnigent Task Session，并在 Object DB 保存两个引用表：`task_session_binding` 和
`automation_attempt_binding`。Task 完成写回 Kanboard；HITL 将 Task 标成 blocked、Prefect attempt 暂停，
人在 Workbench 处理后 reconciler 恢复。Session 启动消息提供 Task ref 与 `work/context` 入口，正文由 Agent
按需 list/read，不进入 attempt 或 binding 表。

该链路只有一张业务 DAG，不增加平行生命周期、机器 claim 或执行工作区实体。

## 3. Resident Hermes

Hermes Schedule 与外部事件共享 Resident Provider identity 与 Home。OC 只通过 ScheduleProvider 窄 Port
调用它；交互式 Agent 已统一迁移到 Omnigent。故障时返回 unavailable，不扫描 Provider Home、
不导入私有包，也不启动本地替代 Agent。

## 4. 证据纪律

Kanboard 状态、Omnigent Session、Prefect Flow Run 与 Audit receipt 分别回答不同
问题，不能互相推导。实时 Provider 状态按需读取；OC 数据库只保存业务引用，不镜像 live state。

代码锚点：`automation/prefect_flows.py:1`、`automation/application.py:1`、
`hands/task_sessions/application.py:1`、`hands/providers/omnigent/provider.py:1`、
`oc_app/modules/work/application/service.py:1`。
