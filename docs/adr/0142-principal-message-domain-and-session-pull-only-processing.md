---
id: "0142"
title: "Message 成为 principal 收件域；所有 Agent 在当前 Session 中按需拉取处理"
status: accepted
date: 2026-09-21
decision: "以独立 Message owner Module 取代 Founder Communication/FounderSignal：Message 精确寻址 Account principal，拥有幂等投递、生命周期和每 principal disposition；同一 Application 同时经显式 Human HTTP 与 Runtime MCP Message Role 暴露。Agent 原生 Session 就是处理现场，系统不建立 Conversation Domain，不给 Message 绑定 handler Session，也不唤醒或向闲置 Session 异步注入。Resident Hermes 只因 Cockpit 提供常驻聊天入口而不同，业务权限、Message 接口和处理语义与其他 Hand 相同。"
why: "Founder-only Signal、Panel 投影和 Resident 服务端预解析把同一项注意力事实分裂为专属收件箱、页面状态和特权处理路径，也使 Codex、Claude 与 Hermes 无法在各自当前 Session 中平级处理。把收件事实按 principal 建模并让 HTTP/MCP 共用 Application，可保留可靠异步投递，又不把通信域膨胀成会话、调度或主 Agent。"
design_refs: [modules, interfaces, runtime, data]
deciders: [founder, architect]
tags: [message, principal, mcp, cockpit, session, hermes]
depends_on: ["0125", "0134", "0141"]
related_to: ["0120", "0122", "0133"]
supersedes: ["0134"]
superseded_by: null
---

# 0142. Message 成为 principal 收件域；所有 Agent 在当前 Session 中按需拉取处理

## 决策

### 1. Message 是收件事实，不是对话

Message 保存“某个 principal 应当知道或处理的一项持久事实”。它拥有 canonical
`message://msg_<24hex>` 引用、注册 Producer、`producer_id + source_event_key` 幂等、
`open/resolved/withdrawn` 生命周期，以及收件人的 read/snooze/acknowledge disposition。
被引用的 Task、Project、Attempt、Session、Information Event、Notebook 和健康事实仍由原 owner 解释。

系统不新增 Conversation、Thread 或处理 Session authority。Message 不保存 transcript、turn、agent、provider、
handler、claim 或 Cockpit URL，也不反向读取源 Repository 猜测业务状态。

### 2. principal 是唯一收件边界

每条 Message 精确发给一个 `principal://<id>`，创建前由 Account 校验该主体有效。同一 principal 签发的
Hermes、Codex、Claude 或其他 Hand credential 看到同一 Inbox；其他 principal 对该 ref 得到不泄漏存在性的
结果。第一份合同不以 Agent、Session 或 team broadcast 寻址。

Producer 只能通过 composition-bound `MessageSink` 或经评审的类型固定 machine command 发布、解决和撤回；
调用方不能自报 producer、message type、priority 或 completion policy。普通收件人只能修改 disposition。
`completion_policy=source` 必须回源解决，`acknowledge` 才允许收件人确认并结束 Message。

确定性系统 Producer 的 recipient 由 deployment composition 通过 `OC_MESSAGE_RECIPIENT_REF` 显式绑定；Account
owner role 不隐含 Inbox 路由。多 owner 部署不得按排序、登录时间或其他启发式规则选择所谓主 owner。历史收件箱
切换也必须由维护者显式提交目标 principal，并在同一迁移事务中验证它仍是 active owner。

### 3. Human HTTP 与 Runtime MCP 是同一 Application 的平级 adapter

Cockpit PC/Phone 使用 `/v1/messages` 的 list/get/read/snooze/acknowledge；所有 Hand 使用 Runtime MCP 根
`message` 下的同语义五个 Tool。两者都从认证上下文取得 actor，调用同一个 `MessageApplication`，共享 DTO、
授权、CAS、幂等 receipt 和状态机。Panel 只转发/校验 canonical DTO，`/api/overview` 不再拼装消息。

Message 写入口不作为通用 HTTP/MCP publish Tool 暴露。可靠提醒只能在 Message 提交后作为 secondary
transport 观察，不成为另一份正文或状态 authority。

### 4. Session 只按需 Pull，绝不被 Message 主动驱动

MCP 不把异步 Message 强行插入正在闲置的 Session，也不创建、唤醒、选择或绑定 Session。只有当前 Agent
在当前对话主动打开 Message Role 并调用 Tool 时，结果才进入该 Session 上下文。若 Message 携带 owner typed
ref，Agent 再显式打开对应 Role；Runtime Center 和 Assistant Gateway 不预解析 Message 或替 Agent 选择现场。

Resident Hermes 的唯一特殊性是 Cockpit 提供常驻、可恢复的 chat surface。它仍在自己的 native Session 中
调用同一个 Runtime MCP，不拥有专属 Message API、额外业务权限、后台 Inbox 消费或“主 Agent”地位。

## 后果

- 人和所有 Hand 对同一 principal Inbox 使用一套权威语义，Cockpit 不再拥有第二套 triage 真相。
- 异步投递可靠，但不会制造未被用户选择的 Session 活动；“常驻”是界面属性，不是业务特权。
- Message 数据迁移为一次性 schema cutover；旧表、旧 endpoint、旧 ref alias、双写和 runtime fallback 不保留。
- 将来若需要 broadcast、订阅或 Agent 间实时通信，必须另行定义，不能扩张当前 principal Message 合同。

实现与迁移细节见
[`message-domain-terminal-architecture-design.md`](../briefs/message-domain-terminal-architecture-design.md) 和
[`message-domain-terminal-architecture-execution-plan.md`](../briefs/message-domain-terminal-architecture-execution-plan.md)。
