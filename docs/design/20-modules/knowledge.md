---
doc: design
title: "知识系统：Project Resource 与 Notebook"
status: current
summary: "项目记忆、长期文档与 Task Context 收敛到 Project Resource；Notebook 保留外部 Markdown/Git Authority。"
canon_ref: modules
last_reconciled: "2026-10-21"
owns: [project-content, notebook]
---

# 知识系统

术语索引：[Application](../glossary.md#application)、[Adapter](../glossary.md#adapter)、
[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Task Context](../glossary.md#task-context)、[Object DB](../glossary.md#object-db)、
[Root Task](../glossary.md#root-task)。

## 1. Project Resource 是项目内容的唯一目录

Project 内容统一使用以下稳定地址：

```text
project://<project>/context/notes/...                       项目笔记
project://<project>/context/resources/...                   通用页面、附件与原长期记忆
project://<project>/context/<genre>/...                     六文种长期文档
work://task/<task>/context/<document>                       一次 Task 的执行材料（不属于 Project）
```

原 Memory 功能没有删除，只是不再拥有独立 owner 和目录。搜索、正文读取、来源、可信度、Task 记录和知识提升
继续存在于 Project Resource/Work 用例中；迁移期 `memory://` 只作为读入兼容 ref，所有新返回和写入使用
`project://`。

`ProjectContextStorage` 负责项目授权、collection 路由和文档政策；OpenViking adapter 负责正文、目录、ETag、
回收与恢复。Work 的 `TaskContextApplication` 控制 Task Context 的生成、交接、完成门和归档只读规则。两者
共享 Project 边界，但 Resource 不拥有 Task 生命周期或 DAG。

## 2. 六文种与 Knowledge Promotion

Project 固定支持 product、design、adr、research、runbook、reference。revisioned `document_policy` 为每个
文种选择唯一目标：

- `project-resource`：中央 Project Resource，正文通过 Project Context API 读写。
- `project-git`：已确认 ProjectWorkspace 的 `docs/<genre>`，由目标机器上的 Agent 使用原生 Git 编辑。

业务 ref 始终保持 `project://<slug>/context/<genre>/<path>`。任一文种禁止两个目标双写；路由到 Git 时，
中心只返回 workspace、Machine 和相对路径，不代理或镜像正文。

Task 结果进入长期文档必须走 Project-owned Knowledge Promotion。Root Task 从自己的 Context 提交带来源的
候选；具备 Project administer 动作的成员审核。`project-resource` 目标在批准时原子写入；`project-git`
目标返回不可变 application manifest，Machine Agent 提交并回传匹配的 commit receipt 后才成为 applied。
Object DB 只保存状态、来源、策略版本与回执，不复制长正文。

## 3. Notebook 保持独立 Authority

Notebook 对外提供 metadata、search、read、capture、trash 和 Git sync，适配人的外部 Markdown/Git Vault。
它在 Cockpit 中属于 Space 且只有一个入口；外部 Agent 可经公开 Notebook
[Role](../glossary.md#role) 操作，不形成第二棵树。

Notebook 与 Project Resource 不自动双写。需要沉淀时使用显式“复制/沉淀到 Project”动作并留下来源 ref。
未来可以更换 adapter，让 Notebook 使用统一目录 renderer，但在完成 Vault/Git 恢复等价验证前不搬动权威。

## 4. 授权、渐进披露与恢复

- Project 与 Task 内容只接受当前 principal 对相应 Project 的 live 授权；Tenant 管理员没有正文旁路。
- Agent 和 Cockpit 先列目录/索引，再按需读取正文；不得把全部 Project、Task Context 或 Notebook 预装进 prompt。
- Project 搜索只查询已授权子树，命中后的正文读取再次通过 owner API。
- 单文件写入、byte budget、路径穿越、隐藏目录、CAS 和 archived 只读规则在服务端执行，前端不推导权限。
- OpenViking 备份覆盖 Project Resource 源字节、空目录、metadata 与 trash；Notebook、Project Git、SQL 和
  Provider Home 使用各自恢复合同。恢复必须在隔离目标完成公开 readback 后才能激活。

完整执行与提升合同见 [`10-application/context.md`](../10-application/context.md)。

代码锚点：`oc_app/modules/project/context_storage.py:1`、
`oc_app/modules/project/adapters/content_storage.py:1`、
`oc_app/modules/project/adapters/task_context_storage.py:1`、
`oc_app/modules/project/adapters/resource_search.py:1`、
`oc_app/modules/project/application/knowledge_promotion.py:1`、
`oc_app/modules/work/application/task_context.py:1`、`storage/providers/openviking/operations.py:1`、
`oc_app/modules/notebook/application/service.py:1`。
