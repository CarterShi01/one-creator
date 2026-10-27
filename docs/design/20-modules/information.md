---
doc: design
title: "Information：外部信息事件与送达"
status: current
summary: "Information 统一拥有外部事件、Officer 处理轨迹和可靠送达意图；连接器只把 transport envelope 交给 Information Hermes。"
canon_ref: modules
last_reconciled: "2026-10-27"
owns: [information]
---

# Information

术语索引：[owner Module](../glossary.md#owner-module)、[Contexture](../glossary.md#contexture)、
[Provider](../glossary.md#provider)、[Adapter](../glossary.md#adapter)、[Hand](../glossary.md#hand)、
[Domain](../glossary.md#domain)、[principal](../glossary.md#principal)。

Information Module 拥有 `Information Event`、处理阶段、InfoInteractionOfficer 判断、跨域行动引用和
delivery receipt。它的固定生命周期是：

```text
received → enriched → triaged → actioned → delivered → archived
```

ContentIngress 与 ContentOutgress 是 Information 内部的富化和送达阶段，不是一级 Module。材料抽取由
Information Adapter 直接协调 VLM、可选文章提取器和显式 ASR command；未执行的第三方 Skill 源码不作为
provider 能力展示。事务 Outbox 位于同一 Module 的 adapter 边界。

外部 IM、RSS 和 webhook connector 位于 `hermes/instances/information/connectors`。它们只提交带传输幂等键的
envelope，不持有 OC token，也不创建业务事件。Information Hermes 持久化 envelope 后启动固定
InfoInteractionOfficer Profile；Agent 首先经 Contexture 的 `information/ingest-event` 创建事件，再推进后续节点。

外部回复只能由 Officer 调用 `information/queue-delivery` 建立意图。Information delivery worker claim Outbox，
使用 delivery id 作为平台幂等键发送，并把平台 receipt 写回事件。Conversation Hermes 和普通 Hand 不持有这条
外部回复链路。

`oc_app/modules/information/declaration_data/topology.yaml` 仍是 Hermes Information Adapter 的处理能力和下游
连接来源；Resident Hermes Adapter 把它转换成 Provider Offer 与 Connection。Cockpit 的“系统 → 信息集成”
只读取统一 Resident 投影，并按入站、应用/工具、出站分组；Information Event、Officer、Outbox 与 delivery
receipt 仍完全属于本 Module，没有迁入 Resident。

Cockpit 的一级“消息”读取 Message Domain 中由确定性 Producer 上报的 principal Inbox。
外部事件位于“消息 → 外部消息”，Resident Chat 位于一级“聊天”，常驻 Provider 的能力与连接目录位于
“系统 → 信息集成”。
三者共享秘书心智，但仍保持各自的事件、Session 和运行权威。

代码锚点：`oc_app/modules/information/application/service.py:1`、
`hermes/instances/information/service.py:1`、`oc_app/hosts/workers/information_delivery.py:1`。
