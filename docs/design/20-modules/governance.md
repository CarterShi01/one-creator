---
doc: design
title: "系统治理模块：Activity、Infra、Schedule、Distribution、Architecture"
status: current
summary: "五个治理模块分别管理现场观测、期望声明、定时委托、交付能力和只读系统图，互不冒充业务或外部权威。"
canon_ref: modules
last_reconciled: "2026-08-27"
owns: [activity, infra, schedule, distribution-module, architecture]
---

# 系统治理模块

术语索引：[Contexture](../glossary.md#contexture)、[Adapter](../glossary.md#adapter)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)。

## 1. Activity 与 Infra

Infra 从仓内 YAML 装载 Machine、Component、HandSeat、Expectation、Procedure，形成期望状态图；
Activity 保存 AgentNode heartbeat、session inventory、dismissal，并按 TTL、health、capacity 派生当前
是否可调度。一个是声明，一个是观测，两者都不能替代 Project、Card 或 lease authority。

## 2. Schedule

Schedule 拥有 OC 对定时计划的命名、归属、暂停/恢复和运行查询合同，并通过 Provider adapter 委托
Hermes cron。Provider 的原生 schedule id 是外部引用，不成为 OC 客户端合同。run-now 通过 Agent Run
执行，保持手动与定时运行的状态语义一致。该 Adapter 经内网 `hermes-schedule` HTTP 合同进入
Resident Provider；OC App 不读取 Provider Home，也不导入 Hermes 私有 runtime。

## 3. Distribution

Distribution Module 提供 release catalog、launcher manifest、artifact、bundle 与 receipt 查询。它调用
仓根 Distribution 实现目标安装计划，并把安装审计写入 Audit。它只交付能力入口，不拥有 Team Profile
或业务 Tool 正文。

## 4. Architecture

Architecture 读取生成的系统模型，只公开 `map`、`locate`、`impact` 三个查询。模型 join 轴声明、
Contexture capability manifest、Cockpit 语义目录和设计文档 frontmatter；Architecture 不允许凭空新增
业务事实，每个非 axis 节点必须回指受版本控制的声明源。

## 5. 不混合的原因

Activity 的“看到”、Infra 的“应该”、Schedule 的“何时触发”、Distribution 的“怎样装入”、Architecture
的“怎样定位影响”有不同状态机和故障模式。将它们合成 admin 模块会失去各自 authority 和可测试边界。

代码锚点：`oc_app/modules/activity/application/service.py:10`、
`oc_app/modules/infra/application/service.py:8`、`oc_app/modules/schedule/application/service.py:16`、
`oc_app/modules/distribution/application/service.py:9`、`oc_app/modules/architecture/application/service.py:1`。
