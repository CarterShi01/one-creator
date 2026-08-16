---
doc: design
title: "Goal · Project · Project Intent — 为什么做、在哪条线上做、这条线内部什么该是什么样"
status: current
domains: [project, goal, project-intent]
canon_ref: citizens
summary: "三个公民回答工作之前的三个问题。Goal 持注意力配额与终点，Project 持工作线与成员边界，Project Intent 持项目内部的规范图；三者都不持完成态。"
last_reconciled: "2026-08-16"
---

# Goal · Project · Project Intent

## 它们解决什么问题

一个人同时开着七八条线的时候，真正的失败不是某条线做砸了，是**注意力悄悄全流向了最顺手的
那条**，而当事人以为自己在做另一件事。等发现时已经过去几个月。

这三个公民让这件事**可被算出来**：领域声明配额，项目声明归属，于是"实际花了多少"
和"打算花多少"的差可以直接计算，不靠感觉。

## Goal — 为什么做

[Goal](../glossary.md#goal) 公民里其实是**两张表**，形态相反，不许混：

| | 领域 `area` | 目标 `goal` |
|---|---|---|
| 声明源 | `goal/core/areas.yaml` | `goal/core/goals.yaml` |
| 会不会结束 | **永不结束** | 有终点 |
| 持什么 | `budget`（注意力配额）· `standard`（什么算健康） | `horizon`（期限）· `success`（什么算成功） |
| 类型 | 维持型 | 成果型 |

把两者压成一张表会立刻产生失真——一个"创业"条目同时背着配额和期限，字面意思变成
"创业这件事在某个季度到期"。

**`budget` 与 `status` 任何工具都不许写，只有人手改文件**（`goal/core/areas.yaml:3`）。
理由写在文件里：诊断这条线的 agent 被考核的产出正是"实际份额与配额的差"，如果它能改配额，
就能靠调配额让差值归零，整个诊断退化成噪声。**指标不能被被测者修改。**

对象与操作：`goal/manager.py` 里三个对象（`area` / `goal` / `focus`）、五个操作。
`review`（`goal/manager.py:279`）是唯一 [approval](../glossary.md#approval) 为 `none` 的——它只算不写。

## Project — 在哪条线上做

[Project](../glossary.md#project) 是一条持续的工作线：给 [WorkItem](../glossary.md#workitem)
提供归属，并划定谁能看见这条线上的东西。

声明源是 `project/core/<slug>.yaml`，一项目一文件，人写、慢变。关键字段：

- **`area` 必填且单值**——一个项目只属于一个领域。**归属唯一是配额能算的前提**：
  允许一个项目分属两个领域，错配度就会在两边各摊一半，谁都不顶格，于是永远不报警。
- `goals`：服务哪些目标，多对多可选，可跨领域。
- `exposure`：这条线的正文出不出私域。

**`project_upsert` 不许设 `exposure`**（`project/manager.py:159`）——可见性只能单向放开，
不能被一次顺手的 upsert 收紧或放开。这与配额的只读是同一类保护：容易被顺手改坏的字段，
就不给写口。

退出轴是三个状态迁移：`archive`（`project/manager.py:202`）· `pause`（`:223`）· `resume`（`:236`），
全部要求 `expected_revision`——并发下不会有人覆盖掉别人刚做的决定。

五个读面：`project://index` · `project://{project}` · `project://{project}/context` ·
`project://{project}/session` · `repo://{project}/{path}`。

## Project Intent — 这条线内部什么该是什么样

[Project Intent](../glossary.md#project-intent) 是一个项目**内部的规范图**：若干节点，
节点之间是带类型的连边（细化、取代、依赖……）。它回答的是"这个项目里，什么该是什么样"，
比如某个模块的边界该在哪、某个约束为什么成立。

**它不新增业务层级**——它挂在 Project 内部，不是 Goal 和 Project 之间多出来的一层。

它是九个公民里操作最多的一个（12 个，`project-intent/manager.py`），因为图的编辑本身就
需要这么多动词：`create` `patch` `set-links` `accept` `reject` `archive` `supersede`
是写侧，`get` `query` `validate` `ask-context` `dream` 是读侧。

**`dream`（`project-intent/manager.py:164`）只提议、不落盘**，`approval: none`。
它和 `ask-context`（`:159`）共用同一个纯推理核：给定当前的图，推出"还缺什么"。
把提议和写入分开，是为了让 agent 可以放开了想，而写入仍然必须过人确认。

[truth](../glossary.md#truth) 是 `adapter-external`——图本身由外部适配层持有，公民只负责协议与校验。

## 三者都没有完成态

Goal 有终点但没有"做完了"的开关，Project 只会 `paused` / `archived`，Project Intent 的节点
只会 `accepted` / `rejected` / `superseded`。

**"做完了没有"只有 [WorkItem](../glossary.md#workitem) 能回答**（见 [`workitem.md`](workitem.md)）。
这三个公民定义的是"该往哪走"，不是"走到了没有"——把完成态放进它们，会让一条永不结束的
领域也需要一个完成开关，那是没有意义的。
