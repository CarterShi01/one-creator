---
doc: design
title: "Information：外部事件与可靠送达"
status: current
summary: "Information 拥有外部事件、富化分流轨迹和投递意图；外部处理器与连接目录的存在不等于现场连接成功。"
canon_ref: modules
last_reconciled: "2026-11-12"
owns: [information]
---

# Information：外部事件与可靠送达

[owner Module](../glossary.md#owner-module) Information 保存外部事件及其处理状态；
外部 [Adapter](../glossary.md#adapter) 和 Agent 提供输入或处理能力，
不因接触传输消息就取得业务权威。

## 1. 接纳与状态

`canonical_event` 接受 `source`、`source_event_id` 和对象 payload，
以来源身份导出 `info_<24hex>`，保存正文摘要、优先级、线程引用和有界 payload。
优先级为 `p0/p1/p2/p3`。状态闭集是
`received/enriched/triaged/actioned/delivered/archived/failed`。

这些状态不是每次都必经的直线：received 可以直接 triage 或 archive，
失败状态可按规则重试。所有推进由 domain 的转换表裁决并追加 history。
`information.manage` 和实时授权约束管理操作。

## 2. 处理阶段与送达

公开面有 `ingest/process/record_triage/queue_delivery/record_delivery`，
以及 overview、connections 和 get_event。
ContentOutgress 是模块内部协作阶段，不是独立顶层业务 owner。
OC 自己没有模型，不做材料抽取（`enrich` 与视觉模型调用已于 2026-11 删除，`enriched` 状态只为旧事件保留）；外部处理器是可选适配器；未连接时 overview 明确返回 unavailable，
连接目录中的 configured 与实际 connected 也分别呈现。

投递先建立受控 delivery 意图与 Outbox，再由 delivery worker 发送并记录结果。
可靠送达意味着可追踪的意图、重试和回执，不等于收到 HTTP 成功就认定最终外部交付。
外部服务、Officer 处理器和具体通道各自仍有凭据及现场门禁。

## 3. 与 Message、Resident 的区别

- Information Event 是外部材料和处理轨迹。
- Message 是某个 [principal](../glossary.md#principal) 的持久收件事实。
- Resident 汇总外部常驻能力、自动化与连接的报告。

三者可通过 typed ref 协作，不能用一个视图替换别的模块的事件或收据。
当前合同不能据此推导出 OC 原生聊天、任意 IM 会话控制或任意 cron 执行能力。
Runtime MCP 和 Human HTTP 都通过 Information 公开面修改事件。

## 代码证据

- `oc_app/modules/automation/sources/domain/model.py:1`：事件和完整转换表。
- `oc_app/modules/automation/sources/application/service.py:1`：授权、处理器状态和用例。
- `oc_app/modules/automation/sources/api/facade.py:1`：公开操作闭集。
- `oc_app/modules/automation/sources/adapters/outbox.py:1`：事务送达适配。
- `oc_app/hosts/workers/information_delivery.py:1`：实际投递 worker。
- `oc_app/modules/automation/reports/application/service.py:1`：不同的上报 owner。
