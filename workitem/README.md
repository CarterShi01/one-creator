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
| `.gen/workitem-contract.v1.json` | Deterministic Cockpit-facing contract |
| `workitem-ops/validate_workitems.py` | Contract and manifest validation |

Instance locations are deliberately outside this declaration module:

- business index and Hermes binding:
  `$HERMES_HOME/projects/<project>/workitems/<id>.yaml`;
- shared Context and deliverable bodies:
  `<project>/docs/work/<id>-<slug>/`;
- local Task/DAG/Run truth: Hermes Kanban.

Validation:

```bash
python workitem/workitem-ops/validate_workitems.py --selftest
python workitem/materialize/compile/gen-contracts.py --check
```