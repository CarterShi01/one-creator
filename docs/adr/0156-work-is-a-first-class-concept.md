---
id: "0156"
title: "Work 是一级概念：任务可以不属于项目，导航拆掉「空间」"
status: accepted
date: 2026-11-10
decision: "Work 从 Project 中拆出，成为与项目、团队并列的一级概念：任务的项目归属改为可选，任务引用统一为 work://task/{id}，任务上下文文件移到空间根下的 work/。顶层导航改为 消息 · Agent · 项目 · 团队 · 工作 · 系统：拆掉「空间」，外部 Agent 并入 Agent，任务派发移到工作，文件与架构进入系统。取代 ADR 0145 中「Work 不拥有目录、只是 Project 树的视图」与「空间」作为导航入口的部分。"
why: "把 Work 并入 Project 是一个错误决定：很多工作天然跨项目或尚未归属项目，强制挂在某个项目下会让用户先造一个项目再干活；Task 的数据一直由 Work 模块拥有，从未真正并入 Project，合在一起只增加了导航层级和项目页的负担。「空间」作为导航入口把三个用户每天直接面对的概念藏到第二层，而外部 Agent 与 Agent 是同一件事。"
deciders: [founder, architect]
tags: [work, task, project, navigation, frontend]
project: "one-creator"
depends_on: ["0145"]
related_to: ["0144", "0154", "0157"]
design_refs: []
supersedes: null
superseded_by: null
---

# 0156. Work 是一级概念：任务可以不属于项目，导航拆掉「空间」

## 决策

1. 任务的 `project` 可空。无项目任务按租户范围授权；有项目任务仍按项目授权。
2. 任务引用统一为 `work://task/{id}`，任务上下文为 `work://task/{id}/context`，物理位置
   `content/work/{id}/context`。现有任务是测试数据，clean-cut，不做兼容读取；表结构迁移保留行。
3. 顶层导航：`消息 · Agent · 项目 · 团队 · 工作 · 系统`。外部 Agent 成为 Agent 的子项；
   任务派发归工作；文件、架构是系统的子项。旧链接跳转到新位置。
4. ADR 0145 的其余部分（Project/Resource 一套目录、Team 的唯一树节点是 Role、Architecture 只读组合）继续有效。

## 后果

- 好：用户可以先记下工作再决定归属；导航少一层，项目页只管项目内容。
- 代价：Work 的存储、租约、消息、MCP 工具与指令文本都要改为项目可选，并重新固定指令审阅哈希。
- 详细设计与步骤见 [空间文件夹、Work 一级化与导航重组](../briefs/space-folder-work-and-navigation-design-and-plan.md)。
