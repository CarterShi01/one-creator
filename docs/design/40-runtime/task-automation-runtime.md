---
doc: design
title: "自动 Task 的领取、租约与唤醒"
status: current
summary: "Agent 经 MCP 的 work/claim 领取自动 Task 并持租约执行；租约到期回收，连续过期阻塞；OC 用 Message 通知有任务可领。"
canon_ref: runtime
last_reconciled: "2026-11-10"
owns: [task-automation-runtime]
---

# 自动 Task 的领取、租约与唤醒

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、[Role](../glossary.md#role)、
[Application](../glossary.md#application)、[Object DB](../glossary.md#object-db)、
[Task Lease](../glossary.md#task-lease)、[Wake Level](../glossary.md#wake-level)。

决策依据：[领任务与唤醒决策](../../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)。

## 1. 什么 Task 可以被领

Work 在 Object DB 里保存 Task、依赖边和租约。一个 Task 可以被自动领取，需要同时满足：

- 执行方式是 `automatic`，且执行材料已提交（创建流程先写 `brief.md`，成功后才打开发布闩）。
  规划一次创建整张 DAG 时，发布闩整批延后：全部 Task、依赖边和 brief 建好后，从 Root Task 向上游依次发布。
- 依赖全部完成（Task 读取为 ready）。
- 当前没有未结束的租约。
- 所在 Project 和整个实例都没有暂停派发。

Task 的 `execution.hand` 指定 Agent 种类。`next-task` 只把 Task 交给种类匹配的 Agent；
Agent 在 `register-agent` 时声明了服务哪些 Project，就只在这些 Project 里找。

## 2. Agent 一侧的调用

Agent 进入 MCP Role `work/claim`，按下面的顺序调用：

| Tool | 作用 |
|---|---|
| `register-agent` | 声明 Agent 种类、唤醒方式（及心跳间隔）、服务的 Project；开始一次可达性测量 |
| `next-task` | 领取下一个可做的自动 Task；没有时返回原因（`paused`、`busy`、`none`）和建议的重试间隔 |
| `claim-task` | 按名领取一个就绪 Task，自动或手动都可以；用户在自己的 Agent 里说「去做 Task #N」走这里 |
| `report-progress` | 汇报一句进展，顺延租约，返回人的当前指令 |
| `ask-human` | 向人提问或请求批准，租约进入等待 |
| `submit-task` | 证据齐全后提交，完成 Task |
| `release-task` | 交还 Task 并说明原因；`blocked=true` 时 Task 进入阻塞，不再被派发 |

领取成功时返回一次性租约令牌、Task 内容、执行描述和固定的持有者说明。库里只存令牌的哈希；
之后的汇报、提问、提交、交还都必须带令牌，且调用者必须是租约所属用户。每个 Agent 同时持有的租约数默认为 1
（`OC_WORK_LEASE_PER_AGENT`），达到上限时 `next-task` 返回 `busy`。

领取时 Task 移到运行中，`attempt_no` 递增。真正持有之后，Work 才从直接依赖的 `findings.md`
重算本 Task 的 `inherited.md`。执行描述里的 execution ref 按 DAG 身份选择：普通 Task 用
`work/task-execution`，唯一 Root 用 `work/root-task-execution`。Agent 先 open 该 Role，再按需 list 和
read 文档；结果只能经该 Role 声明的 Publication 写入 `findings.md` 和 `acceptance.md`，需要续做时追加 `notes.md`。

## 3. 租约

| 规则 | 内容 |
|---|---|
| 排他 | 每个 Task 至多一份未结束租约，由表 `work_task_lease` 的唯一约束 `UNIQUE(task_id, is_open)` 保证 |
| 期限 | 默认 15 分钟（`OC_WORK_LEASE_TTL_SECONDS`）；建议每三分之一期限汇报一次，至少 30 秒 |
| 续租 | 每次 `report-progress` 顺延到期时间 |
| 指令 | 每次返回都带 `control`：`continue`、`pause`、`stop`；租约等人回答时为 `wait`。Agent 回传 revision 作为送达回执 |
| 等人 | `ask-human` 后状态为 `waiting_human`，不按 15 分钟回收；最长等待默认 7 天（`OC_WORK_LEASE_WAIT_SECONDS`）。人回答后回到 `active` 并重新计时 |
| 到期 | 到期的租约关闭为 `expired`，Task 回到待办，重新可领 |
| 阻塞 | 自上次人解除阻塞以来连续 3 次过期（`OC_WORK_LEASE_MAX_EXPIRIES`），Task 进入阻塞并通知人 |
| 状态 | 未结束：`active`、`waiting_human`；已结束：`succeeded`、`released`、`expired`、`revoked` |

每次租约操作都会先回收已到期的租约，所以 Agent 只要还在调用 OC，到期就会被及时处理。
进展、提问、回答、指令、拒绝、提交、交还、到期、撤销都作为事件追加到该 Task 的时间线（`work_task_lease_event`）。
旧租约与时间线在重新执行后保留。

## 4. 完成判定

`submit-task` 只在租约为 `active` 且未被暂停时受理，并使用与手动完成相同的证据判定：Task Context 里
`findings.md` 非空，`acceptance.md` 含独立的 `OC-ACCEPTANCE: PASS` 行。证据不全时提交被拒，返回缺少的项；
租约仍然有效，Agent 补齐后再交。通过后 Task 完成，租约关闭为 `succeeded`，返回因此解锁的下游 Task。

自动 Task 只能经租约完成：用户直接把自动 Task 移到 done 会被拒绝。

## 5. 人一侧的控制

人通过 Cockpit 或 MCP 的 Work Role 查看与干预：

| 操作 | MCP Tool | HTTP |
|---|---|---|
| 查看时间线、当前问题、指令 | `task-lease` | `GET /v1/work/lease` |
| 停止、暂停、恢复、改方向（steer） | `control-task` | `POST /v1/work/lease/control` |
| 回答 Agent 的问题 | `answer-task-question` | `POST /v1/work/lease/answer` |
| 派发总览：暂停状态、被持有和等待中的 Task、Agent 可达性 | `dispatch-status` | `GET /v1/work/dispatch` |
| 暂停或恢复整个实例或一个 Project 的派发 | `set-dispatch-pause` | `POST /v1/work/dispatch/pause` |
| 让一个 Agent 被叫一声 | `ping-agent` | `POST /v1/work/agents/ping` |

停止会立即关闭租约为 `revoked` 并阻塞 Task；持有者在下一次调用 OC 时得知租约已不存在。
暂停与改方向写入租约的 `control`，在持有者下一次汇报时送达。阻塞的 Task 由人移回待办即可重新被领取；
要换一个 Agent 接手，就让那个 Agent 用 `claim-task` 按名领取。

## 6. 唤醒

Agent 用 `register-agent` 声明自己怎样得知有任务可领，按强弱排列：

| 级别 | 方式 |
|---|---|
| `events` | Agent 的客户端经 MCP 订阅 OC 事件 |
| `provider` | OC 经通知适配器调用厂商的消息或触发接口 |
| `channel` | OC 在 Agent 已在监听的聊天或代码渠道里 @ 它 |
| `session` | 已打开会话里的钩子在 Agent 停下前向 OC 要下一个任务 |
| `heartbeat` | Agent 自己的定时任务按固定间隔调用 `next-task`；建议 180 分钟，可选 480 / 180 / 30 |
| `human` | OC 提醒人，由人让 Agent 去领 |

OC 不新建唤醒通道。它以 producer `work.dispatch` 提交持久 Message，由现有通知适配器送达：

| Message | 何时 |
|---|---|
| `work.dispatch.available` | 有任务可领；每个 Project 同一时间至多一条，正文只有固定指令，不含任务内容 |
| `work.dispatch.unclaimed` | 一个 Task 待领超过 30 分钟（`OC_WORK_UNCLAIMED_ESCALATION_SECONDS`）仍无人领，提醒人 |
| `work.lease.waiting` | Agent 提问，等人回答 |
| `work.lease.blocked` | Task 因交还、被停止或连续过期而阻塞 |
| `work.lease.completed` | 自动 Task 经提交完成 |

对应情况结束时（被领取、已回答、已解除阻塞），OC 会把相关 Message 标为已处理。
OC 按实测响应时间向人显示 Agent 的可达性：随叫随到、每 N 分钟查看一次、需要你提醒。

## 7. OC 进程内的后台工作

OC App 进程里只有一个派发清扫线程（`oc-work-dispatch-sweeper`）。它按 `min(待领提醒阈值 / 4, 300)` 秒、
至少 30 秒的间隔运行，做两件事：回收到期租约，并为待领过久的 Task 发提醒 Message。这两件都是 Work 与
Message 的数据维护，不启动、不调用任何 Agent。也可以经 `POST /v1/work/dispatch/sweep` 手动触发一次。

Agent 自己的定时任务、触发器和钩子由 Agent 运行。OC 只记录 Agent 上报的这些自动化（Resident 的
automations 记录），不运行、不触发、不重试它们。

代码锚点：`oc_app/modules/work/application/leases.py:1`、`oc_app/modules/work/policies/task_lease.py:1`、
`oc_app/modules/work/policies/task_collaboration.py:1`、`oc_app/modules/work/adapters/objectdb_leases.py:1`、
`oc_app/capabilities/work/claim.py:1`、`oc_app/hosts/service/dispatch_sweeper.py:1`、
`hands/adapters/entrypoints.json:1`。
