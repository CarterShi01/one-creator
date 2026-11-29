---
doc: design
title: "收件箱：个人持久消息与处置"
status: current
summary: "Automation 的 inbox 组件维护 principal 的持久收件事实；Producer 只经 MessageSink 写入，业务对象和通知通道分别保有自己的权威。"
canon_ref: modules
last_reconciled: "2026-11-23"
owns: [message]
---

# 收件箱：个人持久消息与处置

术语索引：[Project](../glossary.md#project)。

收件箱是 [owner Module](../glossary.md#owner-module) [Automation](automation.md) 的 `inbox` 组件，
保存某个 [principal](../glossary.md#principal) 应知道或处理的持久事实。
它不是聊天会话，不拥有被引用的 Task、Project 或外部事件。

## 1. 模型

稳定引用是 `message://msg_<24hex>`。
受信 Producer 以 `producer_id + source_event_key` 幂等接纳；
模块外的 Producer 只依赖 `automation.api` 的 `MessageSink`（publish / resolve / withdraw / open_for / open），
由 `AutomationModule.message_sink(producer_id, recipient)` 绑定 producer 与收件人；
相同身份但冲突内容不能静默覆盖。
正文仅保存有界 summary/instruction 和 typed subject/evidence refs。

生命周期为 `open/resolved/withdrawn`；
收件人的 `read/snooze/acknowledge` 是处置事实。
`completion_policy=source` 需要原 Producer 解决；
只有相应确认策略允许 acknowledge 结束消息，已读不代表源业务完成。

## 2. 身份与投递

人经 `/v1/messages`，Agent 经 Runtime [Role](../glossary.md#role) `automation/inbox` 下的消息工具
访问同一 [Application](../glossary.md#application)。每条消息在等谁、被怎样处理过，见 [Automation](automation.md) 的 router。
actor 来自请求身份，个人读取和处置按 recipient 精确隔离。
同一人的 Agent 可以读取同一 Inbox，不存在独占“主 Agent”。
引用目标再次由目标 owner 授权，Inbox 可见不意味着目标正文可见。

确定性 Producer 的收件人由组合配置 `OC_MESSAGE_RECIPIENT_REF` 绑定，
不能自动从 Account owner 角色猜测；`recipient="caller"` 的 sink 发给当前请求的人。受控机器命令有专门 Producer 准入，
不是开放的“任意 Agent 发任何人的消息”接口。

## 3. 唤醒不等于执行

Work 的 `work.dispatch` Producer 提供有任务、无人领取、等待回答、阻塞和完成提示。
Automation 的 delivery 组件及其外部适配器负责发送，收件箱负责持久事实。
提示只要求 Agent 经 `work/claim` 回源领取，不携带任务正文或租约 Token。
通知送达不是 Task 已领取或已完成。

MCP 只有被 Agent 调用时才把内容带入上下文，不会自动向任意闲置会话注入消息。
独立 Autopilot 可以主动轮询和驱动会话，这不使收件箱成为模型运行时。
动作 `automation/review` 是 Agent 带用户处理 Inbox 的过程说明，不是服务端自动处理器。

## 代码证据

- `oc_app/modules/automation/inbox/domain/model.py:1`：引用、正文和状态约束。
- `oc_app/modules/automation/inbox/application/service.py:1`：持久收件与处置。
- `oc_app/modules/automation/inbox/adapters/objectdb_repository.py:1`：存储适配。
- `oc_app/modules/automation/api/producer.py:1`：生产者端口。
- `oc_app/http_api/message.py:1`：个人 HTTP 合同。
- `oc_app/http_api/message_commands.py:1`：受控 Producer 命令。
- `oc_app/modules/work/application/lease_messages.py:1`：派发提示来源。
