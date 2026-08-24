---
doc: design
title: "Memory — 系统的长期事实"
status: current
domains: [memory]
canon_ref: citizens
owns: [memory]
summary: "Memory 拥有系统的长期事实，横跨项目记忆、全局记忆、单期正文与学习回流台账四个存储位；写口按影响范围分两档 approval，只有写进长期记忆的那两个需要人确认。"
last_reconciled: "2026-08-17"
---

# Memory

## 它解决什么问题

一段经验、一次学习结论，天生**没有字段**——给它设计 typed 对象模型是徒劳的，问"它有哪些字段"
本身就问错了。但没有字段不等于没有主人：正文没有明确所有者，就会出现同一段经验在三处各存
一份、谁都不敢删。Memory 给系统的长期事实指定唯一的主人。

## 用 `domain.yaml` 声明，不用 typed Manager

其余六个公民在 `manager.py` 里用 [Manager](../glossary.md#manager) 的装饰器声明操作（见
[`citizens.md`](citizens.md)）。Memory、[Notebook](notebook.md)、[Desk](desk.md) 改为在
`<公民>/domain.yaml` 里直接声明，因为装饰器的价值来自**它绑定的对象模型**（改哪些字段、
什么不变量、要不要 CAS），而无界正文没有对象模型可绑。两种形式编译出的
[DomainSurface](../glossary.md#domainsurface) 是同一个结构，下游分不出区别。

## 四个存储位

`memory/domain.yaml`。[truth](../glossary.md#truth) 是 `file-tree`，横跨四个存储位：
`storage://project.memory`（项目记忆）· `storage://memory.global`（跨项目精选事实）·
`storage://work.unit`（单期正文）· `storage://ledger.reflux`（学习回流台账）。

写口本体在 `memory/manager.py`，对象模型在 `memory/model.py`，读面地址在 `memory/resources.py`。

## 五个写口，两档 [approval](../glossary.md#approval)

| 写口 | 干什么 | approval |
|---|---|---|
| `memory_unit_open` | 开一个 [Work Unit](../glossary.md#work-unit) 目录 | [WorkItem](../glossary.md#workitem) 作用域 |
| `memory_doc_write` | 写这一期的文档 | WorkItem 作用域 |
| `learn_deposit` | 把这次学到的东西沉淀进项目记忆 | WorkItem 作用域 |
| `memory_write` | 往项目记忆或全局记忆追加一条 | **人确认** |
| `memory_ingest_adr` | 把一篇决策记录并进索引 | **人确认** |

**分界是范围，不是危险程度。** 前三个只影响这一期的工作，做错了下一期就没事；
后两个往长期记忆里写，写进去的东西会影响此后所有工作——所以必须人点头。

## 它明确不管什么

上下文怎么编译（`domain.yaml` 的 `does_not_own` 字段显式写出）——那是
[`../3-control/`](../3-control/) 的事。以及 provider 自己的会话记忆——那是 provider 的私有
状态，跟系统的长期事实不是一回事，两边不互相同步。

## 与 Notebook、Desk 的分界

三者都是"正文所有者"，但谁的、有没有边界、系统备不备份它，三条轴完全不同：

| | 谁的 | 有没有边界 | 系统备份它吗 |
|---|---|---|---|
| **Memory** | 系统的 | 有（[Storage](../glossary.md#storage) 里的四个位） | 是 |
| [Notebook](notebook.md) | 人的 | 无（外部系统） | 否 |
| [Desk](desk.md) | 某个 [principal](../glossary.md#principal) 的 | 有（按 principal 分区） | 是 |

**三者都不做上下文编译。** 它们只负责"正文住哪、谁能写"；把正文裁成给某个接收者的上下文，
是别的地方的事——见 [`../3-control/`](../3-control/)。

实现锚点：`oc_app/domains/memory/controllers/role.py`、`oc_app/domains/memory/infrastructure/markdown_repository.py`、
`oc_app/tests/check_memory_use_cases.py`。
