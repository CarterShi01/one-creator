---
id: "0115"
title: "Context 降为 Domain Protocol，结构化业务对象统一进入中心 Object DB"
status: accepted
date: 2026-08-14
decision: "Context 不再是独立一级公民，而是 Citizen/Manager 旁的第三元协议；Goal、Project、WorkItem 持 required ContextConfig 并统一进入中心 Object DB，ContextPack 经既有 MCP Resource 和显式 Session boundary 暴露。"
why: "独立 Context 会复制宿主 ID、生命周期和写面，并把 Memory、Desk、Notebook、Project 文档等不同 authority 混成母域。宿主内 required 配置保留实例差异，类型级 guide/instructions 留在代码，一个 compiler 同时服务 Resource access 与 Session injection，能把 harness 保持为薄 glue。"
design_refs: ["context-interface"]
deciders: [founder]
tags: [context, domain, sqlite, mcp]
---

# 0115. Context 降为 Domain Protocol，结构化业务对象统一进入中心 Object DB

> **一句话(Y-statement)**:在 Context 既像业务对象又像协议、Goal/Project/WorkItem authority 分散的情况下，
> 面对重复身份、双生命周期、模糊 owner 和过重 harness，我们决定将 Context 收成 Domain Protocol，
> 让宿主持有 required ContextConfig，并把结构化对象统一进中心 Object DB；放弃独立 Context 公民、
> Context ID、通用 CRUD 和按 principal 复制业务 truth，以达成一份对象真相和一条可反射的 Agent 上下文链，
> 接受 Goal/Project authority cutover 与旧 WorkItem fresh cut 的迁移成本。

## 为什么 / 取舍

- `Citizen` 已统一对象数据，`Manager` 已统一对象操作；Context 应补齐“围绕对象工作时去哪查、写去哪、
  怎样协作和遵守什么”的第三协议，而不是再建一个业务母域。
- `ContextConfig` 与宿主同事务、同 revision，只保存实例差异；类型级规则留在代码，正文留在各自 authority。
- 中心 Object DB 让共享 Project 只有一份 truth；owner、membership、visibility 和认证上下文负责逻辑隔离。
- 有稳定地址的 ContextPack 使用宿主 scheme 的 MCP Resource；Runner、Command、Gateway 显式把同一
  compiler 的结果注入 Session。Reflection 负责 access/discovery，不冒充 injection。
- Goal/Project 长期数据导入后切 authority；旧 WorkItem 可按审计清单 fresh cut，不保留永久双轨。

## 后果

- 好：Context 无独立 ID 和生命周期；Object DB、ContextConfig、ContextPack 的边界可机器验证。
- 好：Project 文档、Work Unit、Memory、Desk、Notebook、Session 继续使用各自正确介质。
- 代价：必须补中心 DB 的 tenancy、backup、doctor、restore drill，并迁移三个 Session boundary。
- 风险：authority cutover 与旧 WorkItem 删除不可逆，必须在构造式测试、shadow compare 和人工确认后执行。
- 改动设计章节：`context-interface`。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
