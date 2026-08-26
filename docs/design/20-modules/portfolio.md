---
doc: design
title: "方向与项目组合：Goal、Project、Project Intent"
status: current
summary: "Goal 给出持续领域与有终点目标，Project 划定持续工作线，Project Intent 保存项目内部规范图；三者通过 ref 关联而不互相吞并。"
canon_ref: modules
last_reconciled: "2026-08-26"
owns: [goal, project, project-intent]
---

# 方向与项目组合

术语索引：[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[WorkItem](../glossary.md#workitem)、[Object DB](../glossary.md#object-db)。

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

```text
Area ──contains──► Goal
  └──────────────► Project ──contains──► WorkItem
                         └──scopes──► Project Intent graph
```

Goal 回答“为什么”，Project 回答“在哪条持续工作线”，Project Intent 回答“这条工作线内部什么应该
成立”。三者均为 owner Module，不能用一张“项目大表”合并状态机。

代码锚点：`oc_app/modules/goal/domain/entities.py:1`、
`oc_app/modules/project/domain/entities.py:1`、`oc_app/modules/project/application/service.py:22`、
`oc_app/modules/project_intent/domain/graph.py:1`、`oc_app/modules/project_intent/application/service.py:17`。
