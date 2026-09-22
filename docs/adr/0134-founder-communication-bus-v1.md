---
id: "0134"
title: "Founder Communication Bus V1：确定性 Push、持久 Inbox、源事实只留引用"
status: superseded
date: 2026-09-06
decision: "新增独立 Founder Communication OC App Module，统一定义并持久化 FounderSignal；V1 只接收系统代码中显式绑定的确定性 Producer Push，Founder 经只读 Human API 与 Cockpit Pull 全部已接纳信号。Bus 只拥有通信投递与解决轨迹，业务真相始终留在 owner Module，Signal 只携摘要和 ref。跨进程写入只能使用类型固定、权限单一的 internal machine command adapter，不提供通用 Signal POST、Agent Role/Tool、订阅、过滤 Policy 或幕僚长裁决。"
why: "当前 Cockpit Message 在 GET /api/overview 时临时扫描多个 Authority、Runtime Center 和四列 Task 再拼装，既没有统一 Push 协议，也不能证明某条需要 Founder 的事项已经可靠到达。把通信协议收进独立 Module，可以在不复制业务事实的前提下提供幂等、持久、可查询的 Founder Inbox；先让硬编码 Producer 对上报负责，比一开始引入可配置 Policy 或 LLM 判断更容易验证，也不会让 Agent 自称重要就占用 Founder 注意力。"
design_refs: [modules, cockpit, task-automation-runtime, authorities]
deciders: [founder, architect]
tags: [founder, communication, signal, inbox, cockpit, automation, hitl]
project: "one-creator"
depends_on: ["0062", "0065", "0119", "0126", "0133"]
related_to: ["0072", "0097", "0132"]
superseded_by: "0142"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0142](0142-principal-message-domain-and-session-pull-only-processing.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0134. Founder Communication Bus V1

## 决策

### 1. Bus 是通信权威，不是业务权威

Founder Communication Module 拥有：某个受信 Producer 是否向 Founder 发布过一条 Signal、何时收到、是否被
源端解决。它不拥有 Task、Attempt、Session、Information Event、成本、健康或 Notebook 状态。

`summary` 和 `guide` 是投递时的有界说明；`evidence_ref`、`action_ref` 与 `subject_refs` 指回 owner Module。
V2 即使加入幕僚长或订阅，也不得把源正文、transcript 或业务状态搬进 Bus。

这修订了 ADR-0065 中“消息纯请求时投影、不能有自己的库”的过窄表述：Message 仍不是业务数据域，但可靠通信
本身可以有一份持久 Inbox。被引用的业务事实仍只有一份。

### 2. V1 的 Push 资格由代码决定

V1 不运行中央 Policy，也不让模型判断自己是否重要。每个 Producer 只有在代码中注册了固定 `signal_type`、
触发条件和字段映射后，才能获得绑定了 `producer_id` 的 `FounderSignalSink`。请求体不能指定或冒充 Producer。

首个竖切是 Automation HITL：Omnigent Session 出现 pending elicitation 时，Prefect 编排层必须先幂等发布
`automation.hitl.waiting`，再阻塞 Task 并 suspend；问题被回答并成功恢复 Flow 后，由同一 Producer 幂等解决。
Agent 不直接调用 Bus，也不需要知道 Bus 存在。

### 3. V1 只暴露内部写与 Founder 读

- Push：Python Application Port `FounderSignalSink.publish/resolve`，只由 composition root 注入给受信系统代码；
- 隔离进程：只能增加类型固定的 internal machine command adapter；身份与 `signal_type` 由服务端绑定，不能上传
  任意 Signal，也不进入 Human/Agent 能力目录；
- Pull：Founder-only Human GET API，提供有界列表和单条查询；
- Cockpit：Panel 把 FounderSignal 投影成兼容 `MessageItem`，两个 Cockpit 产品消费同一结果；
- 无 Agent Role、Skill、Tool；无浏览器或通用调用方可用的 POST Signal API。

交互式 Agent 正坐在 Founder 面前时，提问继续留在该 Session 的 approval/clarification UI，不再重复 Push。
只有无人值守执行离开当前对话、需要把 Founder 拉回现场时，确定性 runtime adapter 才发布 HITL Signal。

Founder Inbox 是正式投递权威。飞书、邮件、浏览器提醒只能成为已接纳 Signal 的 secondary transport，不得先于
Inbox 发送，也不得成为另一份正文或解决状态权威。Information Outbox 负责组织向外部对象投递，边界不同，继续
独立存在。

### 4. V2 明确延期

以下内容另开决策，不进入 V1：FounderSignalCandidate、Resident Hermes/幕僚长代办与升级、订阅、屏蔽、排序
Policy、摘要节奏、通用远程 Producer HTTP、Agent 可发现的通信 Role，以及模型自由文本直投。V1 的 typed internal
machine command 只解决已知隔离进程，不开放任意 Signal 上传能力。

## 后果

- 好：可靠到达与源事实所有权分离；相同源事件可安全重试；Cockpit GET 不再负责发现自动执行事件。
- 代价：每种新 Signal 都要改代码、补合同和测试；V1 会保守地少报，而不会自动发现所有“重要”事项。
- 迁移：逐类建立合同、切读并删除旧生成器；生产发布可用 Strangler/影子对比，
  但最终代码禁止保留永久双轨或迁移 Policy。
- 当前目标与完整迁移顺序见
  [`founder-communication-bus-v1-detailed-design.md`](../briefs/founder-communication-bus-v1-detailed-design.md) 与
  [`founder-communication-bus-v1-implementation-plan.md`](../briefs/founder-communication-bus-v1-implementation-plan.md)。
