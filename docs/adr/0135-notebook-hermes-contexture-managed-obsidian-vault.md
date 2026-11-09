---
id: "0135"
title: "Notebook Hermes 经 Contexture 深层选择管理 Obsidian Vault"
status: superseded
date: 2026-09-07
decision: "Notebook 终态只保留 notebook Authority 与 team/notebook-editor Profile；专属 API-only Hermes 仅经 OC MCP 管理 Vault，token claim 与 Contexture-Select 共同限制深层 surface；Cockpit Next 提供笔记速览和笔记管理两个三级页签；Git 每 15 分钟双向同步。"
why: "Obsidian 已覆盖人的原生编辑体验，而 Cockpit 需要的是可远程复用、可审计且不绕过 OC Authority 的 Agent 管理链。旧 gardener、synthesizer 与 notebook-manager 的目标已被统一 editor Profile 和现有功能覆盖，继续保留只会制造重复身份与定时副作用。"
design_refs: [modules, cockpit, mcp]
deciders: [founder, architect]
tags: [notebook, obsidian, hermes, contexture, cockpit, mcp]
project: "one-creator"
depends_on: ["0062", "0090", "0119"]
related_to: ["0082", "0126"]
supersedes: ["0090"]
superseded_by: "0151"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0151](0151-notebook-exits-oc-core.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# Notebook Hermes 经 Contexture 深层选择管理 Obsidian Vault

## 决策

Notebook 的终态只保留两个 live Role：一级 Authority `notebook` 与 Team Profile
`team/notebook-editor`。专属、持久、API-only 的 Notebook Hermes 使用 Contexture 0.13
的 `Contexture-Select: notebook,team/notebook-editor`，因此可以只加载深层 Profile，
不必披露整个 Team。

该选择不只写在客户端配置里。Notebook Hand 的已验证 token claims 必须带
`contexture_select: [notebook, team/notebook-editor]`；OC App 将其作为 server-side
surface ceiling，与请求 header 取交集。因而远端 Agent 即使扩大 header，也无法看到
其他 Role。

Notebook Hermes 不挂载 `/notebook`，也不接另一套 Obsidian MCP。它只持有 `oc-app`
toolset，通过四个 Contexture gateway tools 调用 Notebook Authority 的 list/search/read、
capture/create/edit/move/delete。这样 Cockpit 与未来远端 Agent 复用同一条授权和校验链。

Cockpit Next 的「知识 → 笔记」增加两个平级三级页签，顺序为「笔记速览」在前、
「笔记管理」在后；管理页使用 F8 会话面，速览页保留现有按需只读原文。默认进入
笔记速览，且 URL 显式保留 `notebook=source`；Obsidian 仍是人的主力直接编辑器。

## 数据与同步边界

每次 MCP 写操作只修改 OC host 的本地 Vault，不即时提交 Git。Notebook Module 拥有
双向 Git 同步脚本；Operations 只在 host 注册每 15 分钟一次的 cron。冲突时同步脚本
abort，不覆盖 Mac 或 OC 任一侧内容。删除是移动到 Vault `.trash` 的可恢复软删除。

## 清理

`notebook-manager` Project tombstone、旧按时运行的 `notebook-gardener` /
`notebook-synthesizer` Profiles、专属 synthesis Skill 与 cron 记录全部删除。体检、综合、
建链和整理仍可由 `notebook-editor` 在用户发起的对话中按需完成，不再作为独立身份或
无人值守目标存在。

## 结果

- Profile 的深层可选择性由框架保证，实例声明无需复制 Role。
- Vault 的唯一程序化写边界是 OC App；Hermes Home 只保存会话与实例状态。
- 原文展示与 Agent 管理互补，不把浏览页演化成第二个 Obsidian。
