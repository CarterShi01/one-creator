---
doc: design
title: "Goal — 为什么做，以及注意力投向哪里"
status: current
domains: [goal]
canon_ref: citizens
owns: [goal]
summary: "Goal Module 拥有 Area、Goal 与 Focus；Object DB 是运行权威，Domain 强制 Area/Goal 关系、预算和 revision，Capability 与 HTTP 都调用同一个 Goal API。"
last_reconciled: "2026-08-25"
---

# Goal

术语：[Goal](../glossary.md#goal) · [Project](../glossary.md#project) ·
[WorkItem](../glossary.md#workitem) · [Capability](../glossary.md#capability) ·
[Application](../glossary.md#application)

## 它解决什么问题

Area 表达需要长期维护的注意力领域，Goal 表达有期限和成功判据的结果，Focus 表达当前主线、周重点与
不做清单。三者共同回答“为什么做”和“现在把注意力放哪”，不承担具体工作的完成状态。

## 对象与不变量

`oc_app/modules/goal/domain/entities.py:49` 定义三种对象：

- `Area`：`why / budget / standard / status / objects`，状态为 active、paused、archived；
- `Goal`：必须属于 active Area，带 horizon、success、status 和 context；
- `Focus`：main thread、week top、not doing。

运行事实存进 Object DB，Repository Port 在 `oc_app/modules/goal/application/ports.py:11`，具体 adapter
在 `oc_app/modules/goal/adapters/objectdb_repository.py`。仓内 Area/Goal 声明只作为 bootstrap/只读输入，
不是并列 writer。

所有已有对象的更新要求 `expected_revision`。`oc_app/modules/goal/domain/policies.py:28` 强制 active
Area 的 budget 合计为 100；`decide_goal_upsert` 拒绝没有 Area 或指向非 active Area 的 Goal。
普通 upsert 不开放 budget/status 字段，避免诊断系统同时改写自己的考核口径。

## 调用链

Agent 从 `goal/*` 与 `goal/context/*` Capability 进入；人的固定 REST 查询/写入口在
`oc_app/http_api/goal.py:1` 与 `oc_app/http_api/routes.py:37`。二者都调用
`oc_app/modules/goal/api/facade.py:10`，由 `GoalApplication` 统一执行 Query、Command 和 context 编译。

Goal 只持原因、期限和验收口径。Project 引用 Goal；WorkItem 再把 Goal ref 带进一次具体改变。

实现锚点：`oc_app/modules/goal/domain/entities.py:49`、
`oc_app/modules/goal/domain/policies.py:28`、`oc_app/modules/goal/application/service.py:18`、
`oc_app/capabilities/goal/role.py:1`。
