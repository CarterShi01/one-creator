---
doc: design
title: "Founder Communication：确定性报告与持久 Inbox"
status: current
summary: "Founder Communication 统一拥有面向 Founder 的投递协议与收件轨迹；业务事实留在 owner，只以 ref 关联。"
canon_ref: modules
last_reconciled: "2026-09-06"
owns: [founder-communication]
---

# Founder Communication

术语索引：[owner Module](../glossary.md#owner-module)、[Role](../glossary.md#role)、
[Object DB](../glossary.md#object-db)。

Founder Communication 是独立 OC App Module。它拥有 `FounderSignal` 合同、注册 Producer、幂等接纳、解决轨迹与
Founder-only 查询；不拥有被报告的 Task、Attempt、Session、Project、健康、Notebook 或外部事实。

V1 的写入资格由代码决定。owner 模块在确定性状态推进点调用 composition-bound `FounderSignalSink`；
`producer_id + source_event_id` 是幂等键，同键异内容冲突。隔离进程只能调用经评审的类型固定 machine command，
不能上传 producer、signal type、严重度、摘要或任意正文。系统没有通用写 API，也没有 Agent 可发现的 Role/Tool。

`summary` 与 `guide` 有严格长度上限，`evidence_ref`、`action_ref`、`subject_refs` 指向 owner truth。原始日志、
Session transcript、token delta 与业务正文不得进入 Inbox。HITL 的时序是先持久发布，再 block/suspend；源恢复后
由同一 Producer resolve。Cockpit Panel 只 Pull 开放 Signal 并投影成 `MessageItem`，GET 不触发扫描或写入。

V1 不包含订阅、屏蔽 Policy、幕僚长或模型判断。是否需要 V2、以及如何引入，必须等 V1 真实使用证据后另行决策；
无论未来是否扩展，owner truth 只通过 ref 访问这一边界不变。

代码锚点：`oc_app/modules/founder_communication/domain/model.py`、
`oc_app/modules/founder_communication/domain/catalog.py`、`automation/founder_signals.py`、
`cockpit/panel/src/founder-signals.ts`。
