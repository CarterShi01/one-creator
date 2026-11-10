---
doc: design
title: "系统治理模块：Infra、Operations、Distribution"
status: current
summary: "系统治理模块分别管理物理底座、内部运营投影和交付能力；OC 没有日程功能，Agent 的定时任务只被记录。"
canon_ref: modules
last_reconciled: "2026-11-10"
owns: [infra, distribution-module]
---

# 系统治理模块

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Capability](../glossary.md#capability)、[Deployed Unit](../glossary.md#deployed-unit)、[Runtime Provider](../glossary.md#runtime-provider)、[Adapter](../glossary.md#adapter)、[Application](../glossary.md#application)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)。

## 1. Infra 与 Operations

Infra 只向 Capability 面公开稳定 Machine 声明与 assurance；Agent 的可达性由 Work 按领任务调用记录，
OC 不跟踪 Agent 的进程或会话。Operations 聚合跨域 Deployed Unit、`owner_ref`、健康
回执和声明缺口，但只作为内部投影与诊断数据，不是同名 Contexture Role。三者都不能替代 Project、
Card、Runtime Provider 或 lease authority。

## 2. 定时任务不属于 OC

OC 不创建、修改、暂停、恢复或立即运行任何定时任务，也没有 `/v1/schedule/*` 接口。Agent 自己的定时任务、
触发器与钩子由 Agent 运行；Agent 经 Resident 的上报工具
上报定义和每次运行，OC 只保存这些记录供人查看。领任务用的心跳也是 Agent 自己的定时任务，见
[工作系统](work.md#派发提醒与唤醒)。

## 3. Distribution

Distribution Module 提供 release catalog、launcher manifest、artifact、bundle 与 receipt 查询。它调用
仓根 Distribution 实现目标安装计划，并把安装审计写入 Audit。它只交付能力入口，不拥有 Team Profile
或业务 Tool 正文。

## 4. Architecture 披露

Architecture 使用独立的只披露 Contexture Application，从显式 source contract 编译系统与业务两棵 Role
树。它不读取运行 Index 或 live health，也没有业务 Binding；全景结构不能反向获得运维或业务写权。

## 5. 不混合的原因

Infra 的“物理底座”、Operations 的“部署与运维证据”和 Distribution 的“怎样装入”有不同 authority，不能因运营视图需求合并事实所有权。

代码锚点：`substrate/machines/application/service.py:8`、
`oc_app/modules/operations/application/service.py:1`、`oc_app/modules/distribution/application/service.py:9`。
