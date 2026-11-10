---
doc: design
title: "Task 领取与派发接口"
status: current
summary: "Agent 经 Runtime MCP 的 work/claim 领取并提交 Task，人经 Work 工具与 /v1/work/lease、/v1/work/dispatch 查看和控制租约。"
canon_ref: interfaces
last_reconciled: "2026-11-10"
owns: [automation-interface]
---

# Task 领取与派发接口

OC 不启动 Agent。automatic Task 就绪后进入可领队列，Agent 经已连接的 Runtime MCP 主动领取；
Work 为每个 Task 至多保留一份未结束的租约，Task 状态、租约和进展时间线都归 Work。
决策见 [领任务与唤醒决策](../../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)，Work 合同见
[`20-modules/work.md`](../20-modules/work.md)。

术语索引：[Task Lease](../glossary.md#task-lease)、[Wake Level](../glossary.md#wake-level)、
[Role](../glossary.md#role)、[principal](../glossary.md#principal)。

## Agent 侧：`work/claim`

| Tool | 作用 |
|---|---|
| `register-agent` | 登记 Agent 种类（`agent`）、唤醒方式（`wake`）、心跳间隔（`heartbeat_minutes`）和服务的项目（`projects`），并开始一次可达性测量 |
| `next-task` | 领取下一个本 Agent 可执行的 automatic Task；没有时返回原因 |
| `claim-task` | 按 `project + task_id` 领取一个就绪 Task，automatic 或 manual 均可 |
| `report-progress` | 用一句话汇报进展，顺延租约，返回人的当前指令 |
| `ask-human` | 向人提问或请求批准；租约进入 `waiting_human`，等待期间不按普通到期回收 |
| `submit-task` | 结束 Task；须持有效租约，且 `findings.md` 与含 `OC-ACCEPTANCE: PASS` 的 `acceptance.md` 已发布 |
| `release-task` | 交还 Task 并说明原因；`blocked=true` 时 Task 不再回到可领队列 |

领取成功时只返回一次租约令牌，库里只存哈希；之后的汇报、提问、提交、交还都凭令牌进行，调用者必须是
租约所属的 principal。领取结果携带 execution descriptor，按 DAG 身份指向 `work/task-execution` 或
`work/root-task-execution`，并在持有后重算 `inherited.md`。Agent 再按该 Role 的 Publication 发布结果。

返回给持有者的 `control.desired` 取 `continue`、`pause`、`stop`；租约处于 `waiting_human` 时返回
`wait`。Agent 回传 `control_revision` 作为指令送达回执。提交缺证据时返回缺少的项，租约仍有效，补齐后可再交。

## 租约规则

| 规则 | 默认 | 配置 |
|---|---|---|
| 每个 Task 至多一份未结束租约 | 数据库唯一约束 | — |
| 租约时长 | 15 分钟；建议每 5 分钟汇报一次 | `OC_WORK_LEASE_TTL_SECONDS` |
| 等人回答的最长时间 | 7 天 | `OC_WORK_LEASE_WAIT_SECONDS` |
| 连续过期上限 | 3 次后 Task 阻塞并通知人 | `OC_WORK_LEASE_MAX_EXPIRIES` |
| 无人领取提醒 | 30 分钟 | `OC_WORK_UNCLAIMED_ESCALATION_SECONDS` |
| 每个 Agent 同时持有 | 1 | `OC_WORK_LEASE_PER_AGENT` |

租约状态：未结束为 `active`、`waiting_human`；结束为 `succeeded`、`released`、`expired`、`revoked`。
到期的租约在任何租约调用进入时回收，Task 回到可领队列；OC App 进程内还有一个定时清扫
（`oc_app/hosts/service/dispatch_sweeper.py`），负责回收和无人领取提醒。它只维护 Work 与 Message 数据，不启动 Agent。

## 人侧：Work 工具与 Human HTTP

| MCP Tool（`work`） | HTTP | 作用 |
|---|---|---|
| `task-lease` | `GET /v1/work/lease` | 读取 Task 的持有者、历次领取与进展时间线 |
| `control-task` | `POST /v1/work/lease/control` | 对持有者 `stop`、`pause`、`resume` 或 `steer`（附说明） |
| `answer-task-question` | `POST /v1/work/lease/answer` | 回答持有者的未决问题，租约回到 `active` |
| `dispatch-status` | `GET /v1/work/dispatch` | 暂停范围、被持有与等待中的 Task、各 Agent 的可达性 |
| `set-dispatch-pause` | `POST /v1/work/dispatch/pause` | 暂停或恢复派发；单项目需项目写权限，全局需 owner |
| `ping-agent` | `POST /v1/work/agents/ping` | 发起一次可达性测量，Agent 下一次调用时作答 |
| — | `POST /v1/work/dispatch/sweep` | owner 立即执行一次清扫 |

停止在持有者下一次调用 OC 时生效。改派 = 停止当前租约后，由另一个 Agent 用 `claim-task` 领取。

## 唤醒

唤醒 Agent 使用持久 Message，producer 为 `work.dispatch`，类型包括 `work.dispatch.available`、
`work.dispatch.unclaimed`、`work.lease.waiting`、`work.lease.blocked`、`work.lease.completed`。
每个项目同一时间至多一条「有任务可领」的 Message，正文只有固定指令，不含 Task 内容；送达走现有通知适配器。
唤醒级别由强到弱为 `events`、`provider`、`channel`、`session`、`heartbeat`、`human`，
接入说明见 `/api/setup` 的 `dispatch` 段（`hands/adapters/entrypoints.py` 的 `dispatch_contract`）。

## 规划入口

Task 规划经 Runtime MCP 的 `work/planning` 进入：预览和提交都显式携带 `root_key + tasks`，只接受唯一
汇点等于 `root_key` 的无环计划。提交完成全部 Task、依赖和 brief 后才整批发布 automatic Task；Root、
成员和执行顺序始终从 Kanboard 原生依赖推导。

代码锚点：`oc_app/capabilities/work/claim.py:1`、`oc_app/capabilities/work/role.py:1`、
`oc_app/modules/work/application/leases.py:1`、`oc_app/modules/work/policies/task_lease.py:1`、
`oc_app/http_api/routes.py:44`、`oc_app/hosts/service/dispatch_sweeper.py:1`、
`oc_app/capabilities/work/execution.py:1`。
