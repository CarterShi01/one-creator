---
doc: design
title: "工作规划：两阶段披露与分配证据"
status: current
summary: "规划先筛选 Team Profile 描述再检查候选结构，以 digest 校验的预览提交原生 Task DAG，并记录精确分配与版本证据。"
canon_ref: modules
last_reconciled: "2026-11-12"
---

# 工作规划：两阶段披露与分配证据

本页细化 Work 的规划合同，不创建第二套计划数据库。
[Task DAG](../glossary.md#task-dag) 的
[Root Task](../glossary.md#root-task) 是唯一最终验收汇点，
Team Profile 是能力分配对象，不是运行中的 Agent。

## 1. 先选择，再按需检查

`work/planning` 提供 `context`、`validate-plan`、`commit-plan`、
`plan-receipt`、`task-change-evidence`。
规划过程的 [Skill](../glossary.md#skill) 要求先定义结果、约束、未知项与验收，
按 L0/L1/L2/L3 选择必要的拆解深度。

第一阶段只读适用 Profile 的 description 确定候选；
第二阶段用结构检查了解所需候选而不把所有正文激活进执行上下文。
`inspection.candidate_refs/inspected_refs` 进入预览与收据，但这些字段是提交的证据声明，
不能误称服务端能证明 Agent 实际阅读或思考了每份材料。

## 2. Allocation 是 0/1/N

allocation 保存 state、assignments、alternatives、rationale、capability_gaps。
state 为 `assigned/unresolved/no_team_required`；
assignment 保存 `team/<profile>`、责任和 `lead/contributor/reviewer`。
unresolved 要有能力缺口；no_team_required 不带分配或缺口；
automatic 且 assigned 要恰好一个 lead。

有 managed Graph 版本时，分配保存精确 `graph_version`，
不匹配的版本要求重新审阅；Profile 没有 managed 版本时不能虚构版本证据。
分配不包含物理机器放置，`assignee` 是 API 同时接纳的单 lead 表达，不是第二套人员模型。

## 3. 预览与提交

`validate-plan` 不写业务状态，规范化不超过 100 个 Task 的结果、验收、依赖、分配与 Root spec，
验证循环、唯一 Root 和图闭包，返回 problems 与 plan_digest。
`commit-plan` 重新验证相同输入并比较 digest，先确认 Context 存储可用，
再按依赖顺序以 digest/key 幂等键创建 Task。

创建是逐 Task 事务，不是整个计划的单一原子事务。
完整 DAG 和 brief 建好后，自动 Task 的材料从 Root 反向发布；
receipt 记录初始任务、边、spec、分配、inspection 和版本。
重试依靠幂等键，不能把中途失败描述成完全没有状态写入。

## 4. 接受的计划与当前状态

不可变 `work-plan://...` 收据是被接受的计划证据。
分配、依赖和归档的后续变更通过 append-only change evidence 读取，
不能以当前 Task 反推当时接受的内容。
版本升级走 `upgrade_task_profiles` 的审阅合同，不静默跟随最新 Profile。

## 代码证据

- `oc_app/capabilities/work/planning_role.py:1`：披露过程和工具。
- `oc_app/modules/work/application/service.py:354`：预览与验证。
- `oc_app/modules/work/application/service.py:579`：allocation 约束。
- `oc_app/modules/work/application/service.py:746`：逐 Task 提交及材料发布。
- `oc_app/modules/work/application/receipts.py:1`：计划和变更证据。
- `oc_app/tests/check_work_planning.py:1`：规划合同测试。
