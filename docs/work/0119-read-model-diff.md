---
doc: report
title: ADR 0119 read-model reconciliation
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_0119
report_kind: qa
harvest: ["design: Cockpit reads execution state only through the OC App facade"]
---

# ADR 0119 · Gate-5 read-model reconciliation

The production Backlog authority contained zero Projects/Cards before cutover,
so the historical migration set was empty. The reconciliation therefore used
the Gate-0 frozen response shape plus a live Kanboard graph containing `done`,
`running`, `blocked`, a dependency link, a Prefect flow UUID and one HITL
comment.

`runner/tests/integration/test_kanboard_read_model.py` compares every Cockpit
board field (`columns`, card brief, run projection, truncation, cursor and
pending request). The observed diff is zero. The test Project is deleted in a
`finally` block; production Kanboard remains empty after the check.

Writes now go directly to Kanboard. There was no non-empty legacy Card dataset
that needed a dual-write observation window; existing WorkItems remain intact.
The rollback boundary is the pinned SQLite volume plus the Git/deployment
revision, not a second live writer or a dormant backend switch.
