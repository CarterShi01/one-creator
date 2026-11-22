---
doc: design
title: "Work：任务、依赖与执行租约"
status: current
summary: "Work 拥有可无项目的 Task、DAG、分配、独立 Context 和执行租约；Agent 经领取合同执行，Autopilot 是独立会话驱动进程。"
canon_ref: modules
last_reconciled: "2026-11-22"
owns: [work, hands, workspace]
---

# Work：任务、依赖与执行租约

Work 是 Task 与 [Task DAG](../glossary.md#task-dag) 的
[authority](../glossary.md#authority)。
看板、规划、租约和执行视图共用同一模型，不把外部 Agent 会话当作任务数据库。

## Work

Task 可以关联 Project，也可以不关联。
公开 API 中 `project=None` 通常表示全部可见任务，
列表的 `project="none"` 选择无项目任务；创建时 project 是可选关联，
带 Task id 的调用可把它用作关联断言，不能混用这些语义。
任务正文、验收、required capabilities、allocation、execution mode 与依赖由 Work 管理。

规划提交原生图，[Root Task](../glossary.md#root-task) 为唯一最终汇点。
图成员关系从依赖推导，不维护第二套成员清单。
[Task Context](../glossary.md#task-context) 独立存储于 Work 内容目录，
包含合同、直接交接、笔记、结果和验收；任务完成门检查结果材料。
普通与 Root 两套执行角色共用一个 `work/task-context` [Role](../glossary.md#role) 下的五个上下文 Tool（列、读、追加笔记、写结果、追加结果），
执行角色只写说明差异。`add_dependency` 拒绝会让一个 Task 汇入不止一个最终 Task 的边（之后谁都领不了），报错写明原因。
计划提交只在 Task 上留 `plan_receipt_ref`，不另存计划收据或变更证据。
详细合同见 [两阶段规划](work-planning-two-stage-disclosure.md) 与
[上下文](../10-application/context.md)。

## 领任务与租约

`work/claim` 提供注册、领取、保活、提问、提交与释放工具。
`next-task` 选择当前 actor 可写、依赖就绪、材料已提交、执行种类匹配的 automatic Task；
`claim-task` 可以显式领取就绪的 manual 或 automatic Task。
领取产生独占 [Task Lease](../glossary.md#task-lease)，Token 只给持有者，服务端保存哈希。

注册的非空 projects 列表可收窄后续默认领取范围；
projects 未提供或空列表都不能被解释成“禁止领取任何项目”。
当前 `next_task` 仅在 served 为真值时收窄，否则回到候选范围并执行实时授权。

默认租约 TTL 为 900 秒，建议汇报周期为 TTL 的三分之一；
等待人默认期限为七天，连续到期默认阈值为三次，配置可在政策允许范围调整。
pause/stop/steer 是服务端控制意图，Holder 通过进度或检查调用收到；
网络写成功不证明外部 Agent 已执行该指令。
到期收回与未领提醒只在写路径（领取、提交、汇报进度）和 sweeper 里做，`dispatch-status`、`task-lease` 是真正的只读。
人把任务改为完成或归档时，未结束的租约一并结束。工作租约认出 Agent 用的是调用它的凭据（OAuth client 或 hand），
Agent 名册因此显示真名；按 client 断开 Agent 时同时删除它的在场记录。

## 多机器

普通 Agent 按 [Hand](../glossary.md#hand) 种类领取。Autopilot 使用 `wake=resident`，
声明 machine、capacity、version 和本地 schedules，再以 machine/slot 领取匹配的 unattended Task。
机器槽位上限为 8，实际并发还受租约政策约束。
独立 Autopilot 可以启动/停止会话和按本地日程创建任务；这些执行不发生在 OC App 的 Work 服务内。

## 动作与补充说明

Work 的交给 Agent 的动作：集合上「规划」`work/plan`、「去领任务」`work/take`（先 `next-task`，
没有自动任务时用 `ready-tasks` + `claim-task`）、「整理」`work/tidy`；任务上「领这个任务」`work/take-task`、
「拆成子任务」`work/split`、「讲讲结果」`work/explain`。两个领取动作都要求 Agent 先把任务和打算告诉人，
提交 `submit-task` 前先给人看结果。页面直接执行的动作：「新建任务」、「补充说明」、「改状态」、「暂停」、「停止」、「换到当前版本」、「归档」。
「换到当前版本」只在 `GET /v1/work/task` 带出 `upgrade_required` 时出现，调用 `upgrade_task_profiles`。
对用户的状态词只有一套（`TASK_STATUS_LABEL`）：待办、可以开始、进行中、卡住、完成、已归档；「可以开始」是派生标记。
手动任务从卡住可直接改为完成，前提是依赖都已完成；报错区分「依赖未完成」与「当前状态不能直接完成」。

补充说明是任务评论：`POST /v1/work/comments` 追加一条（任务不必被持有），`GET /v1/work/comments?task_id=` 按时间读出，
存于 `work_task_comment`，只追加；由 Agent 凭据写的评论在 `author` 里带上 Agent 标签，读出时拆成 `author` 与 `via`，页面写明是哪个 Agent 代写。手动任务的状态经 `move`；自动任务只经持租约者 `submit-task` 带证据完成，
没有「结果等你确认」这一状态。Autopilot 机器声明的本地 schedules 仍随 `GET /v1/work/dispatch` 的 `machines[]` 返回，
页面不显示它们。

## 派发提醒

`work.dispatch` 经 Message 向人提示有任务、无人领取、等待人、阻塞与完成，
不把任务正文或 Token 放进消息。普通 Agent 由人告诉它去领取；只有 OC 自动驾驶自己领取。
服务端 sweeper 回收过期租约并更新提醒，既不直接运行模型，也不把送达等同领取。

## 执行目录

OC 不记录 Agent 在哪台机器的哪个目录里工作，没有 Project 执行工作区或目录登记。
Agent 在哪里执行由 Agent 自己决定；Task 不保存机器路径。

## 代码证据

- `oc_app/modules/work/api/facade.py:1`：任务与租约公开合同。
- `oc_app/modules/work/application/service.py:1`：任务、规划与 Context 用例。
- `oc_app/modules/work/application/leases.py:1`：领取、注册范围、控制及到期。
- `oc_app/modules/work/policies/task_lease.py:1`：租约参数和槽位政策。
- `oc_app/capabilities/work/claim.py:1`：准确的 MCP 工具声明。
- `autopilot/oc_autopilot/driver.py:1`：独立会话驱动。
