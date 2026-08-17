---
doc: design
title: "Project — 在哪条线上做"
status: current
domains: [project]
canon_ref: citizens
owns: [project]
summary: "Project 是一条持续工作线，给 WorkItem 提供归属并划定成员边界；归属单值必填、exposure 只能单向放开，都是为了不让配额和可见性被一次顺手的写坏掉。"
last_reconciled: "2026-08-17"
---

# Project

## 它解决什么问题

[WorkItem](../glossary.md#workitem) 需要一个稳定的归属，才能知道自己算在哪条线的产出里、
谁能看见它。[Project](../glossary.md#project) 是这条持续的工作线：给 WorkItem 提供归属，
并划定谁能看见这条线上的东西。

## 声明源

`project/core/<slug>.yaml`，一项目一文件，人写、慢变；对象模型在 `project/model.py`，
读写协议在 `project/context.py`。关键字段：

- **`area` 必填且单值**——一个项目只属于一个[领域](goal.md)。**归属唯一是配额能算的前提**：
  允许一个项目分属两个领域，错配度就会在两边各摊一半，谁都不顶格，于是永远不报警。
- `goals`：服务哪些[目标](goal.md)，多对多可选，可跨领域。
- `exposure`：这条线的正文出不出私域。

## 容易被顺手改坏的字段不给写口

**`project_upsert` 不许设 `exposure`**（`project/manager.py:159`）——可见性只能单向放开，
不能被一次顺手的 upsert 收紧或放开。这与 [Goal](../glossary.md#goal)（见 [`goal.md`](goal.md)）
配额的只读是同一类保护：
容易被顺手改坏的字段，就不给写口。

## 退出轴与读面

三个状态迁移：`archive`（`project/manager.py:202`）· `pause`（`:223`）· `resume`（`:236`），
全部要求 `expected_revision`——并发下不会有人覆盖掉别人刚做的决定。

五个读面：`project://index` · `project://{project}` · `project://{project}/context` ·
`project://{project}/session` · `repo://{project}/{path}`。

## 它没有完成态

Project 只会 `paused` / `archived`——**"做完了没有"只有 [WorkItem](../glossary.md#workitem)
能回答**（见 [`workitem.md`](workitem.md)）。

## 它不拥有什么

不拥有配额判断（那是 [Goal](goal.md)）、不拥有内部规范图（那是
[Project Intent](../glossary.md#project-intent)，见 [`project-intent.md`](project-intent.md)）、
不拥有任何具体工作的执行事实（那是 WorkItem）。
Project 只是一条线的归属声明与成员边界，不记录这条线上正在发生什么。

见 [`goal.md`](goal.md)、[`project-intent.md`](project-intent.md) 了解同一条线上的另外两个公民。
