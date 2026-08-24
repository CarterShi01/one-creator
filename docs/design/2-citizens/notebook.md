---
doc: design
title: "Notebook — 个人知识库"
status: current
domains: [notebook]
canon_ref: citizens
owns: [notebook]
summary: "Notebook 是唯一一个 truth 在系统之外的公民：系统只投递和按地址读取，不备份、不管它住哪、不管编辑器的会话状态。"
last_reconciled: "2026-08-17"
---

# Notebook

## 它解决什么问题

个人知识库是**人的东西**，有自己的编辑器和习惯。系统如果把它当成自己的一份正文来管
（备份、编排、代持真相），就会跟人自己的工作流打架。Notebook 把这条边界画清楚：
系统只负责投递和读取，不越权代管。

## 用 `domain.yaml` 声明，不用 typed Manager

其余六个公民在 `manager.py` 里用 [Manager](../glossary.md#manager) 的装饰器声明操作
（见 [`citizens.md`](citizens.md)）。Notebook、[Memory](memory.md)、[Desk](desk.md) 改为在
`<公民>/domain.yaml` 里直接声明，因为它们拥有的是无界正文，没有对象模型可绑装饰器。

## truth 在系统之外

`notebook/domain.yaml`。[truth](../glossary.md#truth) 是 `external-system`，路径来自环境变量
`$OC_NOTEBOOK_DIR`。**它是九个公民里唯一一个 truth 在系统之外的**——这意味着系统对它只有
一个写口（`capture`，[approval](../glossary.md#approval) `authenticated-principal`，
认证过的 [principal](../glossary.md#principal) 即可）和一个读面（`notebook://{path}`）。
写口本体在 `notebook/manager.py`，对象模型在 `notebook/model.py`，读面地址在
`notebook/resources.py`。

## 它明确不管什么

上下文编译、编辑器的会话状态、[Storage](../glossary.md#storage) 托管。换句话说，
**系统不备份它、不管它住哪**——那是它自己的事。这条边界比 Memory、Desk 更彻底：
后两者至少还在 Storage 的托管范围内，Notebook 完全在外面。

实现锚点：`oc_app/domains/notebook/controllers/role.py`、
`oc_app/domains/notebook/infrastructure/markdown_git.py`、`oc_app/tests/check_notebook_domain.py`。
