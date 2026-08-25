---
doc: design
title: "Memory — 长期事实与单期正文的统一业务入口"
status: current
domains: [memory]
canon_ref: citizens
owns: [memory]
summary: "Memory Module 通过 Storage Catalog 读写项目/全局 Markdown，并把 Work Unit 正文委托给 Workspace API；授权在 Application 以 principal 的 project scope/founder 身份统一执行。"
last_reconciled: "2026-08-25"
---

# Memory

术语：[Module](../glossary.md#module) · [Storage](../glossary.md#storage) ·
[Storage Catalog](../glossary.md#storage-catalog) · [Work Unit](../glossary.md#work-unit) ·
[principal](../glossary.md#principal)

## 它解决什么问题

一次工作会产生过程正文，长期又需要少量稳定事实。Memory 提供统一业务入口和作用域校验，但不把这些
正文复制到数据库：项目/全局长期记忆留在 Storage 托管的 Markdown，单期文档留在 Work Unit。

## 两类地址与 owner

| 地址 | 内容 | 物理 owner |
|---|---|---|
| `memory://project/<slug>` | 项目长期记忆 | Storage `project.memory` |
| `memory://global/<name>` | 全局长期记忆 | Storage `memory.global` |
| `work://<project>/<unit>/<doc>` | 单期正文与产出 | Workspace Module / Storage `work.unit` |

`oc_app/modules/memory/adapters/markdown_repository.py:16` 只用 Storage Catalog 解析路径，并用 append、
fsync 与 sidecar lock 保证 Markdown 更新。它不读取 `OC_STORAGE_ROOT` 自行拼接地址。

## 授权与写面

`oc_app/modules/memory/application/service.py:12` 从请求 principal 获得 allowed projects、founder 和
selected project：全局记忆只允许 founder；项目记忆只允许对应 project scope。调用者不能在参数里
自报这些权限。

公开用例是 read、append、ingest ADR；Work Unit 的 open/doc-write 明确委托给 Workspace API，避免
Memory 成为第二个文件 owner。ADR ingest 在锁内按规范行去重，只吸收摘要，不复制整份 ADR。

Context 编译只引用 Memory URI；看过的内容不会自动沉淀。需要长期保留的结论必须显式调用写用例，
见 [`../3-control/context.md`](../3-control/context.md)。

实现锚点：`oc_app/modules/memory/application/documents.py:15`、
`oc_app/modules/memory/application/service.py:12`、
`oc_app/modules/memory/adapters/markdown_repository.py:16`、
`oc_app/capabilities/memory/role.py:1`。
