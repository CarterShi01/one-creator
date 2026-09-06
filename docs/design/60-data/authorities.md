---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "OC 只保存自身业务数据和 Task/Prefect/Session 引用；外部系统保留原始状态。"
canon_ref: data
last_reconciled: "2026-09-07"
owns: [object-db, external-authorities]
---

# 数据权威

术语索引：[Host](../glossary.md#host)、[Object DB](../glossary.md#object-db)、[authority](../glossary.md#authority)、
[Storage Catalog](../glossary.md#storage-catalog)。

| 数据 | Authority | OC 是否复制 |
|---|---|---|
| Project、Goal、Team、权限 | OC Object DB / 声明文件 | 原始数据 |
| Task、状态、评论、DAG | Kanboard | 否 |
| Task 执行 Context 文档 | Memory / Storage Catalog `memory.task-context` | 原始 Markdown；不复制 Task 字段或 DAG |
| Project 长期记忆 | Memory `memory://project/*` | 原始 curated Markdown |
| Project 六文种（Desk） | 中央私有 Desk | 原始 Markdown；每文种单写 |
| Project 六文种（project-git） | 已确认 workspace 的原生 Git repo | OC 只保存 policy 并解析目标，不复制正文 |
| flow、retry、pause、timeout | Prefect | 否 |
| Agent、Host、Harness、Session、transcript、usage | Omnigent | 否 |
| Task ↔ Session | OC `task_session_binding` | 只保存 ref |
| Task revision ↔ Prefect flow ↔ Session binding | OC `automation_attempt_binding` | 只保存 ref |
| 向 Founder 的正式报告与解决轨迹 | OC `founder_signal` | 原始业务事实不复制，只保存有界摘要与 ref |

`state/oc.db` 的共享 SQLite schema 不允许模块绕过 Repository join 私有表。两张自动化关联表
通过 Project 外键约束作用域，但不保存 Task 或 Session 生命周期。实时用量由 Omnigent 查询后返回，
不会成为 OC 累计账本。

Memory、Desk、Notebook、Provider Home 等按各自 owner 与 Storage Catalog 的 custody 规则管理。Kanboard
只保存 Task meta 与 `context_ref`；`memory://` 的 scope/trust 区分 Task 执行记录和长期事实。

Founder Communication 是通信 authority，不是被报告事实的 authority。`producer_id + source_event_id` 唯一且
不可覆写；Task、Session、健康、Notebook 与外部内容仍必须回各 owner 查询。即使以后评估 V2，这个边界也不变。

代码锚点：`oc_app/platform/persistence/object_db.py:1`、`hands/task_sessions/repository.py:1`、
`automation/repository.py:1`、`oc_app/modules/memory/adapters/task_context.py:1`、
`storage/core/layout.yaml:1`。
