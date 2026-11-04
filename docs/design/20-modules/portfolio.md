---
doc: design
title: "Project Tree、Intent 与 Source Reconciliation"
status: current
summary: "Project 以 parent、Type 和 Tag 表达结构、强制行为与筛选；Intent 保存项目内部规范图；Source Reconciliation 把授权的 Agent 证据转成精确可审阅的 Owner 计划。"
canon_ref: modules
last_reconciled: "2026-11-05"
owns: [project, project-intent, reconciliation]
---

# Project Tree、Intent 与 Source Reconciliation

术语索引：[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、
[Domain](../glossary.md#domain)、[Object DB](../glossary.md#object-db)、
[Task Context](../glossary.md#task-context)。

## 1. Project 是唯一组合容器

Project 是可嵌套的持续工作与内容边界。稳定 `slug` 是身份，`parent` 形成 Project Tree；移动只改变
`parent`，不改变 Project ref。`types` 是有界、排序且无重复的 Team Role name，必须完整解析；`tags` 是无行为的描述元数据，`memory`
等词只形成视角，不创建新的 owner、目录或状态机。

Project 保存 title、description、parent、types、tags、status、exposure、文档政策、owner 和 revision。所有 Project
都具有相同的 Resource、Work 与 Intent 基础能力；Type Role 强制定义类型方法，视角筛选由内容和 Tag 决定，不保存能力开关。成员与
授权来自 Authorization 的 Project scope 投影，不在 Project 文档中复制。Work board 由 `<slug>/_work` 在
adapter 内派生，不是 Project 字段。

Project Application 对新 parent 做存在性与环路检查，并使用 revision/CAS 防止并发覆盖。不可见父节点不会
导致有权读取的子 Project 消失：读取投影把它显示为受限根，但不泄漏父标题或权限。

## 2. Project Resource

Project 下的长期内容统一使用 `project://<slug>/context/...`。`notes`、`resources` 和六文种都是普通
Resource collection；原长期 Memory 是其中带来源、标签或约定路径的 Resource，不再拥有平行索引。
Task Context 位于 `project://<slug>/work/tasks/<task>/context`，仍由 Work 控制生命周期，但正文属于
Project Resource 存储边界。

前端把 Project 与 Resource 投影成同一棵可浏览目录；后端保持两种写语义，不创建带大量可空字段的万能
Node 表。Project 管容器与生命周期，Resource 管正文、目录、ETag、回收和恢复。

## 3. Project Intent

Project Intent 是 Project 内部的规范图。节点表达意图、约束、假设、决定与证据，有类型边表达支撑、冲突
和从属。`dream` 与 `ask-context` 只生成建议，不直接写权威；写命令要求 revision 并重新执行图校验。

目标约束不要求 Goal Module：它可以是带 `goal` Type 的 Project、Project Intent 中的 constraint，或一份
Project Resource。选择取决于是否需要容器、结构化推理或长正文，而不是为语义名词新增领域对象。

## 4. Source Reconciliation 与组合关系

Reconciliation 是跨来源消费 owner，不是新的内容容器。它从授权的 Session、Agent 或 request-scoped upload
读取限界证据，以 `selector + scope + Coverage` 统一冷启动、增量、全量重审和持续同步；冻结精确计划后，
只有当前用户批准同一 digest 才调用 Project、Team 或 Schedule 的公开 Application API。Owner operation
receipt 支持同一 run 恢复，Coverage 只在批准或明确 dismiss 的终态事务中前移。

原 `Project Adoption` 的冻结 plan、receipt 和 checkpoint 原则已泛化进 Reconciliation；它不再是 Runtime
公开 Role，也不再接受新流量。旧表和直连 Module 代码仅作为迁移/恢复兼容资产保留，`/adopt` 与 `/learn`
已成为统一 Reconciliation 的预设，不再编排另一条 saga。

```text
Project(parent) ──contains──► child Project
       ├────────────────────► Resource
       ├────────────────────► Project Intent graph
       └────────────────────► Work lens / Kanboard Task
```

上述关系只使用各功能所需的明确字段和 ref；系统不维护一个通用 Relation 领域。Architecture 可以组合这些
事实，但没有自己的可写模型或数据库。

代码锚点：`oc_app/modules/project/domain/entities.py:1`、
`oc_app/modules/project/application/service.py:1`、`oc_app/modules/project/context_storage.py:1`、
`oc_app/modules/project_intent/domain/graph.py:1`、`oc_app/modules/project_intent/application/service.py:1`、
`oc_app/modules/reconciliation/domain/model.py:1`、`oc_app/modules/reconciliation/application/service.py:1`。
