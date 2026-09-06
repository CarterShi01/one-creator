---
doc: design
title: "系统治理模块：Infra、Operations、Schedule、Distribution"
status: current
summary: "系统治理模块分别管理物理底座、内部运营投影、定时委托和交付能力；运行态归 Omnigent。"
canon_ref: modules
last_reconciled: "2026-08-29"
owns: [infra, schedule, distribution-module]
---

# 系统治理模块

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Capability](../glossary.md#capability)、[Deployed Unit](../glossary.md#deployed-unit)、[Runtime Provider](../glossary.md#runtime-provider)、[Adapter](../glossary.md#adapter)、[Application](../glossary.md#application)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、[Host](../glossary.md#host)。

## 1. Infra 与 Operations

Infra 只向 Capability 面公开稳定 Machine 声明与 assurance；Agent、Host、Harness、Session 的实时状态
统一由 Omnigent 提供。Operations 聚合跨域 Deployed Unit、`owner_ref`、健康
回执和声明缺口，但只作为内部投影与诊断数据，不是同名 Contexture Role。三者都不能替代 Project、
Card、Runtime Provider 或 lease authority。

## 2. Schedule

Schedule 拥有 OC 对定时计划的命名、归属、暂停/恢复和运行查询合同，并通过 Provider adapter 委托
Hermes cron。Provider 的原生 schedule id 是外部引用，不成为 OC 客户端合同。run-now 直接调用同一
ScheduleProvider，保持手动与定时运行的状态语义一致。该 Adapter 经内网 Schedule HTTP 合同进入
独立的 `cron-hermes` 实例；实例自己持有 ticker、Session 与输出。OC App 不读取 Provider Home，也不导入 Hermes 私有 runtime。

## 3. Distribution

Distribution Module 提供 release catalog、launcher manifest、artifact、bundle 与 receipt 查询。它调用
仓根 Distribution 实现目标安装计划，并把安装审计写入 Audit。它只交付能力入口，不拥有 Team Profile
或业务 Tool 正文。

## 4. Architecture 披露

Architecture 使用独立的只披露 Contexture Application，从显式 source contract 编译系统与业务两棵 Role
树。它不读取运行 Index 或 live health，也没有业务 Binding；全景结构不能反向获得运维或业务写权。

## 5. 不混合的原因

Omnigent 的“运行态”、Infra 的“物理底座”、Operations 的“部署与运维证据”、Schedule 的“何时触发”
和 Distribution 的“怎样装入”有不同 authority，不能因运营视图需求合并事实所有权。

代码锚点：`hands/providers/omnigent/provider.py:1`、`substrate/machines/application/service.py:8`、
`oc_app/modules/schedule/application/service.py:16`、
`oc_app/modules/operations/application/service.py:1`、`oc_app/modules/distribution/application/service.py:9`。
