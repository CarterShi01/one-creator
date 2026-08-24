---
doc: report
title: ADR 0119 production deployment receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_0119
report_kind: acceptance
harvest: ["design: execution engines and custody are reflected in current OC App design"]
---

# ADR 0119 · production deployment receipt

- Images: `one-creator/oc-runtime:0119`, `kanboard/kanboard:v1.2.53`.
- Internal services: `oc-prefect:4200` and `oc-kanboard:80`; neither publishes a host port.
- SQLite custody: `${OC_STORAGE_ROOT}/prefect` and `${OC_STORAGE_ROOT}/kanboard` on the core host's local filesystem.
- Runtime pins: Prefect 3.8.3, Kanboard client 1.1.8, Kanboard server 1.2.53.
- Adapter size: 555 physical lines across `oc_adapter/*.py` (Gate-6 limit: 600).
- Historical migration: Kanboard had zero projects at cutover, so no Card was
  transformed. Existing WorkItem records remain intact; bindings whose legacy
  board no longer exists project as unavailable rather than fabricating cards.
- Gate-3: production flow paused, worker was terminated, flow resumed and completed; the ACP run was started exactly once.
- Gate-4: live Task links, metadata, comments and serialized concurrent claim passed.
- Gate-5: Cockpit board/pending read-model field diff was zero.
- Production hardening: each project deployment has `CANCEL_NEW` concurrency 1,
  durable results use the Runner-owned Prefect storage path, and Cockpit resolves
  the live Kanboard catalog once instead of probing historical WorkItem bindings.
- SQLite observation: Prefect 3.8.3 can emit a transient `database is locked`
  retry from its internal `mark_deployments_ready` background job while a flow
  state is committed. The next heartbeat succeeds and deployments stay `READY`;
  no flow failed. Global ACP flow concurrency is 1 to minimize writer pressure.
- Regression: all ADR-0119 gates and Runner suites pass. The broad OC App sweep
  remains at its pre-cutover baseline (48/52); the four unrelated stale checks
  are Activity's removed legacy import, old Team root refs (two checks), and
  Desk's old `data` argument.

The Kanboard PHP UI and Prefect UI are not exposed. Cockpit remains the only OC
board surface. Prefect/Kanboard healthchecks are mandatory dependencies of the
OC App/Runner deployment.
