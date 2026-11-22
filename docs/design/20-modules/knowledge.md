---
doc: design
title: "项目内容、知识提升与文件视图"
status: current
summary: "Project 管笔记、资源及六文种长期文档，Work 管独立 Task Context，Space 提供回 owner 的文件视图而非另一份知识权威。"
canon_ref: modules
last_reconciled: "2026-11-22"
owns: [project-content, notebook]
---

# 项目内容、知识提升与文件视图

内容先按业务归属分类，再由 Storage 保管。
[Task Context](../glossary.md#task-context) 属 Work，项目内容属 Project；
[authority](../glossary.md#authority) 不由页面名称或文件浏览器决定。

## 1. Project 内容

Project 公开 `notes`、`resources` 和 `product/design/adr/research/runbook/reference` 六文种：

```text
project://<slug>/context/notes/<path>
project://<slug>/context/resources/<path>
project://<slug>/context/<genre>/<path>
```

`ProjectContextStorage` 统一做授权、readiness gate 和 collection 路由。
内容适配器使用共享 Content Store，隐藏内部 metadata 路径；
resources 支持文本、二进制上传、目录、移动、回收（进空间历史，由 Space 恢复）和搜索，
不只是一组 prompt 字符串。

当前 `content_store_from_env` 选择 local provider。
仓中存在其他 provider 的源码不代表此组合可通过环境配置启用它，更不是当前实例的必需依赖。
搜索返回命中不转移正文权限，按命中读取时仍进入 Project owner。

## 2. 六文种与知识提升

六文种都只保存在项目内容里，没有按文种选择保存位置的规则，也没有「项目 Git」目标。

**沉淀的固定写入位置。** 一条知识提升（Knowledge Promotion）提议时给出文种 `genre` 和相对路径
`path`（安全的 `.md` 相对路径）；批准后总是写到

```text
project://<slug>/context/<genre>/<path>
```

物理位置是项目内容树里的 `projects/<slug>/documents/<genre>/<path>`。规则由
`policies/knowledge_promotion.py` 的 `promotion_target` 给出，没有其他配置。目标已存在时，提议须带
`expected_target_etag`，否则批准会被拒绝。

Knowledge Promotion 保存任务来源、草稿、目标、审核与应用收据。批准即写入并变为 `applied`；
拒绝变为 `rejected`。proposal 本身不能替代 applied 状态。目标位置为 `project-git` 的旧候选
只能读取或拒绝，批准时要求重新提出。

## 3. Task Context 独立于项目

`work://task/<id>/context/<document>` 在 Content Store 内落在 `content/work/<id>/context`。
当前默认内容根为 `OC_STORAGE_ROOT/content`，所以默认完整正文路径为
`OC_STORAGE_ROOT/content/content/work/<id>/context`；可用 `OC_LOCAL_CONTENT_ROOT` 指定内容根。
无 Project 的 Task 仍有自己的执行材料；只有显式知识提升才把结果沉淀进项目文档。
受管 brief/spec/inherited、结果 findings 和 acceptance 的规则见
[上下文合同](../10-application/context.md)。

## 4. Notebook 责任在当前文件公开面中的落点

当前应用没有独立 Notebook 模块、Notebook MCP 根或外部 Vault/Git 同步 API。
人的文件浏览、版本、恢复和导入导出由 Space 提供，
根视图是 `projects`、`team`、`work`。
项目卡片是 SQL 项目的可读投影，Team 文件是图节点表达；写入必须回对应 owner。
Space 的版本记录不能等同于外部 Notebook Vault 的 Git 同步承诺。

## 代码证据

- `oc_app/modules/project/context_storage.py:1`：collection 与权限路由。
- `oc_app/modules/project/policies/knowledge_promotion.py:1`：沉淀的固定写入位置与来源规则。
- `oc_app/modules/project/adapters/content_storage.py:1`：共享 Store 适配。
- `oc_app/modules/project/application/knowledge_promotion.py:1`：提升状态与应用。
- `oc_app/modules/work/adapters/task_context_storage.py:1`：独立任务内容目录。
- `oc_app/modules/space/application/service.py:1`：实际文件公开面。
- `storage/api.py:1`：当前内容 provider 选择。
