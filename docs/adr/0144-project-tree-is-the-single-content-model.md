---
id: "0144"
title: "Project Tree 成为唯一内容模型"
status: accepted
date: 2026-10-20
decision: "以带 parent、types 与 tags 的 Project 树统一 Area、Goal、Knowledge 与长期 Memory；Project 内的页面和文件统称 Resource；行为型差异由 types[] 强制解析 Team Role，普通 tags[] 只分类；Agent 与 Team 保持独立，Notebook 本轮不迁移。"
why: "Area、Goal、Project、Knowledge 与 Memory 当前分别拥有模型、入口、导航和上下文树，但它们实际都在表达可嵌套、可归属、可长期积累内容的工作容器；独立类型造成多套生命周期、投影与界面，且 Goal 的期限和成功判据、Memory 的检索和追加能力都可以由普通 Project 内容承载，不需要独立 owner model。"
design_refs: [system, application, capabilities, composition, context, modules, governance, knowledge, portfolio, project-workspace-lifecycle, cockpit, http, mcp-role-map, authorities, storage, e2e]
deciders: [founder, architect]
tags: [project, resource, tags, hierarchy, simplification, memory, goal, area, team]
project: "one-creator"
related_to: ["0073", "0076", "0098", "0100", "0101", "0103", "0109", "0136", "0141", "0143", "0146"]
---

# 0144. Project Tree 成为唯一内容模型

> **一句话（Y-statement）**：在 Area、Goal、Project、Knowledge 与 Memory 已经形成多套相似的
> 容器、内容树、接口和界面的情况下，我们决定只保留一套 `Project(parent, types, tags) → Resource` 内容模型，
> 让行为差异成为 Team Role 支持的 Type、内容差异成为 Resource，而不是新对象类型，以显著降低系统概念和实现负担；接受一次全仓库数据迁移、接口切换
> 与导航重做的成本，拒绝继续为每种内容语义建立独立 Module、状态机和前端。

## 1. 最终概念

系统业务词汇收敛为：

```text
Project ── contains ──► Resource
   │
   ├── parent ──► Project
   ├── types[] ──► required Team Roles
   └── tags[]

Team ── contains ──► Team Resource（其中 tag/kind 可为 skill、policy）
  └── Agent（独立身份与运行主体）
```

- **Project**：唯一可嵌套的工作与内容容器。
- **Resource**：Project 内的页面、文件或外部引用；不是另一套与 Project 并列的目录。
- **Type**：Project 必须遵守的行为契约，如 `goal`、`area`；解析到 Team 中同名 Role。
- **Tag**：无行为的用途、关系和筛选描述，如 `focus`、`memory`、`knowledge`、`goal:<slug>`。
- **Team / Agent**：保持独立。Team 是组织和能力集合，Agent 是可识别的执行主体。
- **Team Resource**：Team 内的能力材料；Skill、Policy 不再升级为顶层业务对象。

不存在独立的 Scope 或 Relation 模型。Project 的父链就是内容范围；必须存在的业务关联继续使用拥有者
模块里的直接字段，展示性分类使用 tag，不建立通用关系图。

## 2. Area、Goal、Knowledge、Memory 的落点

| 旧概念 | 新表达 | 保留的信息/能力 |
|---|---|---|
| Area | `types: [area]` 的 Project | `team/area` 定义方法；why、standard、budget、objects 写入普通 Resource；子层级由 parent 表达 |
| Goal | `types: [goal]` 的 Project | `team/goal` 定义方法；why、horizon、success 写入普通 Resource；完成/放弃使用通用生命周期与历史标签 |
| Project | 普通 Project | 身份、父级、标签、状态、Workspace、Task、Intent 与文档能力 |
| Knowledge | Project Resource 或 `knowledge` tag | 六类文档、提升审核、检索与引用 |
| Long-term Memory | Project Resource 或 `memory` tag | list/search/read/append/ADR ingest 全部保留 |
| Task Memory | Work/Task 的 Project Resource 分支 | Task Context、信任状态、DAG 记录全部保留 |

Type 是强制 Role 解析，不是自动执行触发器。Project 写入前必须解析全部 Type Role，Agent 必须打开其方法；添加 Type 本身不运行 Skill、调度任务或产生隐式写入。Tag 仍只保存和查询。

## 3. Project 与 Resource 的界面

Project 和 Resource 在前端呈现为一套嵌套目录/笔记体验：左侧是 Project 树与内容树，右侧是选中对象的页面。
`goal`、`area` 只改变 Type Role 与内容，`memory` 等 Tag 只改变筛选；它们都不切换成专有页面框架。

Space 的稳定入口为：

```text
Project · Team · Work · Architecture
```

Notebook 本轮保留原入口、Obsidian Authority、Notebook Hermes 与主动阅读/思考工作流，不做数据搬迁。
它未来可以作为挂载型 Project 讨论，但不能在本次改造中被伪装为已迁移。

## 4. 数据与兼容纪律

1. 先生成可审阅迁移计划，记录源数量、目标数量、冲突、规范化结果和 digest。
2. Area 先成为 Project；Goal 成为 Area 的子 Project；原 Project 的 `area` 变成 `parent`。
3. 原 Project 的 category、division 和多 Goal 归属规范化为 tags，不能静默丢弃。
4. Goal/Area 的结构化正文和 Goal Context 复制到目标 Project Resource；源保持只读直到逐项 digest 对账。
5. Project Memory 的物理正文不重写，只由 Project Resource 路由接管；Task Context 保持原路径和权限。
6. 全局 Memory 迁入明确的受权 Project 后才移除旧入口。
7. 冲突一律 fail closed：同 slug 不同语义、父链循环、未知父级、非法 tag、正文不一致都阻断 apply。
8. 切换期间可以有有界只读兼容路由；不得长期双写，也不得让旧模型继续成为写入权威。

## 5. 后果

- 好：一个内容容器、一个层级模型、一套资源树、一套前端阅读方式，删除 Goal/Area/Memory 的重复投影与导航。
- 好：Goal 的约束仍然清晰可写，但不再迫使所有 Project 承担 Goal 专用 schema。
- 好：Project Type→Team Role 提供可扩展的强制行为组合，同时不引入自动执行和多写者。
- 好：Memory 功能保留，但“记忆中心”不再成为与 Project 平行的世界。
- 代价：旧 Area/Goal 的专用字段改由 Type Role、Skill、模板和 Project owner 校验共同保证质量。
- 代价：迁移必须同时处理 Object DB、OpenViking、Contexture Role、HTTP、Panel 合成、Cockpit 导航与 E2E。
- 风险：若只删导航而没有迁移数据，会形成隐形功能损失；因此迁移对账与兼容期是发布 Gate。

详细设计与完成 Gate 见
[`../briefs/project-tree-core-model-detailed-design.md`](../briefs/project-tree-core-model-detailed-design.md) 和
[`../briefs/project-tree-core-model-implementation-plan.md`](../briefs/project-tree-core-model-implementation-plan.md)。
