---
doc: design
title: "方向与项目组合：Goal、Project、Intent 与 Adoption"
status: current
summary: "Goal 给出方向，Project 划定工作线，Intent 保存规范图，Adoption 负责受控采纳；四者通过 ref 关联。"
canon_ref: modules
last_reconciled: "2026-08-30"
owns: [goal, project, project-intent, project-adoption]
---

# 方向与项目组合

术语索引：[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Object DB](../glossary.md#object-db)。

## 1. Goal

Goal Module 拥有 Area、Goal 与 Focus。Area 是持续维护的注意力领域，包含预算和健康标准；Goal 是有
终点的结果；Focus 是当前主线与明确不做清单。Domain 强制 Goal 归属 Area、状态闭集、revision/CAS
和预算形状，Object DB 保存运行权威。

## 2. Project

Project 是持续工作线，拥有名称、归属 Area/Goal、成员、可见性、组件和上下文配置。它不拥有 Goal
本身，也不拥有本期工作完成事实。写操作先由 Project Application 校验 actor，再通过 Goal API 校验
跨模块 ref，最后以 revision 防并发覆盖。

## 3. Project Intent

Project Intent 是 Project 内部的规范图。节点表达原则、约束、目标形态等项目内部语义，有类型边表达
支撑、冲突和从属。`dream` 与 `ask-context` 只生成建议，不直接写权威；写命令要求 revision 并重新
执行图校验。

## 4. 关系

Project Adoption 是采纳 Intent 建议的显式 saga。它分离预览、分阶段应用、回执和最终提交；失败可恢复，
但不会让建议生成路径直接获得 Project、Goal 或 Memory 的写权。

```text
Area ──contains──► Goal
  └──────────────► Project ──contains──► Kanboard Task
                         └──scopes──► Project Intent graph
```

Goal 回答“为什么”，Project 回答“在哪条持续工作线”，Project Intent 回答“这条工作线内部什么应该
成立”。三者均为 owner Module，不能用一张“项目大表”合并状态机。

代码锚点：`oc_app/modules/goal/domain/entities.py:1`、
`oc_app/modules/project/domain/entities.py:1`、`oc_app/modules/project/application/service.py:22`、
`oc_app/modules/project_intent/domain/graph.py:1`、`oc_app/modules/project_intent/application/service.py:17`、
`oc_app/modules/project_adoption/application/service.py:1`。
