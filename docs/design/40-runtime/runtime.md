---
doc: design
title: "运行时架构"
status: current
summary: "Kanboard、Omnigent、Prefect 与 Resident Hermes 分别拥有 Task、Session、自动尝试和常驻 Agent；OC App 只做业务授权与引用关联。"
canon: runtime
last_reconciled: "2026-08-30"
owns: [runtime]
---

# 运行时架构

术语索引：[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、
[Runtime Provider](../glossary.md#runtime-provider)、[authority](../glossary.md#authority)。

## 1. 进程与 authority

| 组件 | 拥有 |
|---|---|
| OC App Service Host | Runtime MCP、Human HTTP、认证入口与 Module API 对象图 |
| Architecture Host | 独立只披露 Role 模型与 Brain prompt |
| Kanboard | Project Task、原生生命周期与唯一依赖 DAG |
| Omnigent | Agent/Host/Harness/Session、Workbench、transcript、terminal、files、usage |
| Prefect | 一个 automatic Task turn 的 Flow Run、retry、concurrency、pause/resume |
| Resident Hermes | Provider Home、SOUL、记忆、会话、cron、IM/webhook 与常驻事件循环 |
| Cockpit | 人类页面投影与 Agent Relay；不持上述运行真相 |

## 2. 自动化链路

Automation 扫描 Kanboard 中 `automatic + ready` 的 Task。每个 Flow Run 只处理一个 Task revision；开始时
创建或复用 Omnigent Task Session，并在 Object DB 保存两个引用表：`task_session_binding` 和
`automation_attempt_binding`。Task 完成写回 Kanboard；HITL 将 Task 标成 blocked、Prefect attempt 暂停，
人在 Workbench 处理后 reconciler 恢复。

该链路不创建 WorkItem、Execution、lease、claim、Work Unit 或第二张业务 DAG。

## 3. Resident Hermes

Hermes WebUI、Cockpit Agent、Schedule 与外部事件共享同一个 Resident Provider identity 与 Home。
OC 通过 AgentRuntime/ScheduleProvider 窄 Port 调用它；故障时返回 unavailable，不扫描 Provider Home、
不导入私有包，也不启动本地替代 Agent。

## 4. 证据纪律

Kanboard 状态、Omnigent Session、Prefect Flow Run、Activity observation 与 Audit receipt 分别回答不同
问题，不能互相推导。实时 Provider 状态按需读取；OC 数据库只保存业务引用，不镜像 live state。

代码锚点：`automation/prefect_flows.py:1`、`automation/application.py:1`、
`hands/task_sessions/application.py:1`、`hands/providers/omnigent/provider.py:1`、
`oc_app/modules/work/application/service.py:1`。
