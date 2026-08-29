---
id: "0123"
title: "暂停 Architecture/Brain，撤销由源码与部署目录派生的系统 Role"
status: superseded
date: 2026-08-29
decision: "在产品架构抽象稳定前，从 OC App 编译根移除 Architecture Role、search/inspect Tool 与 /brain Prompt，并删除 Hermes、Distribution、External、Storage、Runner、Cockpit、Operations 等由顶层源码来源或部署目录直接派生的 Role。保留现有业务 owner Module、Runtime Role、Omnigent/Prefect/Kanboard/Hermes 的 authority 边界，以及 Operations 内部部署投影；这些物理事实不再被强制投射成产品 Capability。"
why: "上一轮为了建立运营全景，把目录拓扑和部署方式扩大成同名系统责任，导致第三方来源、执行现场、产品 owner 与运行位置混在一个 Role 树中。Architecture 又依赖这棵尚未稳定的树，于是全景视图反过来固化错误抽象。先撤销该投影并暂停视图，可以降低当前语义噪声，同时避免在本轮仓促发明替代架构。"
design_refs: [application, modules, operations, verification]
deciders: [founder, architect]
tags: [architecture, brain, rollback, contexture, role, operations, provider-boundary]
project: "one-creator"
supersedes: ["0102"]
superseded_by: "0124"
depends_on: ["0122"]
related_to: ["0119", "0120"]
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0124](0124-independent-architecture-disclosure-and-brain.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0123. 暂停 Architecture/Brain，撤销目录派生的系统 Role

> **一句话（Y-statement）**：在全景视图开始固化尚未稳定的架构抽象时，我们决定先让
> **Architecture/Brain 失效，并撤销目录到 Role 的自动投影**，以恢复产品责任与物理实现之间的边界，
> 接受暂时没有系统全景查询入口的代价。

## 1. 本轮回退什么

- OC App 不再编译 `architecture`，不发布 `architecture/search`、`architecture/inspect`，不注册 `/brain`。
- `hermes`、`distribution`、`external`、`storage`、`runner`、`cockpit`、`operations` 不再是顶层 Role。
- Infra 公开面暂收敛为 Machine 声明和 assurance，不把 substrate/connectivity 部署分组伪装成产品责任。
- Activity、Team 不再通过通用 system-status Tool 披露部署目录中的现场状态。
- 发布 manifest、wire baseline、E2E 与设计文档同步删除这些入口，并以负向测试防止回流。

## 2. 本轮不回退什么

- Goal、Project、WorkItem、Team、Schedule、Conversation、Runtime 等已有产品能力继续工作。
- ADR 0122 的 Runtime Role 与 Omnigent authority 边界保留；本轮不重新讨论 Session 编排模型。
- Prefect 继续拥有 durable flow，Kanboard 继续拥有 Card/DAG，Resident Hermes 继续拥有 Home、cron、IM 与实时响应。
- Operations Module 的部署声明和诊断投影暂保留为内部数据；`owner_ref` 只视为待校准的归属提示，不证明
  对应 Contexture Role 必须存在。

## 3. 为什么不做代码级 revert

直接回退引入系统 Role 的提交会同时复活更早的六轴静态 Architecture 模型，而它同样建立在尚未稳定的
抽象上。本决策采用语义回退：只移除错误的活动接口，保留已经独立成立的业务能力与 provider 边界。

## 4. 重新建设的门槛

Architecture 重新进入产品前，至少要先回答并形成独立 ADR：

1. 产品责任 owner、owner Module、Runtime Provider、Deployed Unit 分别是什么，如何关联但不互相替代；
2. Brain 是运营视图、架构诊断方法还是 Agent 角色，是否真的需要产品入口；
3. 全景事实从哪些权威接口投影，怎样证明它没有成为第二份真相源；
4. 普通用户面只披露稳定责任，深入诊断时才暴露具体 provider 的渐进披露规则。

在这些问题解决前，不允许通过恢复旧文件、静态清单或目录扫描绕过暂停决定。
