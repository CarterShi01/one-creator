---
doc: design
title: "WorkItem — 从目标和验收到卡片执行"
status: current
domains: [workitem]
canon_ref: citizens
owns: [workitem]
summary: "WorkItem Module 拥有一次业务改变的目标、验收、ledger 与 runtime binding；Workspace 持 Work Unit，WorkPlan 适配 Kanboard 卡图，Execution/Runner 负责领取和运行。"
last_reconciled: "2026-08-25"
---

# WorkItem

术语：[WorkItem](../glossary.md#workitem) · [Work Unit](../glossary.md#work-unit) ·
[Goal](../glossary.md#goal) · [Project](../glossary.md#project) ·
[Application](../glossary.md#application) · [Adapter](../glossary.md#adapter) ·
[Runner](../glossary.md#runner) · [Storage](../glossary.md#storage)

## 它解决什么问题

Project 持续存在，Card 只是一段执行拆分，Run 可能重试；系统需要一个稳定对象回答“这次改变到底要
什么、怎样算完成、过程证据在哪”。这个对象就是 WorkItem。

## 聚合与不变量

WorkItem 以 `workitem://<project>/<id>` 寻址，结构化字段存 OC Object DB。聚合在
`oc_app/modules/workitem/domain/entities.py:26`：objective、goal refs、success criteria、constraints、
原始 ask、append-only ledger、labels、context、execution policy、runtime binding、artifact index、
planner 与 revision。

状态只有 active、accepted、canceled。聚合强制：

- ref、id 与 project_ref 一致；Goal refs 唯一且稳定；
- ask.not_this 不得复述 success criteria；ledger anchor 必须指向真实约束；
- 恰好一个 required Work Unit source，且属于同一 Project/WorkItem；
- board ref 必须由该 Work Unit 派生；
- accepted 必须已经绑定 root Card，并有 artifact index。

## 创建到执行

```text
create WorkItem
  → Project API / Goal API 验证引用
  → Object DB 保存聚合
  → Workspace API 建 Work Unit
  → WorkPlan API 绑定 root Card / Kanboard board
  → Execution API 领取、阻塞、HITL、完成
  → accept 时检查 Card、孤儿、artifact、receipt 与 harvest
```

跨模块协调在 `oc_app/modules/workitem/application/service.py:24`，通过公开 API 和显式 runtime Port；
WorkItem 不导入 Workspace、WorkPlan、Execution 的内部 Adapter。

## 三类运行事实

| 事实 | owner |
|---|---|
| 目标、验收、状态、ledger、runtime binding | WorkItem / OC Object DB |
| 本期正文、artifact index、harvest | Workspace / Storage Work Unit |
| Card 与依赖 | WorkPlan / Kanboard adapter |
| claim、lease、HITL、执行收敛 | Execution；Prefect 和 Runner 是端口 |

非 founder 只能看自己创建且位于其 allowed projects 的 WorkItem；该过滤在 Application 统一执行，
所以 MCP 与 HTTP 不会出现两套可见性。

实现锚点：`oc_app/modules/workitem/domain/entities.py:26`、
`oc_app/modules/workitem/application/service.py:24`、`oc_app/modules/work_plan/api/facade.py:6`、
`oc_app/modules/execution/api/facade.py:6`、`oc_app/capabilities/workitem/role.py:1`。
