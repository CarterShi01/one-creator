---
doc: design
title: "Message：principal 收件事实与平级处理"
status: current
summary: "Message 拥有面向 principal 的可靠投递、生命周期和收件处置；Human HTTP 与 Runtime MCP 共用同一 Application。"
canon_ref: modules
last_reconciled: "2026-11-10"
owns: [message]
---

# Message

确定性 Producer 的目标 principal 由部署 composition 通过 `OC_MESSAGE_RECIPIENT_REF` 显式绑定。Account owner
角色不是收件路由策略；多 owner 部署不得自动选取收件人。

术语索引：[owner Module](../glossary.md#owner-module)、[principal](../glossary.md#principal)、
[Application](../glossary.md#application)、[Hand](../glossary.md#hand)、[Role](../glossary.md#role)。

Message 是独立 owner Module，保存“某个 principal 应知道或处理的一项持久事实”。它拥有
`message://msg_<24hex>` 引用、受信 Producer 目录、`producer_id + source_event_key` 幂等接纳、
`open/resolved/withdrawn` 生命周期和收件人的 read/snooze/acknowledge disposition。

Message 只保存有界 `summary/instruction` 和 typed `subject_refs/evidence_refs`。Task、Project、Task 租约、
Information Event 与健康状态必须回源 owner 解释。`completion_policy=source` 只能由
原 Producer 解决；`acknowledge` 才允许收件人确认后结束 Message。

Cockpit PC/Phone 经 `/v1/messages` 调用 Message Application；任意外部 Agent 经 Runtime MCP
`message` Role 调用同一 Application。actor 一律来自认证上下文，请求体不能指定 recipient 或 producer。
同一 principal 的所有 Agent Session 看到同一 Inbox，没有主 Agent 或专属 handler。
Tenant role 或管理员身份不授予读取其他 principal Inbox 的权限；list/get/disposition 全部以请求 principal 精确
匹配 recipient。`subject_refs` 只是回源引用，打开目标时仍由对应 owner Module 重新授权。

Message 不依赖 Cockpit 或任何 Agent 运行时。MCP 不会创建 Agent 会话或向闲置会话注入 Message；只有
Agent 主动调用 Tool，Message 才进入它的上下文。OC 不提供第二套业务权限或 Message 接口。

Message 也是唤醒 Agent 的载体。Work 以 producer `work.dispatch` 提交「有任务可领」「无人领取」
「等你回答」「已阻塞」「已完成」五类 Message，由现有通知适配器把它们送到 Agent 的厂商接口、所在渠道或人本人；
正文不含任务内容。哪种 Agent 怎样被唤醒见 [工作系统](work.md#派发提醒与唤醒)。

代码锚点：`oc_app/modules/message/application/service.py:1`、
`oc_app/modules/message/adapters/objectdb_repository.py:1`、`oc_app/http_api/message.py:1`、
`oc_app/capabilities/message/role.py:1`。
