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

1. 先读 `project/workitem/model.py`、`project/workitem/manager.py`、`project/workitem/core/workitem.schema.json`、`project/workitem/core/labels.yaml`。
2. 业务实例的创建、更新、验收、作废、关注点台账只走 WorkItem service 暴露的 mutation。
3. 协议变更后跑 `python3 project/workitem/workitem-ops/validate_workitems.py`。
4. 涉及上下文文档时同步跑 `python3 project/workitem/workitem-ops/selftest_workitem_docs.py`。

## 红线

- 不直接改 Storage 内的 `oc.db`，只走 WorkItem mutation。
- 不把 Backlog Card/DAG 或 lease/run-event 复制为 WorkItem truth。
- 验收必须锚到 Artifact Index 与 concern ledger,不能只写一段总结。
