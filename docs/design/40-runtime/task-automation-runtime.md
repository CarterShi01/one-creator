---
doc: design
title: "自动 Task 的领取、租约与唤醒"
status: current
summary: "Work 以独占租约管理 Task 执行、人工控制和超时；Autopilot 通过同一合同驱动机器本机会话，不建立另一份完成状态。"
canon_ref: runtime
last_reconciled: "2026-11-12"
owns: [task-automation-runtime]
---

# 自动 Task 的领取、租约与唤醒

术语索引：[Project](../glossary.md#project)。

术语：[Role](../glossary.md#role)、[Task Lease](../glossary.md#task-lease)、
[Task Context](../glossary.md#task-context)、[Wake Level](../glossary.md#wake-level)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)。

## 1. 可领取条件与范围

`next-task` 只领取 ready automatic Task；执行材料需 `materials_committed`，
分配需 `dispatchable` 或 `allocation.state == no_team_required`，还检查 Agent 匹配和依赖。
显式 `claim-task` 另按其接口允许的模式校验，不能把它等同自动队列。

租约有 Project scope，也支持没有 Project 的 Task。全局暂停作用于全部，
Project 暂停作用于该 Project。每次持有者操作均重新检查身份与当前任务范围权限；
持有令牌不保留被撤销的访问权。

`register-agent` 的非空 Project 列表收窄候选范围，但不是权限授予。
当前 `next-task` 对缺省或空列表都回到调用者可写范围，不能把 `projects: []` 当成
“不接任何任务”的禁用开关。需要停派发时使用对应控制接口。

## 2. 一次持有

1. `register-agent` 上报种类与服务的项目；Autopilot 还上报机器、容量、版本和本机定时摘要。
2. `next-task` 按 holder 与并发槽筛选；unattended Task 只交给满足指定机器/Agent 的 Autopilot。
3. 领取建立独占租约，返回只在领取时暴露的秘密 token、执行描述和汇报间隔；
   数据库保存 token hash，公共投影不返回 token。
4. Agent 进入执行入口、按需读写任务正文并 `report-progress`。
5. `submit-task` 经 Work 的证据与状态检查决定完成；拒绝不应被 runner 解释为成功。

租约不保存任务正文。`check-lease` 为 Autopilot 提供低噪声续租与控制查询，
不会每轮追加一条进展事件；实际进展、问答、控制确认、提交和交回进入时间线。

## 3. 时间与状态

默认 active 租约 900 秒，建议每 300 秒汇报；等待人默认 7 天；
连续 3 次超时达到阻塞阈值；无人领取默认 1800 秒升级关注；每 holder 默认 1 份租约。
这些值经 `LeaseSettings` 有界配置，不是外部 Agent 的运行时超时。

开放状态为 `active/waiting_human`，关闭状态为 `succeeded/released/expired/revoked`。
关闭与返还 Task 是带 pending marker 的两步操作；中断后由后续操作或 sweep 补齐。
服务线程按阈值每 30–300 秒清扫，因此不是到期瞬间硬实时回收。

## 4. 等人、暂停与机器中断

`ask-human` 保存有界问题和选项；未读回答具有重试保护，不能被重复提问覆盖。
`answer-task-question` 恢复 active；回答在持有者读取后标记已送达。
`control-task` 支持 stop/pause/resume/steer，控制修订号用于确认消费。
服务端停止关闭租约，不直接接管供应商进程。

Autopilot 周期调用 `check-lease`，向本机 Omnigent 传递停止/方向/回答，
按本机 `max_rounds/max_restarts/stall_minutes` 处理轮次与故障。
其正常关闭先停止会话并交回；机器硬中断依赖服务端租约到期。
本机 schedules 创建普通 unattended Task；OC 只读取摘要，不远程重写这些定时配置。

## 5. 谁来领取

Message 只告诉人有任务可领，不携带整份任务正文。普通 Agent 在人让它去领时调用 `next-task`；
OC 不叫醒它，也不要求或记录它的定时查看。Autopilot presence 的近期调用只证明该调用链，不证明模型产出正确。

代码锚点：`oc_app/modules/work/application/leases.py:1`、
`oc_app/modules/work/policies/task_lease.py:1`、
`oc_app/modules/work/adapters/objectdb_leases.py:1`、
`oc_app/hosts/service/dispatch_sweeper.py:1`、
`autopilot/oc_autopilot/driver.py:1`、`autopilot/oc_autopilot/schedules.py:1`、
`autopilot/tests/test_driver.py:1`。
