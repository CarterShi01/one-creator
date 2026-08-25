---
doc: design
title: "物理落点 — 声明仓、Storage Root、Provider Home 与宿主缓存"
status: current
canon_ref: storage
summary: "OC 把人维护的代码声明、运行时 authority、Provider-native 状态、Notebook 和宿主缓存放进不同故障域；是否权威、由谁解释和怎样恢复都不得靠路径猜测。"
last_reconciled: "2026-08-25"
---

# 物理落点

术语：[Storage](../glossary.md#storage) · [Storage Catalog](../glossary.md#storage-catalog) ·
[Provider](../glossary.md#provider) · [Hand](../glossary.md#hand) ·
[Notebook](../glossary.md#module) · [Module](../glossary.md#module) ·
[WorkItem](../glossary.md#workitem) · [Capability](../glossary.md#capability) ·
[Distribution](../glossary.md#distribution) · [Goal](../glossary.md#goal) ·
[Project](../glossary.md#project) · [Work Unit](../glossary.md#work-unit)

## 为什么必须分开

代码声明、并发业务状态、Provider 私有会话和宿主引导文件的作者、敏感度、写入模型与恢复故障域都
不同。把它们塞进一个仓会让机器高频写污染代码历史，也会让凭证阻断本可异地恢复的数据。

| 落点 | 当前内容 | authority | 恢复 |
|---|---|---|---|
| 私有代码仓 `one-creator/` | Capability、Module、Infra/target YAML、设计文档 | 人维护的产品声明 | 代码远端 |
| `OC_STORAGE_ROOT` | Object DB、Memory、Work Unit、Desk、ledger | Catalog 声明的业务 owner | 按 store recovery strategy |
| `providers/<provider>/home` | Provider 原生 config/session/memory | Provider 自己 | provider policy，secret exclude |
| `$OC_NOTEBOOK_DIR` | 人的独立 Markdown 知识库 | Notebook 外部 authority | Notebook 自己的同步与 Git |
| Hand 本地 `.oc/`/插件根 | project anchor、安装壳、运行缓存 | 非业务 authority | 重装或重新物化 |

## 代码仓只保存声明

Capability/Module 源码、`oc_app/modules/infra/adapters/declaration_data/`、
`distribution/targets/*.yaml` 与本目录的 design SSOT 都是慢变产品声明。运行中的 Goal、Project、
WorkItem、Account、Execution 等结构化事实进入 `oc.object-db`，不靠编辑仓内 YAML 改变。

少量 declaration adapter 仍可提供 bootstrap/default 或只读兼容目录；真正 authority 以 owner Module
当前注入的 Repository 为准。例如 Project 的写 Repository 是
`oc_app/modules/project/adapters/objectdb_repository.py:15`。

## Storage Root 承担运行 authority

`storage/core/layout.yaml:1` 把 `OC_STORAGE_ROOT` 下的对象分为 authority、recovery、cache、derived。
Object DB 承担有界、并发和 CAS 状态；Git-backed Markdown/files 承担人可读正文与 Work Unit；Desk
走 snapshot；recovery evidence 在正常运行时禁读。

业务 owner 解释内容，Storage 只负责 custody。例如 Work Unit 的执行语义属于 Workspace/WorkItem/
Execution，物理路径由 `storage/api.py:208` 的 `location("work.unit", ...)` 解析。

## Provider、Notebook 与 Hand

Provider Home 的结构不由 OC 解释。`storage/provider_home.py:1` 只处理位置、搬运与排除边界；Catalog
把 `provider.hermes.home` 标记为 `normal_read: false` 和 `secret_policy: exclude`，避免应用把 Provider
私有状态当业务 fallback。

Notebook 位于 `$OC_NOTEBOOK_DIR`，由 Notebook Module 通过 adapter 读写，但不进入 OC Storage 的
备份责任。Hand 的 `.oc/`、插件目录与 project anchor 都可由 Distribution/lifecycle 重建；其中不能
出现只存在一份的业务事实。

实现锚点：`storage/core/layout.yaml:1`、`storage/api.py:208`、`storage/provider_home.py:1`、
`oc_app/platform/persistence/object_db.py:1`、`distribution/model/installed_state.py:1`。
