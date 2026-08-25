---
doc: design
title: "Notebook — 外部 Markdown 知识库的受控入口"
status: current
domains: [notebook]
canon_ref: citizens
owns: [notebook]
summary: "Notebook truth 位于 OC_NOTEBOOK_DIR 指向的外部 Markdown Git 仓；Notebook Module 只提供 path-safe 的 metadata/search/read/capture，不托管其同步、备份或编辑器状态。"
last_reconciled: "2026-08-25"
---

# Notebook

术语：[Storage](../glossary.md#storage) · [Cockpit](../glossary.md#cockpit)

## 它解决什么问题

个人知识库已有自己的仓、同步和编辑方式。OC 需要按稳定地址搜索、读取和投递笔记，但不能把 Vault
搬进 OC Storage 或复制一份索引权威。

## Authority 与公开用例

`OC_NOTEBOOK_DIR` 必须指向绝对、存在、非 symlink 的 Vault 目录。Notebook 的事实 authority 是该
Markdown Git 仓；OC 不决定它的远端、备份、同步工具或编辑器会话。

`oc_app/modules/notebook/api/facade.py:4` 公开四个用例：

- list metadata：只返回 ref、path、bytes、mtime；
- search：逐 Markdown 行返回有限命中；
- read：按 byte budget 读取并标记 truncated；
- capture：以 exclusive-create 写进 `inbox/`，支持 fleeting、deposit、idea 三种 note kind。

`deposit` 必须带 source ref。所有路径先规范化并确认仍在 Vault 内；symlink 与逃逸路径被拒绝，
实现见 `oc_app/modules/notebook/adapters/markdown_git.py:13`。读取正文是按需 pull，不进入 Cockpit
快照或 Activity 观测。

实现锚点：`oc_app/modules/notebook/api/facade.py:4`、
`oc_app/modules/notebook/application/service.py:8`、
`oc_app/modules/notebook/adapters/markdown_git.py:13`、
`oc_app/capabilities/notebook/role.py:1`。
