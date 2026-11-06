# OC/storage stage-two handoff

## Source changes

- Seven native adapters moved from OC to hermes/compat/oc_app: assistant,
  resident, schedule transport, system-job adoption, physical jobs,
  immediate execution and team usage. Relative imports/exports synchronized.
- Provider Home migration, path facade and migration fixture moved to
  hermes/compat/storage. Legacy Home backup recipe and archived CLI fixture
  also reside there; generic Desk backup no longer interprets native files.
- Resident adapter, transport and usage-boundary tests moved to integration.
  Historical provider-contract assertions split from generic topology test.
- OC public HTTP tests use an independent test-only MCP client. The actual
  Hermes sender/outbox suite is explicitly selected here, not default native
  discovery. Loopback servers bind port zero.
- Generic ownership, authorization, roles, sequence, terminal-state, public
  HTTP, ledger and Desk tests stay in OC/storage. Historical cursor values
  remain compatible. Notebook import no longer reads provider Home secrets.

## Historical verification (superseded by the consolidated run below)

- AST audit: oc_app -> hermes imports = 0; storage -> hermes imports = 0.
- Public HTTP: 3 tests PASS; product composition/receiver: 10 tests PASS.
- Resident surface, reports, Schedule domain and Catalog (43 checks): PASS.
- Account/Schedule: 14 tests PASS; Team/usage: 23 tests PASS.
- Doctor: 5 checks PASS; final file review: 7 tests PASS; Desk snapshot PASS.
- Full Application compilation PASS; actual Hermes sender/outbox: 4 tests PASS.
- Legacy job shaping and Resident adapter integration PASS.
- Hermes-import-denied subprocess: full Application plus public HTTP 3 tests
  PASS, including four MCP contracts and undeclared provider lookup rejection.
- Evidence: /tmp/oc-stage2-owned-ei8lbz4u, /tmp/oc-stage2-owned-6nvla__z,
  /tmp/oc-stage2-owned-oeh512zq; final absent-Hermes log in Windows temp
  oc-owned-absent-stage2-final.log. Initial failures fixed and rerun.

## Remaining integration responsibility

- Source/artifact gate and manifest paths belong to main/deployment agents.
- Historical migration CLI fixtures require reviewed legacy Catalogs; not
  claimed runnable against the product Catalog or independent native runtime.
- No production/Home access, commit, push or deployment performed. Git moves
  are staged renames; text edits/new files remain for main-agent consolidation.

## 2026-11-06 consolidation changes

- The stable OC runner always executes all 16 entries, with zero-based test
  IDs, per-entry exit codes/durations, results.json and summary.json. Numeric
  subset arguments no longer silently omit checks.
- IDs 13/14 now exercise native durable outbox and four-contract projection
  through public HTTP, not archived OC private adapter implementations.
- The absent-source fixture copies generic OC/runtime sources and pinned
  Contexture into a temporary checkout, actually removes its Hermes package
  directory, clears the original PYTHONPATH, and executes the unchanged full
  Application contract plus the three public HTTP tests. Its separate repair
  preflight passed: /tmp/oc-owned-absent-preflight-20261106.log.
- The first complete run at /tmp/oc-stage2-owned-jfknbnww was 15/16; its only
  failure was a stale fixture path to a nonexistent top-level team directory.
  That path is removed. Do not report that run as fully green.
- The full root and public-surface contracts were not reduced or edited.
  Stage-one source verification no longer inspects a neighboring Contexture
  repository: only the locked vendor/materialized source belongs to this tree.
- Final consolidated run: **16/16 PASS**, zero failures, complete=true,
  OC/storage Hermes import edges=[]; independently read back after exit.
  HEAD remains 1722e214. Contexture vendor remains
  27f20868fe74ed4ebe7807c2f5f65572301c8745, using the main checkout's .venv.
- Evidence directory: /tmp/oc-stage2-owned-c5z7jm3v. Full aggregate output:
  /tmp/oc-owned-full-protected-20261106.log. Machine-readable receipts:
  results.json and summary.json in that evidence directory; each ID below
  has its own `<id>.log` there.

| ID | Selected test | Result |
|---|---|---|
| 0 | oc_app.tests.test_resident_public_mcp | 3 tests PASS |
| 1 | oc_app.tests.test_product_provider_separation | 10 tests PASS |
| 2 | oc_app.tests.check_resident_surface | PASS |
| 3 | oc_app.tests.check_resident_reports | PASS |
| 4 | oc_app.tests.check_schedule_domain | PASS |
| 5 | storage/storage-ops/selftest_layout.py | 43 checks PASS |
| 6 | storage/storage-ops/selftest_account_schedule.py | 14 tests PASS |
| 7 | storage/storage-ops/selftest_team_usage.py | 23 tests PASS |
| 8 | storage/storage-ops/selftest_doctor.py | 5 checks PASS |
| 9 | storage/storage-ops/selftest_final_files_review.py | 7 tests PASS |
| 10 | storage/storage-ops/selftest_backup_snapshot.py | PASS |
| 11 | oc_app.tests.check_application_root | full Application PASS |
| 12 | hermes.tests.integration.test_resident_public_mcp | 4 tests PASS |
| 13 | hermes.tests.integration.check_reported_outbox | 1 test PASS |
| 14 | hermes.tests.integration.check_reported_domain | 1 test PASS |
| 15 | oc_app.tests.check_source_without_hermes | full Application + 3 HTTP tests PASS |

Additional strict topology check: PASS, evidence
/tmp/oc-owned-extra-topology-20261106.log. Targeted git diff --check and AST
validation pass. No commit/push/deploy, live data/model access or task-config
edits were performed. Compat and other owners' implementation paths were not
edited in this consolidation.