---
doc: design
title: "Project Intent — 项目内部的规范图"
status: current
domains: [project-intent]
canon_ref: citizens
owns: [project-intent]
summary: "Project Intent Module 以 Object DB 保存项目规范节点和有类型的边；读图、校验、推理建议与有 revision 的写命令由同一个 API 提供，dream/ask-context 只返回提议。"
last_reconciled: "2026-08-25"
---

# Project Intent

术语：[Project Intent](../glossary.md#project-intent) · [Project](../glossary.md#project) ·
[WorkItem](../glossary.md#workitem) · [Module](../glossary.md#module) ·
[Module API](../glossary.md#module-api) · [Application](../glossary.md#application) ·
[Domain](../glossary.md#domain) · [Capability](../glossary.md#capability)

## 它解决什么问题

Project 告诉系统“在哪条线上”，却不描述这条线内部的约束、决定、假设与目标怎样关联。
Project Intent 用一个项目内规范图保存这些关系；它不是新的项目层级，也不替代 WorkItem 的完成状态。

## 图与权威

每个节点寻址为 `project-intent://<project>/<node>`。`IntentNode` 在
`oc_app/modules/project_intent/domain/entities.py:31` 定义字段、revision 与局部不变量；
`oc_app/modules/project_intent/domain/graph.py:22` 统一检查引用、关系与环。
节点存进 Object DB，Repository 只由本 Module adapter 实现。

公开 API 分三类：

- 读：get、read graph、query、validate；
- 纯推理：ask context、dream graph，只产 packet/建议，不写盘；
- 写：create、patch、replace links、transition，已有节点都要求 `expected_revision`。

Capability 把 accept/reject/archive/supersede 映射成同一个 transition use case；状态与图不变量仍由
Domain 决定。Application 先通过 Project API 验证项目存在，再访问自己的 Repository，见
`oc_app/modules/project_intent/application/service.py:17`。

## 提议与写入分离

`ask_context` 和 `dream_graph` 从当前图构造可复现的推理 packet；调用模型的 CLI 位于
`oc_app/hosts/cli/project_intent_dream.py`。模型结果必须重新进入明确的 create/patch/link/transition
命令才会改变 authority，因此“想得开放”不会自动变成“写真相”。

实现锚点：`oc_app/modules/project_intent/api/facade.py:8`、
`oc_app/modules/project_intent/domain/graph.py:22`、
`oc_app/modules/project_intent/application/service.py:17`、
`oc_app/capabilities/project_intent/role.py:1`。
