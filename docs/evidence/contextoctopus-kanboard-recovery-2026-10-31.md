# ContextOctopus Kanboard Work recovery evidence

Date: 2026-10-31

Language: English is authoritative

## Accepted owner boundary

The Personal release has three independent business-data recovery owners:

- `oc-owned`: ContextOctopus SQL and explicitly selected local files;
- `kanboard-owned`: Kanboard Work SQLite state and uploaded attachment bytes;
- `openviking-content`: Project, task-context, and Expert content.

Kanboard cache, debug logs, provider plugin code, image-local TLS material, and
API credentials are not Work business content. The Personal Compose contract
does not persist the upstream image's separate plugin or SSL volumes. This
evidence does not claim those materials are recoverable.

## Executed evidence

`ops/tests/selftest_kanboard_recovery.py` creates a representative Work SQLite
database and a binary attachment, captures the exact reviewed source selection,
verifies the bundle against its manifest hash, restores to an absent directory,
and reads back the task fields and attachment bytes. Both tests passed.

The complete 37-test Ops recovery suite passed after `kanboard-owned` became a
required `automation/work` owner. This preserves encrypted publication,
retrieval/decryption verification, source-loss restore, lock, receipt,
compatibility, failure-isolation, and no-secret-output behavior for existing
owners.

`deployment/tests/selftest_deployment.py` passed with a three-owner immutable
Personal release, fixed recovery bindings, and the Kanboard ownership-handoff
command. `deployment/tests/live_personal_maintenance.py` passed on the isolated
`l3-host` Docker machine: all five services stopped with clean exit evidence,
the Kanboard bind handoff ran, and all five services returned healthy/running.
The Personal image/runtime validators and focused Ruff checks also passed.

## Remaining gate

Owner restore is still deliberately isolated. It does not start a candidate
runtime, query Project/Work/Expert behavior, overwrite live data, or authorize
cutover. Those runtime-specific business probes and the explicit reversible
cutover protocol were subsequently live-verified and the
`restore-business-probes` blocker was closed in
`contextoctopus-personal-restore-cutover-2026-10-31.md`.
