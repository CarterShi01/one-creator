---
doc: design
title: "Project — 持续工作线与成员边界"
status: current
domains: [project]
canon_ref: citizens
owns: [project]
summary: "Project Module 以 Object DB 为权威，拥有归属 Area/Goal、成员、可见性、组件和 context 配置；写入用 revision/CAS，并通过 Goal API 校验跨模块引用。"
last_reconciled: "2026-08-25"
---

# Project

术语：[Project](../glossary.md#project) · [Goal](../glossary.md#goal) ·
[Project Intent](../glossary.md#project-intent) · [WorkItem](../glossary.md#workitem) ·
[Team](../glossary.md#team) · [Module](../glossary.md#module) ·
[Module API](../glossary.md#module-api) · [Application](../glossary.md#application)

## 它解决什么问题

Project 是一条持续工作线。它把 WorkItem、规范图、记忆与文档放进同一个归属范围，并划定谁可见、
这条线启用了哪些能力；它没有“完成”语义，结束一次改变的是 WorkItem。

## 权威与字段

`oc_app/modules/project/domain/entities.py:28` 定义 Project：slug、title、category、一个 Area、可选 Goals、
members、exposure、status、board、context、components、owner 与 revision。Object DB Repository 是运行
权威；`oc_app/modules/project/adapters/declarations/` 提供仓内声明视图，不是第二个写口。

Project 必须属于一个 active Area；引用的 Goal 也必须 active。这些事实通过 Goal Module API 查询，
不跨表读取其内部 Repository（`oc_app/modules/project/application/commands.py:18`）。

## 生命周期与修改面

- upsert 只处理身份、归属、成员和描述；更新已有对象必须带 `expected_revision`；
- 状态只能 active ↔ paused，二者都可进入 archived，archived 无出边；
- components 和 context 使用独立 replace 操作并做同一条 revision/CAS；
- `components` 是 `workitem / intent / memory / document` 的闭集，一旦显式提交必须四项完整；
- 新 Project 默认 private，普通 upsert 不顺带改变 exposure。

规则在 `oc_app/modules/project/domain/policies.py:24` 与
`oc_app/modules/project/domain/components.py:19`；Application façade 在
`oc_app/modules/project/application/service.py:22`。

## 与上下游的关系

Goal 回答为什么有这条线；Project Intent 表达线内规范；WorkItem 引用 Project 并持一次改变的验收；
Team 的 Squad/Placement 只是对 Project scope 的执行选择，不归 Project 保存。

实现锚点：`oc_app/modules/project/api/facade.py:8`、
`oc_app/modules/project/domain/entities.py:28`、`oc_app/modules/project/domain/policies.py:24`、
`oc_app/capabilities/project/role.py:1`。
