---
id: "0145"
title: "空间由三棵真实树与两个工作视图组成"
status: accepted
date: 2026-10-21
decision: "空间只维护 Project/Resource、Team/Role、Notebook 三棵真实树；Work 复用 Project 树，Architecture 只组合现有事实；Skill、Tool、MCP 是 Role 成员，Memory 是 Project Resource，不再建立平行目录或顶层资源模型。"
why: "Project Tree 收敛已经删除 Area、Goal、Memory 的重复 owner model，但 Cockpit 仍以项目 Tab、全局工作筛选、Team 图和 Notebook 双入口表达同一批事实，Team 后端也同时暴露 roster、resources 与 role-map 三套投影。继续保留这些展示边界会让用户仍然感受到旧概念，并让前后端长期承担重复查询、拼装与引用。"
design_refs: [system, application, capabilities, composition, context, modules, governance, knowledge, portfolio, cockpit, http, mcp-role-map, authorities, storage, e2e]
deciders: [founder, architect]
tags: [space, project, resource, work, team, role, notebook, architecture, simplification]
project: "one-creator"
depends_on: ["0144"]
related_to: ["0118", "0124", "0135", "0138", "0141", "0144"]
---

# 0145. 空间由三棵真实树与两个工作视图组成

> **部分被取代**：「Work 不拥有目录、只是 Project 树的视图」与「空间」作为导航入口，已由
> [ADR 0156](0156-work-is-a-first-class-concept.md) 取代；其余条目继续有效。

> **一句话（Y-statement）**：在 Project 内容已经收敛但产品仍维护多套入口和投影的情况下，我们决定让空间只呈现
> Project/Resource、Team/Role、Notebook 三棵真实树，并让 Work 与 Architecture 成为复用这些事实的视图，以获得稳定、
> 朴素、可编辑的目录体验；接受一次前端工作面重构和 Team API 收口，拒绝建立万能 Node、第二棵 Work 树或全局
> TeamResource 目录。

## 决策

```text
Space
├── Project tree       Project container + Resource descendants
├── Work lens          same Project tree + Task lifecycle
├── Team tree          Team container + Role descendants
├── Notebook tree      external Markdown/Git authority
└── Architecture lens  read-only composition of Project/Role/Agent/Task/runtime
```

1. Project 与 Resource 使用一个目录浏览器，但保持不同写入语义；不创建通用持久化 `Node`。
2. Work 不拥有目录。它复用 Project 树、当前 Project 和展开状态，Task 继续由 Work 模块拥有。
3. Team 的唯一树节点是 Role。Skill、Tool、MCP、Plugin、Connector 是 Role 内成员；UI 可使用虚拟分组，但不得持久化为目录。
4. Team 是产品容器，不在公开模型中伪装成普通 Role；Contexture 内部的 `Team(Role)` 可作为实现细节保留。
5. Role 的位置 path 与长期身份必须分开；结构移动开放前，Task assignment 必须能保存稳定 Role identity。
6. Notebook 保留 `notebook://`、Obsidian/Git 和独立 Authority，但移动到空间导航并只保留一个入口；Agent 管理成为上下文动作。
7. Architecture 无写模型和数据库，只读取上述树及 Agent/Task/runtime 状态。
8. Project Type 必须解析到 Team Role 并参与类型相关操作；Tag 只筛选和描述。Type 解析不自动运行 Skill、定时任务或隐式写入。

## 后果

- 好：用户学习一套目录交互；Project 与 Work 切换不丢失位置；Memory 功能保留但不再成为另一个世界。
- 好：Team UI 与 Contexture 的真实 Role 树一致，删除 roster/resource/role-map 在浏览器中的重复拼装。
- 好：Skill 与 Tool 仍保留不同执行语义，但不升级成产品顶层对象。
- 代价：Project、Work、Team、Notebook 必须共享一套经过无障碍和移动端验证的目录组件。
- 代价：Role 可移动编辑需要稳定身份迁移，不能仅依赖当前 path 字符串。
- 风险：若只统一外观而保留多份事实源，会得到更难排查的伪统一；API 和 read model 收口是发布 Gate。
- 风险：若把 Project Resource、Task、Notebook 物理塞进同一表，会破坏各自的生命周期、恢复和存储优势；本决策明确禁止。

详细设计与执行 Gate 见
[`../briefs/space-directory-convergence-detailed-design.md`](../briefs/space-directory-convergence-detailed-design.md) 和
[`../briefs/space-directory-convergence-implementation-plan.md`](../briefs/space-directory-convergence-implementation-plan.md)。
