---
doc: report
title: OC App single-facade P4 Hermes Agent Run receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_oc-app-single-facade
report_kind: acceptance
harvest: ["none: intermediate Hermes Agent Run evidence retained for final acceptance"]
date: 2026-08-24
baseline_commit: d8de94a1f17d525bc0ba5c1bf217ef512c42ca83
plan: ../../briefs/oc-app-single-facade-internal-runtimes-implementation-plan.md
---

# P4 Hermes Agent Run receipt

## Implemented

- Interactive Hermes provider transport and replayable run journals now live
  under `oc_app/integrations/hermes`, separate from automated Runner/Prefect.
- The unified Host owns `/v1/agent-runs` create/read/events and
  cancel/approval/clarify/message controls.
- Every route authenticates through the shared OC App verifier. The creating
  principal, allowed projects and action target are stamped into provider
  metadata and the bounded local journal.
- Reads and controls are owner-fenced. After an OC App process restart,
  ownership may be reconstructed only from provider metadata previously
  stamped by OC App; absent or mismatching metadata fails closed.
- Partner project targets are checked against Account-derived project claims.
  Non-project targets require founder scope.
- Approval handles remain replay-fenced, and the relay remains the sole
  consumer of Hermes' single-consumer SSE stream.
- Panel's Agent Run client prefers `OC_APP_BASE_URL` and uses the caller's
  opaque Account session. It sends no asserted principal header on this path.
- The old `oc-runner-relay` remains only as deployment rollback compatibility
  until P11; automated Runner code was not moved or modified in P4.

## Verification

```text
uv run python -m oc_app.tests.check_hermes_run_integration
  PASS — start, normalized status, owner isolation, project isolation,
  approval replay fencing and restart metadata recovery

uv run python -m oc_app.tests.check_single_facade_host
  PASS — unauthenticated Agent Run route rejected by the unified Host

npm --prefix cockpit/panel run build
  PASS

uv run python -m oc_app.tests.check_panel_single_facade
  PASS — Account session and unified Panel path remain valid

uv run python runner/tests/selftest_agent_relay.py
  PASS — old rollback relay contract remained green at the P0 baseline
```

No live Hermes provider run was started by this source migration receipt.
Provider-live create/events/control parity remains a required pre-cutover gate.
