---
doc: design
title: "工作系统：WorkItem、WorkPlan、Execution、Workspace"
status: current
summary: "工作系统把业务改变、执行图、运行控制和文件载体拆成四个协作模块，以稳定引用和明确状态转换保持可追踪性。"
canon_ref: modules
last_reconciled: "2026-08-26"
owns: [workitem, work-plan, execution, workspace]
---

# 工作系统

术语索引：[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)、[Work Unit](../glossary.md#work-unit)、[Storage Catalog](../glossary.md#storage-catalog)。

## 1. WorkItem：业务改变

WorkItem 保存目标、验收、归属、生命周期、ledger 与 runtime binding。它是完成判断的 authority；
Card 全部完成并不自动等于验收通过。状态转换、文种 registry、创建者身份和项目访问均在 WorkItem
Application/Domain 校验。

## 2. WorkPlan：执行结构

WorkPlan 将计划表达为 Kanboard 根 Card、子 Card 和依赖边，提供 provision、query、annotate、reassign
与 context 查询。Kanboard 是 Card 图外部 authority，Adapter 承担字段翻译和故障隔离；WorkPlan 不
解析 Work Unit 正文。

## 3. Execution：领取与运行控制

Execution 拥有 pending/next、lease、Card 的 running/blocked/complete/cancel 控制、澄清与 HITL
mailbox。claim 是原子操作；block/complete 接受幂等写；调度候选结合 WorkPlan 可运行性和 Activity
席位投影。业务完成仍回到 WorkItem ledger。

## 4. Workspace：文件边界

Workspace 同时管理 principal 私有 Desk 和 Project Work Unit。Desk API 做 list/stat/read/write/mkdir/
move/trash/restore，并将路径规范化限制在 principal 根。Work Unit 按 project/workitem 地址创建，保存
这一期上下文、产出和证据；物理地址由 Storage Catalog 解析。

## 5. 协作链

`WorkItem.create` → `Workspace.ensure_unit` → `WorkPlan.provision_root` → `Execution.next_work` →
Runner 执行 → `Execution.complete_card` → WorkItem ledger/验收。每一步可独立失败并留下可诊断状态，
不以跨系统大事务假装原子。

代码锚点：`oc_app/modules/workitem/application/service.py:26`、
`oc_app/modules/work_plan/application/service.py:22`、`oc_app/modules/execution/application/service.py:18`、
`oc_app/modules/workspace/application/service.py:13`、`oc_app/modules/work_plan/adapters/backlog.py:1`。
