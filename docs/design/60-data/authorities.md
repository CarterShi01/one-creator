---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "OC 只保存自身业务数据和 Task/Prefect/Session 引用；外部系统保留原始状态。"
canon_ref: data
last_reconciled: "2026-08-30"
owns: [object-db, external-authorities]
---

# 数据权威

| 数据 | Authority | OC 是否复制 |
|---|---|---|
| Project、Goal、Team、权限 | OC Object DB / 声明文件 | 原始数据 |
| Task、状态、评论、DAG | Kanboard | 否 |
| flow、retry、pause、timeout | Prefect | 否 |
| Agent、Host、Harness、Session、transcript、usage | Omnigent | 否 |
| Task ↔ Session | OC `task_session_binding` | 只保存 ref |
| Task revision ↔ Prefect flow ↔ Session binding | OC `automation_attempt_binding` | 只保存 ref |

`state/oc.db` 的共享 SQLite schema 不允许模块绕过 Repository join 私有表。两张自动化关联表
通过 Project 外键约束作用域，但不保存 Task 或 Session 生命周期。实时用量由 Omnigent 查询后返回，
不会成为 OC 累计账本。

Memory、Notebook、Provider Home 等仍按各自 owner 与 Storage Catalog 的 custody 规则管理。
旧 WorkItem、WorkPlan、Execution、Runner、Work Unit 表不再创建，现有测试数据可直接删除。

代码锚点：`oc_app/platform/persistence/object_db.py`、`hands/task_sessions/repository.py`、
`automation/repository.py`、`storage/core/layout.yaml`。
