---
doc: design
title: "知识系统：Memory、Project 文档与 Notebook"
status: current
summary: "Memory 管 Task 执行记录和长期记忆正文，Project 管六文种路由政策，Notebook 适配人的外部知识库。"
canon_ref: modules
last_reconciled: "2026-09-07"
owns: [memory, notebook]
---

# 知识系统

术语索引：[owner Module](../glossary.md#owner-module)、[Adapter](../glossary.md#adapter)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Task Context](../glossary.md#task-context)。

## 1. Memory 的两个 scope

Memory 拥有两类 Markdown 正文，但不把它们混成同一可信度：

- `memory://project/<slug>/tasks/<task>/context/...` 是一次 Task 的 working/archived 执行记录。
- `memory://project/<slug>` 与 `memory://global/...` 是经过筛选的 curated 长期记忆。

Memory 负责引用、正文、授权和按需读取；Work 仍拥有 Task 生命周期和基于 DAG 的 inherited 编译。Task
Context 出现在 Memory 页面不等于长期事实。跨任务复用时必须筛选、改写并保留原 Task Context ref。

## 2. Project 六文种

Project 固定支持 product、design、adr、research、runbook、reference。Project 自己保存 revisioned
`document_policy`，逐文种决定是否启用以及唯一写目标：

- `desk`：默认。正文位于 OC 中央 founder 私有 Desk 的 `projects/<slug>/documents/<genre>`。
- `project-git`：显式。正文只位于已确认 ProjectWorkspace 的 `docs/<genre>`，由 Agent 使用原生文件/Git 编辑。

业务 ref 始终是 `project://<slug>/context/<genre>/<path>`。选择 Git 时中央 API 只解析 Machine、workspace 和
相对路径，不代理文件、不建镜像；任一文种禁止 Desk/Git 双写。旧 `project.docs` 仅作迁移期只读兼容。

Task 结果进入六文种必须走 Project-owned 的 Knowledge Promotion：Agent 从同一 Task Context 选取
`findings.md` 等来源并提交候选，正文仍保存在 Memory 的 Task 目录；Founder 在 Project“知识提升”审核。
Desk 目标在批准时由中心写入，Project Git 目标在批准后返回 application manifest，Machine Agent 提交并回传
commit receipt 后才完成。ObjectDB 只保存候选元状态和 provenance，不保存候选或文档长正文。

## 3. Desk 与 Notebook

Desk 是 OC 中央管理的一棵私有文件夹，不是服务器或远端机器的通用文件浏览器。当前只允许 founder，
共享区是未来 TODO。其 durable Git 同时给无 Git 项目提供透明、可审查的 Project 文档后备。

Notebook 对外提供 metadata、search、read、capture，并适配人的外部 Markdown/Git 知识库。Notebook 与
Desk 不是同一 authority：前者保留外部 Vault，后者属于 OC 中央私有文件夹；OC 不复制整库或托管编辑器状态。

## 4. 渐进披露

Agent 和 Cockpit 都先读取索引/目标，再读取正文。Task 记录按 Project → Root → Task → Document 下钻；
Project 文档先读取 policy 和 target。禁止把全部任务、全部文档或完整 Notebook 预装进 prompt。

完整 Context 合同见 [`10-application/context.md`](../10-application/context.md)。

代码锚点：`oc_app/modules/memory/application/service.py`、
`oc_app/modules/memory/adapters/task_context.py`、`oc_app/modules/project/context_storage.py`、
`oc_app/modules/project/domain/document_policy.py`、
`oc_app/modules/project/application/knowledge_promotion.py`、
`oc_app/modules/notebook/application/service.py`。
