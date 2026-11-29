---
doc: design
title: "工作规划：两阶段披露与分配证据"
status: current
summary: "先发现并精选必要资料与方法，再用精确 digest、Root/成员修订快照提交稳定事项；方法引用与执行 Profile 分配分离。"
canon_ref: modules
last_reconciled: "2026-11-27"
---

# 工作规划：两阶段披露与分配证据

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

本页细化 Work 的规划合同，不创建第二套计划数据库。
[Task DAG](../glossary.md#task-dag) 的
[Root Task](../glossary.md#root-task) 是一件事的稳定身份和最终集成责任，
Team Profile 是能力分配对象，不是运行中的 Agent。

## 1. 先选择，再按需检查

`work/planning` 提供 `context`、`validate-plan`、`commit-plan`。
规划过程的 [Skill](../glossary.md#skill) 要求先定义结果、约束、未知项与验收，
按 L0/L1/L2/L3 选择必要的拆解深度。

第一阶段只读适用 Profile 的 description 确定候选；
第二阶段用结构检查了解所需候选而不把所有正文激活进执行上下文。
Project 资料与 Team 方法同样先读有界候选，再选择稳定引用与版本，按字节预算读这次真正需要的内容。
通用职责/Skill 可以作为方法依据；只有可分配 Profile 才进入 allocation。两者不互相冒充。
`inspection.candidate_refs/inspected_refs` 进入预览，但这些字段是提交的证据声明，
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
验证事项归属、循环、最终集成等待和图闭包，返回 problems 与 plan_digest（合同 `/4`）。
规划已有事项时带 `target_task_id/expected_revision/member_revisions`；成员快照参与 digest，
预览后 Root、既有成员或成员归属改变会拒绝提交。`prerequisites` 引用独立事项，不把它们纳入成员。
`commit-plan` 重验同一输入和 digest，先确认 Context 存储可用，保留/先创建稳定 Root，
再用 digest/key 幂等键创建成员。创建顺序不是执行顺序。

创建是逐 Task 事务，不是整个计划的单一原子事务。
`plan_pending` 锁住整件事的领取与普通修改；依赖、brief、spec 完整后最后解锁 Root。
部分失败保留已提交事实，用同一 digest/key 恢复，不另建一件事或重复成员。
新成员在同一 SQL 事务中推进 Root 修订，避免成员加入与 Root 完成之间的竞态。
重试依靠幂等键（失败后用同一 digest 重试），不能把中途失败描述成完全没有状态写入。

## 4. 接受的计划与当前状态

提交只留下 Task、依赖边和各 Task 的 brief/spec；每个 Task 带 `plan_receipt_ref`
（`work-plan://plan:<digest>`）标明它来自哪一次计划。不另存计划收据或变更证据（对应的表由 `retired.drop.v9` 删除）。
版本升级走 `upgrade_task_profiles` 的审阅合同，不静默跟随最新 Profile。
事项身份由显式归属确定，不再以全图唯一最终汇点决定；拆分保留原 Root ID、URL、评论。
预览/提交不保证跨 SQL、正文和外部 Agent 的全局原子事务，外部执行也不具备 exactly-once 保证。

## 代码证据

- `oc_app/capabilities/work/planning_role.py:1`：披露过程和工具。
- `oc_app/modules/work/application/service.py:354`：预览与验证。
- `oc_app/modules/work/application/service.py:579`：allocation 约束。
- `oc_app/modules/work/application/service.py:746`：逐 Task 提交及材料发布。
- `oc_app/tests/check_work_planning.py:1`：规划合同测试。
