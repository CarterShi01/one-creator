---
doc: design
title: "Memory · Notebook · Desk — 三个正文所有者"
status: current
domains: [memory, notebook, desk]
canon_ref: citizens
summary: "三个公民拥有的是无界正文而非结构化字段，所以用 domain.yaml 声明而非 typed Manager。Memory 管系统的长期事实，Notebook 管个人知识库，Desk 管 principal 私有文件树。"
last_reconciled: "2026-08-16"
---

# Memory · Notebook · Desk

## 它们解决什么问题

系统里有一类东西天生**没有字段**：一段经验、一篇笔记、一个随手存的文件。给它们设计
typed 对象模型是徒劳的——问"它有哪些字段"这个问题本身就问错了。

但"没有字段"不等于"没有主人"。正文没有明确所有者，就会出现同一段经验在三处各存一份、
谁都不敢删。这三个公民**给三类无界正文各指定一个主人**，并说清各自明确**不管**什么。

## 为什么用 `domain.yaml` 而不是 typed Manager

其余六个公民在 `manager.py` 里用 [Manager](../glossary.md#manager) 的装饰器声明操作（见 [`citizens.md`](citizens.md)）。
这三个改为在 `<公民>/domain.yaml` 里直接声明，因为装饰器的价值来自**它绑定的对象模型**
（改哪些字段、什么不变量、要不要 CAS），而这里没有对象模型可绑。

两种形式编译出的 [DomainSurface](../glossary.md#domainsurface) 是同一个结构，
下游分不出区别。

## Memory — 系统的长期事实

`memory/domain.yaml`。[truth](../glossary.md#truth) 是 `file-tree`，横跨四个存储位：
`storage://project.memory`（项目记忆）· `storage://memory.global`（跨项目精选事实）·
`storage://work.unit`（单期正文）· `storage://ledger.reflux`（学习回流台账）。

五个写口，[approval](../glossary.md#approval) 分两档，分界很清楚：

| 写口 | 干什么 | approval |
|---|---|---|
| `memory_unit_open` | 开一个 [Work Unit](../glossary.md#work-unit) 目录 | [WorkItem](../glossary.md#workitem) 作用域 |
| `memory_doc_write` | 写这一期的文档 | WorkItem 作用域 |
| `learn_deposit` | 把这次学到的东西沉淀进项目记忆 | WorkItem 作用域 |
| `memory_write` | 往项目记忆或全局记忆追加一条 | **人确认** |
| `memory_ingest_adr` | 把一篇决策记录并进索引 | **人确认** |

**分界是范围，不是危险程度。** 前三个只影响这一期的工作，做错了下一期就没事；
后两个往长期记忆里写，写进去的东西会影响此后所有工作——所以必须人点头。

它明确**不管**：上下文怎么编译（`does_not_own`），以及 provider 自己的会话记忆——
后者是 provider 的私有状态，跟系统的长期事实不是一回事，两边不互相同步。

## Notebook — 个人知识库

`notebook/domain.yaml`。truth 是 `external-system`，路径来自环境变量 `$OC_NOTEBOOK_DIR`。

**它是唯一一个 truth 在系统之外的公民**。这意味着系统对它只有一个写口
（`capture`，`approval: authenticated-principal`）和一个读面（`notebook://{path}`）——
笔记本是人自己的，有自己的编辑器和习惯，系统只负责往里投递和按地址读取。

它明确不管：上下文编译、编辑器的会话状态、[Storage](../glossary.md#storage) 托管。
换句话说，**系统不备份它、不管它住哪** ——那是它自己的事。

## Desk — principal 私有文件树

`desk/domain.yaml`。truth 是 `file-tree`，落在 `storage://desk.files`，
按 [principal](../glossary.md#principal) 物理分区。

五个操作 `write` · `mkdir` · `move` · `trash` · `restore`，全部
`approval: authenticated-principal`——认证过的身份操作自己的私有目录，不需要额外确认。

**`trash` 与 `restore` 成对存在**，没有直接删除：私有文件树上误删是最常见的操作事故，
所以删除做成两段式。

它明确不管：身份本身（那是别处的事）、上下文编译。

## 三者的分界

| | 谁的 | 有没有边界 | 系统备份它吗 |
|---|---|---|---|
| Memory | 系统的 | 有（Storage 里的四个位） | 是 |
| Notebook | 人的 | 无（外部系统） | 否 |
| Desk | 某个 principal 的 | 有（按 principal 分区） | 是 |

**三条都不做上下文编译。** 它们只负责"正文住哪、谁能写"；把正文裁成给某个接收者的上下文，
是别的地方的事——见 [`../2-interfaces/`](../2-interfaces/)。这条边界在三份 `domain.yaml` 的
`does_not_own` 里都被显式写了一遍，因为它是最容易被顺手越过的一条。
