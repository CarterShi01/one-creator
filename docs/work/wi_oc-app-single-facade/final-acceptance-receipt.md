---
doc: report
title: OC App single-facade final acceptance receipt
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_oc-app-single-facade
report_kind: acceptance
harvest:
  - "design: OC App single facade, Runner, Distribution and External ownership are reconciled in current canon"
  - "none: executable regression evidence remains in repository tests and verification gates"
date: 2026-08-24
plan: ../../briefs/oc-app-single-facade-internal-runtimes-implementation-plan.md
---

# Final acceptance receipt

## Accepted topology

- `oc-app:8932` is the sole OC business Host and serves MCP plus the approved REST route set from one compiled
  Contexture application.
- Account owns browser sessions, Hand/bootstrap/Runner credentials, project visibility and immediate revocation.
- Panel and Gateway use one `OC_APP_BASE_URL`; the public side holds no OC business fallback or asserted identity.
- Runner is an outbound-only Worker. It uses Account machine credentials and idempotent OC App REST; it publishes
  no service and imports neither OC App domains nor persistence.
- Hermes Agent Runs are an OC App integration, distinct from automated Runner/Prefect execution.
- Distribution supports fresh pre-MCP join, repair, content-addressed artifacts and offline leave through the same
  OC App Host. Generated packages register only `${OC_APP_BASE_URL}/mcp` and carry no Team/Profile business copy.
- Prefect and Kanboard remain private execution engines without host ports. `oc_adapter`, `core_edge`, Cockpit
  Backend, standalone Account/Distribution Hosts and Runner relay are removed.
- `external/` is a fail-closed catalog of ten required/optional runtime dependencies. Planned entries moved to
  roadmap; first-party content policy, DMZ code and notebook/storage operations moved to their owners.

## Verification evidence

All commands below passed in this worktree:

```text
PYTHONPATH=. .venv/bin/python tools/verification/agent_interface_gate.py offline
  PASS — Contexture 58 Roles / 48 Skills / 199 Tools; OC App, Account, Distribution,
         Runner, Hermes, Panel, package, dependency, External and final-architecture gates

PYTHONPATH=. .venv/bin/python distribution/tests/selftest_native_install.py
  PASS — Claude Code, Codex and Hermes native apply/no-op/strict validation

PYTHONPATH=. .venv/bin/python runner/tests/integration/test_prefect_durable.py
PYTHONPATH=. .venv/bin/python runner/tests/integration/test_prefect_main_flow.py
  PASS — worker termination, durable HITL resume and no side-effect replay

isolated Kanboard v1.2.53 + Prefect 3.8.3 integration fixtures
  PASS — Task links/metadata/HITL/atomic claim and Cockpit read-model parity

npm --prefix cockpit/gateway run smoke
  PASS — 43/43
npm --prefix cockpit/panel run smoke
npm --prefix cockpit/web run build
  PASS

docker compose config --quiet
docker compose -f cockpit/docker-compose.yml config --quiet
docker compose -f docker-compose.yml -f external/connectors/langbot/docker-compose.langbot.yml \
  -f external/connectors/rsshub/docker-compose.rsshub.yml config --quiet
  PASS with validation-only placeholder secrets

OC_DOC_LIFECYCLE_STRICT=1 python3 docs/adr/scripts/validate-adr.py
  PASS — 97 ADR/design/work records; four non-blocking archived-research suggestions
```

Account tests include Runner project scope, migration of visible-project claims, credential revoke and Account
suspension. Runner REST tests include wrong-project denial, same-key/different-body denial, durable replay and
stale-pending crash recovery.

## Port cutover and rollback rehearsal

An isolated OC App was bound to loopback `127.0.0.1:8932` with a temporary Storage root and test Account token.
The live checker verified exactly four Contexture protocol tools, all Claude Code/Codex/Hermes/Runner release
digests, bootstrap launcher stamping and artifacts. The process was stopped, loopback health was confirmed closed,
then the same build was restarted on `8932` and the complete live check passed again.

The rehearsal did not restart or reconfigure the separately running Tailnet/production deployment and did not
change any real external service credential, image or data volume. Production rollout remains an explicit deploy
operation; this receipt validates the committed topology and rollback procedure without widening deployment scope.
