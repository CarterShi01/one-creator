---
name: workitem-governance
description: "WorkItem 管理协议:按 workitem schema、mutation contract、验收与关注点台账管理业务工作项,不绕过 oc.db 与 WorkItem service。Trigger: 管理 WorkItem 协议 / workitem schema / 验收 / ledger / mutation contract。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [workitem, governance, schema, ledger, manager]
    related_skills: []
---

# workitem-governance

WorkItem truth 是 `$OC_STORAGE_ROOT/state/tenants/<principal>/oc.db` 的 `workitem` 表；
recovery export 是派生恢复格式，在线逻辑禁止回读。

## 流程

1. 先读 `oc_app/domains/workitem/models/`、`use_cases/`、`infrastructure/`；它们是 WorkItem 的业务模型、契约和持久化边界。
2. 业务实例的创建、更新、验收、作废、关注点台账只走 OC App WorkItem Role；MCP 和 Cockpit REST 共用同一 use case。
3. 协议变更后跑 `uv run python -m oc_app.tests.check_workitem_model`、`uv run python -m oc_app.tests.check_workitem_contract`、`uv run python -m oc_app.tests.check_workitem_use_cases`。
4. 涉及上下文文档时同步跑 `uv run python -m oc_app.tests.check_workitem_use_cases` 与 WorkExecution controller 自测。

## 红线

- 不直接改 Storage 内的 `oc.db`，只走 WorkItem mutation。
- 不把 Backlog Card/DAG 或 lease/run-event 复制为 WorkItem truth。
- 验收必须锚到 Artifact Index 与 concern ledger,不能只写一段总结。
