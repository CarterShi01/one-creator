---
doc: design
title: "知识系统：Memory、Project 文档与 Notebook"
status: current
summary: "Memory 管 Task 执行记录和长期记忆正文，Project 管六文种路由政策，Notebook 适配人的外部知识库。"
canon_ref: modules
last_reconciled: "2026-10-15"
owns: [memory, notebook]
---

# 知识系统

术语索引：[Application](../glossary.md#application)、[owner Module](../glossary.md#owner-module)、
[Adapter](../glossary.md#adapter)、[principal](../glossary.md#principal)、
[authority](../glossary.md#authority)、[Task Context](../glossary.md#task-context)、
[Object DB](../glossary.md#object-db)。

## 1. Memory 的两个 scope

Memory 拥有两类 Markdown 正文，但不把它们混成同一可信度：

- `memory://project/<slug>/tasks/<task>/context/...` 是一次 Task 的工作与归档记录。
- `memory://project/<slug>` 与 `memory://global/...` 是经过筛选的长期记忆。

Memory 负责引用、正文、授权和按需读取；Work 仍拥有 Task 生命周期和基于 DAG 的 inherited 编译。
Task Context 出现在 Memory 页面不等于长期事实。跨任务复用时必须筛选、改写并保留来源 ref。

## 2. Project 六文种

Project 固定支持 product、design、adr、research、runbook、reference。Project 保存 revisioned
`document_policy`，逐文种决定是否启用以及唯一写目标：

- `desk`：默认。正文位于当前 principal 的中央私有 Desk `projects/<slug>/documents/<genre>`；Project 内容访问
  仍需对应 Project Membership。
- `project-git`：显式。正文只位于已确认 ProjectWorkspace 的 `docs/<genre>`，由 Agent 使用原生文件和 Git 编辑。

业务 ref 始终是 `project://<slug>/context/<genre>/<path>`。选择 Git 时中央 API 只解析 Machine、workspace
和相对路径，不代理文件、不建镜像；任一文种禁止 Desk/Git 双写。

Task 结果进入六文种必须走 Project-owned Knowledge Promotion。Agent 从同一 Task Context 选取来源并提交
候选，具备 Project `administer` 动作的成员在知识提升入口审核。Desk 目标在批准时由中心写入；Project Git 目标返回
application manifest，Machine Agent 提交并回传 commit receipt 后才完成。Object DB 只保存候选状态和
provenance，不保存候选或文档长正文。

## 3. Desk 与 Notebook

Desk 是中央管理的私有逻辑文件树，不是服务器或远端机器的通用文件浏览器。正文由 OpenViking 托管；
无 Git 项目的 Project Desk 文档也走同一 provider。

Notebook 对外提供 metadata、search、read、capture，并适配人的外部 Markdown/Git 知识库。Notebook 与
Desk 不是同一 authority：前者保留外部 Vault，后者属于中央私有文件夹；OC 不复制整库或托管编辑器状态。

## 4. 正文 provider 与授权

Desk、全局/项目 Memory、Task Context、Project 的 Desk 文档、Project notes/resources 和 Goal Context
共用同一个 OpenViking 正文源，但各 owner 继续负责授权、归档政策、业务 ref、CAS 与审计。
Desk 使用 principal namespace；Project/Task Memory 只接受 live Project membership；global Memory 与 Notebook
按 Tenant 组织 Scope 授权。Tenant 管理员没有跨 principal Desk 的正文旁路。
`ApplicationServices` 在编译期只构造冷句柄；真实服务入口要求完整 provider 配置。正文或搜索不可用时
明确失败，不切换到另一套后端。

`desk/search` 与 `memory/search` 只查询获准子树中的资源命中；命中后的读取仍经过相应 owner。
正文读写受 8 MiB 单文件上限约束，读取 byte budget 是应用返回限制，不是 provider 网络传输预算。

## 5. 渐进披露与恢复

Agent 和 Cockpit 都先读取索引或目标，再读取正文。Task 记录按 Project → Root → Task → Document 下钻；
Project 文档先读取 policy 和 target。禁止把全部任务、全部文档或完整 Notebook 预装进 prompt。

OpenViking 备份覆盖配置 Resource 子树、源字节、空目录和 Desk metadata/trash；恢复必须导入到不同 endpoint，
完成公开 readback 后才能激活。Notebook、原生 Project Git、SQL 与 Provider Home 使用各自恢复合同。
旧文件来源只允许作为离线恢复材料，不能参与正常读取。

完整 Context 合同见 [`10-application/context.md`](../10-application/context.md)。

代码锚点：`storage/desk_contract.py`、`storage/providers/openviking/operations.py`、
`oc_app/modules/desk/adapters/openviking.py`、`oc_app/modules/memory/adapters/openviking.py`、
`oc_app/modules/project/context_storage.py`、`oc_app/bootstrap/services.py`。
