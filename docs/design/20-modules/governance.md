---
doc: design
title: "系统治理模块：Activity、Infra、Operations、Schedule、Distribution、Architecture"
status: current
summary: "系统治理模块分别管理运行观测、物理底座、跨域运营事实、定时委托、交付能力和实时责任图。"
canon_ref: modules
last_reconciled: "2026-08-29"
owns: [activity, infra, schedule, distribution-module, architecture]
---

# 系统治理模块

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Deployed Unit](../glossary.md#deployed-unit)、[Runtime Provider](../glossary.md#runtime-provider)、[Adapter](../glossary.md#adapter)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)。

## 1. Activity、Infra 与 Operations

Infra 只拥有稳定 Machine 声明以及共享 host substrate/connectivity 责任；Activity 保存 AgentNode
heartbeat、session inventory、dismissal，并派生是否可调度。Operations 聚合跨域 Deployed Unit、
`owner_ref`、健康回执和声明缺口。部署记录只是各 Role 的 Tool 数据，不成为第四种 Contexture 节点；
三者都不能替代 Project、Card、Runtime Provider 或 lease authority。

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

Architecture 直接读取当前请求所处的 Contexture compiled graph，只公开 `search` 与 `inspect`。
`search` 在 Role/Skill/Tool 中找责任，`inspect` 返回精确 ref 的 parent、members、uses 和 dependents。
它不是另一套 ontology，也没有需要同步的 system-model 文件；应用重新编译后，查询自然反映新图。

## 5. 不混合的原因

Activity 的“运行观测”、Infra 的“物理底座”、Operations 的“部署与运维证据”、Schedule 的“何时触发”、
Distribution 的“怎样装入”、Architecture 的“怎样定位责任”有不同 authority。它们共享同一 Role/Skill/Tool
表达和 Disclosure，但不因此合并事实所有权。

代码锚点：`oc_app/modules/activity/application/service.py:10`、
`oc_app/modules/infra/application/service.py:8`、`oc_app/modules/schedule/application/service.py:16`、
`oc_app/modules/operations/application/service.py:1`、`oc_app/modules/distribution/application/service.py:9`、
`oc_app/modules/architecture/application/service.py:1`。
