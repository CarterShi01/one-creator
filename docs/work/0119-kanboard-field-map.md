---
doc: report
title: ADR 0119 Kanboard field map
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_0119
report_kind: review
harvest: ["design: WorkItem and WorkExecution own Kanboard semantics"]
---

# ADR 0119 · Kanboard field map

| OC Card semantic | Kanboard authority | Adapter rule |
|---|---|---|
| board | Project `name=<project>/<unit>` | one WorkItem board per Project |
| id/title/body | Task id/title/description | IDs remain opaque strings |
| triage/todo/ready/running/blocked/done | Task column + `oc_status` metadata | `ready` is still derived from links and dependency completion |
| depends_on | internal Task Link `is blocked by` | topology is read from links, not copied JSON |
| assignee/skills/created_by | Task metadata | preserves routing and bind-root idempotency |
| run_id | Task metadata | Prefect flow UUID; Prefect state is the execution authority |
| autonomy/tool policy/acceptance | Task metadata | JSON values round-trip without schema loss |
| HITL request/resolution | Task comments | human-readable projection; Prefect `Paused` is authoritative |
| archived | Task `is_active=0` | only explicit cancel/archive closes a Task; Done stays active in Done column |

Kanboard `updateTask` has no version/CAS argument. Atomic claim is therefore a
short Prefect global-concurrency transaction (`oc-work-claim`): lock, re-read
derived Card state, move to running and persist the flow UUID, then release.
