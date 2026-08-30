---
id: "0127"
title: "退役 Cockpit Semantic Catalog，系统上下文归双 MCP Role 图谱与实时 Authority"
status: accepted
date: 2026-08-30
decision: "删除 Cockpit 本地 Semantic Catalog、检索/prompt 投影及其发布和验证链；静态系统结构只由双 MCP Role 图谱披露，动态业务上下文由 Agent Relay 按 principal scope 从 owner Module 读取。"
why: "Semantic Catalog 原本为 Panel 本地 Function Calling Bot 提供有界概念上下文；该编排器退役后，Catalog 只剩自检、健康检查和镜像复制，并与新 Role 图谱重复维护系统描述。保留它会形成滞后的第三份系统模型和无实际消费者的权限投影。"
design_refs: [cockpit]
deciders: [founder, architect]
tags: [cockpit, semantic-catalog, contexture, role-map, simplification]
related_to: ["0078", "0079", "0091", "0124"]
---

# ADR 0127 · 退役 Cockpit Semantic Catalog

## 为什么 / 取舍

本地 Catalog 的成立条件是 Panel 自己运行模型、需要在 6000 bytes 内检索概念卡。当前 Cockpit 的 Agent
入口只做中继，系统结构又已有 Runtime/Architecture 两个 MCP 的完整 Role 图谱。继续保留 JSON 卡、受众
投影、关键词检索和 prompt compiler，只会复制 current design 与代码契约，且不能提供实时业务事实。

因此静态结构和动态上下文明确分流：Role 图谱回答“系统有什么、边界在哪里”，owner Module 经 Agent
Relay 回答“当前对象和事实是什么”。ActionFlow 的域与受众类型归回自身契约，L0 registry 只保留出口
权限校验需要的 `id + effect`。

## 后果

- Panel 镜像、健康接口、发布 smoke 和 CI 不再承载 Semantic Catalog。
- 删除静态卡、检索器、prompt bundle、受众投影与人读 handbook。
- ActionFlow 运行档改用 `deterministic | agent`，Conversation 不再保存无行为含义的 provider runtime。
- 历史 ADR 0078/0079 继续留档，但不代表现行系统。
