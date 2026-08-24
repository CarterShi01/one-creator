---
doc: design
title: "Goal — 为什么做"
status: current
domains: [goal]
canon_ref: citizens
owns: [goal]
summary: "Goal 是两张形态相反的表：永不结束的领域持配额与健康标准，有终点的目标持期限与成功判据；配额和状态字段只有人手改，因为诊断这条线的 agent 不能同时是被考核的对象。"
last_reconciled: "2026-08-17"
---

# Goal

## 它解决什么问题

一个人同时开着七八条线的时候，真正的失败不是某条线做砸了，是**注意力悄悄全流向了最顺手的
那条**，而当事人以为自己在做另一件事，等发现时已经过去几个月。Goal 让这件事**可被算出来**：
声明配额，于是"实际花了多少"和"打算花多少"的差可以直接计算，不靠感觉。

## 两张表，形态相反，不许混

| | 领域 `area` | 目标 `goal` |
|---|---|---|
| 声明源 | `goal/core/areas.yaml` | `goal/core/goals.yaml` |
| 会不会结束 | **永不结束** | 有终点 |
| 持什么 | `budget`（注意力配额）· `standard`（什么算健康） | `horizon`（期限）· `success`（什么算成功） |
| 类型 | 维持型 | 成果型 |

把两者压成一张表会立刻产生失真——一个"创业"条目同时背着配额和期限，字面意思变成
"创业这件事在某个季度到期"。

## 配额与状态只有人手改

**`budget` 与 `status` 任何工具都不许写，只有人手改文件**（`goal/core/areas.yaml:3`）。
理由写在文件里：诊断这条线的 agent 被考核的产出正是"实际份额与配额的差"，如果它能改配额，
就能靠调配额让差值归零，整个诊断退化成噪声。**指标不能被被测者修改。**

## 对象与操作

`goal/manager.py` 里三个对象（`area` / `goal` / `focus`）、五个操作，对象模型在
`goal/model.py`，`focus` 的声明源另在 `goal/core/focus.yaml`。
`review`（`goal/manager.py:279`）是唯一 [approval](../glossary.md#approval) 为 `none` 的——
它只算不写。

## 它没有完成态

[Goal](../glossary.md#goal) 有终点但没有"做完了"的开关——它定义的是"该往哪走"，不是"走到了没有"。
**"做完了没有"只有 [WorkItem](../glossary.md#workitem) 能回答**（见 [`workitem.md`](workitem.md)）。
把完成态放进 Goal，会让一条永不结束的领域也需要一个完成开关，那没有意义。

## 它不拥有什么

不拥有工作线本身（那是 [Project](../glossary.md#project)，见 [`project.md`](project.md)）、
不拥有项目内部的规范判断（那是 [Project Intent](../glossary.md#project-intent)，见
[`project-intent.md`](project-intent.md)）、不拥有任何执行事实——`area`/`goal` 只声明配额、
期限与判据，不记录谁在什么时候做了什么。Goal 也不做诊断：一条线有没有偏离配额是
消费它的角色去算，`review` 只给数，不下结论。

见 [`project.md`](project.md)、[`project-intent.md`](project-intent.md) 了解同一条线上的
另外两个公民。

实现锚点：`oc_app/domains/goal/controllers/role.py`、`oc_app/domains/goal/infrastructure/objectdb_repository.py`、
`oc_app/tests/check_goal_domain.py`。
