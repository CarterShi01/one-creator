---
doc: design
title: "Desk — principal 私有文件树"
status: current
domains: [desk]
canon_ref: citizens
owns: [desk]
summary: "Desk 是每个 principal 私有的文件树，五个操作全部只要求认证身份，删除做成 trash/restore 两段式，是三个正文所有者里唯一不需要额外确认的一个。"
last_reconciled: "2026-08-17"
---

# Desk

## 它解决什么问题

一个 principal 需要一块自己的、[Project](../glossary.md#project) 之外的普通文件空间——
不是某条工作线的产出，就是随手存的东西。没有明确归属，这类文件要么散落各处，
要么被强塞进某个 Project 目录里，让那个 Project 背负不属于它的内容。

## 用 `domain.yaml` 声明，不用 typed Manager

其余六个公民在 `manager.py` 里用 [Manager](../glossary.md#manager) 的装饰器声明操作
（见 [`citizens.md`](citizens.md)）。Desk、[Memory](memory.md)、[Notebook](notebook.md) 改为在
`<公民>/domain.yaml` 里直接声明，因为它们拥有的是无界正文，没有对象模型可绑装饰器。

## 按 principal 物理分区

`desk/domain.yaml`。[truth](../glossary.md#truth) 是 `file-tree`，落在 `storage://desk.files`，
按 [principal](../glossary.md#principal) 物理分区。写口本体在 `desk/manager.py` 与
`desk/service.py`，对象模型在 `desk/model.py`。

## 五个操作，认证即可写

`write` · `mkdir` · `move` · `trash` · `restore`，全部 `approval: authenticated-principal`——
认证过的身份操作自己的私有目录，不需要额外确认。这是三个正文所有者里**唯一不要求人工点头**
的一个，因为写的都是自己的私有空间，没有影响别人的可能。[approval](../glossary.md#approval)
是每个操作的自我声明档位，见 [`citizens.md`](citizens.md#一次操作要不要人确认)。

**`trash` 与 `restore` 成对存在**，没有直接删除：私有文件树上误删是最常见的操作事故，
所以删除做成两段式。

## 它明确不管什么

身份本身（那是别处的事）、上下文编译（那是 [`../3-control/`](../3-control/) 的事）。

实现锚点：`oc_app/capabilities/workspace/role.py:8`、`oc_app/modules/workspace/application/service.py:13`、
`oc_app/modules/workspace/adapters/desk.py:10`、`oc_app/tests/check_desk_domain.py:1`。
