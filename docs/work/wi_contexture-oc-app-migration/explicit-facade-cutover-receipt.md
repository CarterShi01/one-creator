---
doc: report
title: Explicit facade cutover receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_contexture-oc-app-migration
report_kind: acceptance
harvest: ["design: typed OC App controllers replaced the legacy reflection facade"]
---

# Explicit facade cutover receipt

Date: 2026-08-22

## What has cut over

The public Brain MCP write surface no longer dispatches a tool name through
`citizen_reflect` or an old domain Manager.  Every supported mutation is a
typed controller facade that calls the matching `oc_app` use case through
`brain-mcp/app/oc_app_bridge.py`; Brain retains principal resolution,
approval-binding consumption, audit, and host-runtime ports.

| Domain | Explicit public mutations |
| --- | --- |
| Goal | `goal_upsert`, `area_upsert`, `focus_update`, `goal_context_update` |
| Project | `project_upsert`, `project_components_update`, `project_context_update` |
| Project Intent | `project_intent_create`, `project_intent_patch`, `project_intent_link`, `project_intent_accept`, `project_intent_reject`, `project_intent_archive`, `project_intent_supersede` |
| WorkItem | `workitem_create`, `workitem_update`, `workitem_accept`, `workitem_cancel` |
| Team | `team_upsert` |

Stable read resources are also explicit: Goal, Project, Project Intent,
Team, and WorkItem resource registrations read through `oc_app`.  The former
direct resource modules remain only as compatibility imports for offline
parity tests, and now dispatch URIs explicitly rather than using reflection.

## Reflection disposition

`citizen_reflect` has no import in `brain-mcp/app/`, `brain-mcp/domains/`, or
`brain-mcp/usecases/`.  It remains only in test modules and in its own legacy
implementation so that old declaration behavior can be compared while the
top-level source roots are still retained.  It is therefore not an application
runtime mechanism and must not be used for new tools, resources, or writes.

The production WorkItem root saga now writes and transitions through the
`oc_app` aggregate. Legacy `WorkItemManager` wiring remains only inside the
explicit isolated differential-test seam. It is a named retirement dependency,
not a hidden public route.

The former production-root imports in `app/action_session.py`,
`domains/work/runner_policy.py`, the WorkItem acceptance use case, and the
fixture builder have been cut over to `oc_app`.  The wider deletion audit still
finds delayed imports in WorkItem Saga compatibility code and legacy
appliers/wiring.  They remain active retirement dependencies; only test
differential imports may remain when a source root is proposed for deletion.

## Evidence recorded at cutover

- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/app/declare_api.py` — 5/5.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_project_intent.py` — 20/20.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_disclosure_resources.py` — 39/39.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_owner_body_resources.py` — 25/25.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_workitem_root.py` — pass.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_workitem_api.py` — pass.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_ledger.py` — 43/43.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_layering.py` — 59/59.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_architecture.py` — 10/10.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_goal_project_object_context.py` — 27/27.
- `PYTHONPATH=brain-mcp:. uv run python brain-mcp/tests/selftest_mounts.py` — 44/44.
- Deployed Brain endpoints `:8932` and `:8933` each list 131 MCP tools after
  removing their `goal/` source mount.
- The same deployed endpoints each list 131 tools after removing their final
  `project/` source mount. WorkItem document/Artifact contracts now come from
  `oc_app`; legacy Manager binding is isolated to explicit test wiring.
- `bash brain-mcp/run-selftests.sh` — all green after the Goal source-mount
  removal and WorkItem authority/root-saga cutover.

## What this does not authorize

This receipt does **not** authorize deleting `goal/`, `project/`, `team/`,
or `project/workitem/`, nor any other legacy first-class root.  Deletion still
requires every gate in `terminal-retirement-inventory.yaml`: canonical-truth
transfer, all consumer routes, replacement receipts, a no-import/URI audit,
and a completed soak.  In particular, legacy Manager direct-compatibility
calls and test differential oracles must be retired or rewritten before their
source roots become deletion candidates.
