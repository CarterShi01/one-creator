---
doc: report
title: OC App single-facade P0 baseline receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_oc-app-single-facade
report_kind: acceptance
harvest: ["none: retained as the pre-migration baseline for the final acceptance receipt"]
date: 2026-08-24
baseline_commit: d8de94a1f17d525bc0ba5c1bf217ef512c42ca83
plan: ../../briefs/oc-app-single-facade-internal-runtimes-implementation-plan.md
---

# P0 baseline receipt

This receipt freezes the repository state before the single-facade migration.
It records actual commands rerun at `d8de94a1`; older deployment receipts are
context, not substitutes for these results.

## Current external route ownership

| Route | Current process | Current port | Target owner |
|---|---|---:|---|
| `/mcp` | `oc-app` | 8940 | unified OC App Host |
| generic `/v1/*` | `oc-cockpit-backend` | 8948 | OC App REST/read models |
| `/v1/account/*` | `oc-account-api` | 8941 | OC App Account routes |
| `/v1/agent-runs/*` | `oc-runner-relay` | 8970 | OC App Hermes integration |
| `/oc`, `/bundle/*` | `distribution` | 8950 | OC App Distribution facade |
| `/admission`, `/v1/hands*` | `distribution` | 8950 | OC App Account credential/admission |
| all paths above | `oc-private-edge` fan-out | 8932 | unified OC App Host directly |

`node core_edge/smoke.mjs` proves the nine current path-routing examples and
passed 9/9. This is a migration baseline, not approval to retain `core_edge`.

## Current client topology variables

The migration begins with these live topology leaks:

- `OC_APP_MCP_URL`;
- `OC_DISTRIBUTION_URL` / `OC_ADMISSION_URL`;
- `OC_COCKPIT_BACKEND_URL`;
- `OC_ACCOUNT_API_URL`;
- `OC_RUNNER_RELAY_URL`.

The target is one `OC_APP_BASE_URL`. Old variables remain only until their
own cutover phase; new generated configuration must not add another topology
variable.

## Contract evidence

### OC App and Contexture

```text
uv run contexture check
  PASS — 58 roles, 48 skills, 199 tools

uv run python -m oc_app.tests.check_runtime
  PASS — explicit safe transport/auth configuration

uv run python -m oc_app.tests.check_runtime_http
  PASS — authenticated MCP and concurrent principal isolation
```

### Account and Cockpit

```text
uv run python -m oc_app.tests.check_account_domain
  PASS — self/founder scope

uv run python -m cockpit.backend.selftest_snapshot
  PASS — fail-soft snapshot projection

npm --prefix cockpit/panel run build
  PASS

npm --prefix cockpit/gateway ci
npm --prefix cockpit/gateway run build
npm --prefix cockpit/gateway run smoke
  PASS — smoke 44/44
```

The Gateway checkout initially had no installed TypeScript compiler. `npm ci`
installed the lockfile-pinned local dependencies; the subsequent build and
smoke passed. No package manifest or lockfile changed.

### Runner, Prefect and Kanboard

```text
uv run python runner/tests/contract/test_tool_contract.py
  PASS — Contexture schemas, Kanban compatibility signatures, empty-flow and
  HITL golden responses remain frozen

uv run python runner/tests/selftest_release.py
  PASS

uv run python runner/tests/selftest_acp_driver.py
  PASS — one ACP implementation for all executors

uv run python runner/tests/selftest_routing.py
  PASS — 10/10

uv run python runner/tests/selftest_agent_relay.py
  PASS — 5/5
```

Live Prefect/Kanboard durability evidence remains recorded in
[`../0119-deployment-receipt.md`](../0119-deployment-receipt.md). P0 did not
claim that a new live deployment test was performed; those integration gates
must be rerun before Runner protocol cutover and final acceptance.

### Distribution

```text
python3 distribution/tests/selftest_v2.py
  PASS

python3 distribution/tests/selftest_native_install.py
  PASS

python3 distribution/tests/selftest_bundle_server.py
  PASS

python3 distribution/tests/selftest_uninstall.py
  PASS

PYTHONPATH=. uv run python distribution/tests/selftest_admission.py
  PASS — one-time owner-scoped credentials
```

These freeze planner/render/apply/no-op/doctor, deterministic packages,
native target validation, bundle routes, unknown-file protection, rollback,
uninstall and the identity seam that will later move to Account.

### Deployment declaration

```text
docker compose config --no-interpolate
  PASS
```

## Known baseline failure

```text
uv run python tools/verification/agent_interface_gate.py offline
  FAIL at oc-app-root
```

The failure predates implementation edits in this program. The frozen
`check_application_root.py` expectation still names old `team/*` refs, while
the compiled application now exposes `team/ops/*` and per-role foreign MCP
tools after the latest Team migration. The command passed `domain-layout` and
`contexture-application` before failing. Receipt:
`.oc/verification/20260824T092856Z-offline/receipt.json`.

This is not waived. It is classified as a stale baseline expectation and must
be reconciled with the current Team contract before the final gate can pass.
Until then, no later phase may cite the broad offline gate as green.

## P0 conclusion

The source baseline, route fan-out, topology variables and all component
contracts needed for the first additive Host phase are recorded. P1 may begin.
No port, service or client has been switched or removed by P0.
