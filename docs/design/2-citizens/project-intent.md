---
doc: design
title: "Project Intent — 这条线内部什么该是什么样"
status: current
domains: [project-intent]
canon_ref: citizens
owns: [project-intent]
summary: "Project Intent 是一个项目内部的规范图，不新增业务层级；12 个操作里 dream 和 ask-context 共用同一个纯推理核，只提议不落盘，把提议和写入分开让 agent 能放开想、写入仍须人确认。"
last_reconciled: "2026-08-17"
---

# Project Intent

## 它解决什么问题

一个项目内部有大量"什么该是什么样"的判断——某个模块的边界该在哪、某个约束为什么成立。
这些判断如果只存在人脑子里或者散落在对话记录里，下一个接手的人（或 agent）无从查起。
Project Intent 把它们变成一张**可查询的规范图**。

## 一个项目内部的规范图

[Project Intent](../glossary.md#project-intent) 是若干节点，节点之间是带类型的连边
（细化、取代、依赖……）。**它不新增业务层级**——它挂在 [Project](project.md) 内部，
不是 [Goal](goal.md) 和 Project 之间多出来的一层。

## 操作最多的公民

它住 `project/intent/`：能被它持有的每个节点都寻址成 `project-intent://<project>/<node>`，
**没有哪个节点在项目之外**。目录说的是它归属哪条线，不是谁拥有它——它有自己的 truth、
自己的 Surface，Project 一份都不持有（见 [`project.md`](project.md)）。

它是九个公民里操作最多的一个（12 个，`project/intent/manager.py`），因为图的编辑本身就
需要这么多动词：`create` `patch` `set-links` `accept` `reject` `archive` `supersede`
是写侧，`get` `query` `validate` `ask-context` `dream` 是读侧。

## 提议与写入分开

**`dream`（`project/intent/manager.py:164`）只提议、不落盘**，
[approval](../glossary.md#approval) `none`。它和 `ask-context`（`:159`）共用同一个纯推理核：
给定当前的图，推出"还缺什么"。把提议和写入分开，是为了让 agent 可以放开了想，
而写入仍然必须过人确认。对象模型在 `project/intent/model.py`，
推理核实现在 `project/intent/governance/dream.py`。

[truth](../glossary.md#truth) 是 `adapter-external`——图本身由外部适配层持有，公民只负责
协议与校验。它挂在 [Project](project.md) 内部，与 [Goal](../glossary.md#goal) 不直接相连。

## 它没有完成态

节点只会 `accepted` / `rejected` / `superseded`——**"做完了没有"只有
[WorkItem](../glossary.md#workitem) 能回答**（见 [`workitem.md`](workitem.md)）。

见 [`goal.md`](goal.md)、[`project.md`](project.md) 了解同一条线上的另外两个公民。

实现锚点：`oc_app/domains/project_intent/controllers/role.py`、
`oc_app/domains/project_intent/infrastructure/objectdb_repository.py`、
`oc_app/tests/check_project_intent_domain.py`。
