---
doc: design
title: "Project — 在哪条线上做"
status: current
domains: [project]
canon_ref: citizens
owns: [project]
summary: "Project 是一条持续工作线，给 WorkItem 提供归属并划定成员边界，并声明这条线带哪些项目维度的能力；归属单值必填、exposure 只能单向放开、组件名是闭集，都是为了不让配额、可见性与能力被一次顺手的写坏掉。"
last_reconciled: "2026-08-18"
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
- `components`：这条线带哪些项目维度的能力，见下。

## 一个项目带哪些能力，是它自己的声明

按项目寻址的能力有四样：[WorkItem](../glossary.md#workitem)、[Project Intent](../glossary.md#project-intent)、
项目 [Memory](../glossary.md#memory)、项目文档。**每样都由自己的公民拥有，Project 不持有其中任何一份事实**——
它只持有一句话：**这条线到底带不带这样能力**（`project/components.py:44` 的闭集，
`project/model.py:90` 的字段）。关掉一样，它此后不出现在这个项目的任何一次编译里。

四个名字是闭集，写错一个是错误而不是"顺便关掉了"——一个拼错的组件名如果读成 `False`，
它守着的那个源就会静悄悄消失（`project/components.py:74`）。默认全开：没说过话的项目
不算放弃过任何东西，这套设计给的深度在于**它能往窄里收到多细**，不在于用起来之前得先开多少东西。

### 目录跟着能力走，但只走到判据为止

四样里三样的代码住在 `project/` 下面：`project/workitem/` · `project/intent/` ·
`project/documents/`。判据是**这个公民有没有一个不带项目的实例**——`workitem://<project>/<id>`
与 `project-intent://<project>/<node>` 都没有，所以目录跟着走；落点在
`domain/compiler/discover.py:31` 声明一次，域名、ref、schema、工具名一个都不跟着动。

**Memory 不搬，而且不是因为工程量。** 它拥有四个真相位，只有一个是项目维度的
（`memory/domain.yaml:8`：`project.memory` 是 `scope: project`，`memory.global` 与
`ledger.reflux` 是 `scope: global`，`work.unit` 是 `scope: workitem`），读面上
`memory://global/{name}` 根本没有项目这一段。把它挪进 `project/` 会让目录说一句假话。
项目记忆是 Project 的一个组件，**Memory 这个公民不是**——组件说的是能力，公民说的是谁拥有事实，
这里正好是两者分开的地方。

**每个组件是一个对象，不是一个布尔。** 今天里面只有 `enabled`，写成布尔更短——但那个形状长不大。
组件级配置（一个项目的记忆要不要跟着进 Git、是不是中心托管）是真问题，只是系统里还**没有任何一处读它**；
没人读的开关是一个等着和真相打架的第二真相源。对象形状是为了将来读它的人出现时，
加一个键不用迁移每一份声明。

### 与 Context 是两个字段，不是一个

`components` 说这个项目**有什么**，`context`（`domain/context.py:210`）说这一次为这个接收者、
在这个预算下**带走什么**。前者在两次编译之间恒为真，后者每次现编，而且宿主不一定是 Project。

两者**单向复合**：没带的组件对任何接收者都无可奉献，所以它在读 context 配置之前就被排除掉了；
带了的只是有资格（`project/context.py:55`）。把后者折进前者，`ContextConfig` 的闭集就得
每多一样能力长一个成员，一个公共抽象会变成 Project 存自己设置的地方。

Memory 是唯一两边都有话说的一样，也就是混淆这两者时最先出事的地方：组件关了，
`memory_scopes` 还写着 `project` 也不会带上。红绿例见 `project/project-ops/selftest_components.py:113`。

## 容易被顺手改坏的字段不给写口

**`project_upsert` 不许设 `exposure`**（`project/manager.py:159`）——可见性只能单向放开，
不能被一次顺手的 upsert 收紧或放开。这与 [Goal](../glossary.md#goal)（见 [`goal.md`](goal.md)）
配额的只读是同一类保护：
容易被顺手改坏的字段，就不给写口。

## 退出轴与读面

三个状态迁移：`archive`（`project/manager.py:202`）· `pause`（`:223`）· `resume`（`:241`），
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

实现锚点：`oc_app/domains/project/controllers/role.py`、
`oc_app/domains/project/infrastructure/objectdb_repository.py`、`oc_app/tests/check_project_domain.py`。
