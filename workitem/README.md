# `workitem/` — WorkItem business contract

> 🧭 Architecture and current state: [`docs/design/workitem-execution.md`](../docs/design/workitem-execution.md).
> This file is the local operating surface only.
<!-- design-ref: workitem-execution -->

WorkItem is one complete business change with shared Context and one overall
acceptance boundary. It may span multiple Hermes Cards, Roles, Hands, and Runs.
It is not an alias for Task and does not own a second Task/DAG/Run state machine.

| Path | Purpose |
|---|---|
| `core/workitem.schema.json` | WorkItem manifest shape |
| `core/artifact-index.schema.json` | Named formal deliverables and refs |
| `core/labels.yaml` | Controlled business-classification values |
| `api.py` | Public read/validation boundary |
| `compile/gen_contracts.py` | Generate the target-neutral machine contract |
| `.gen/contracts/workitem-contract.v1.json` | Deterministic Cockpit-facing contract |
| `templates/single/` | Work Unit document templates |
| `workitem-ops/validate_workitems.py` | Contract and manifest validation |

Instance locations are deliberately outside this declaration module:

- business index and Hermes binding — authoritative in `$HERMES_HOME/oc.db`
  (ADR 0097, `workitem` table); write-time exported to
  `$HERMES_HOME/projects/<project>/workitems/<id>.yaml` (backup format, not the
  source of truth — see [`docs/design/runtime-storage-plane.md`](../docs/design/runtime-storage-plane.md));
- shared Context and deliverable bodies:
  `<project>/docs/work/<id>-<slug>/`;
- local Task/DAG/Run truth: Hermes Kanban.

Validation:

```bash
python workitem/workitem-ops/validate_workitems.py --selftest
python workitem/compile/gen_contracts.py --check
python workitem/workitem-ops/create_context.py --check
```
