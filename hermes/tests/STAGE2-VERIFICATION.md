# Stage2 offline verification — 2026-11-06

Scope: independent Hermes source ownership and OC product isolation. No live
deployment, actual Home migration, production credentials or model execution.

| Check | Result |
| --- | --- |
| Product source/import boundary | PASS; 774 product Python files, 72 external Python files, 217 production UI modules |
| Product artifact negative/positive tests | 38/38 PASS |
| Product staging/deployment verification runner | 5/5 PASS; repo-less Application and catalog exercised |
| OC/storage owned verification runner | 16/16 PASS, including a real Hermes-source-absent Application and public HTTP |
| Product entrypoint runner | 7/7 commands PASS after correcting CRLF handling in the whitespace command |
| Core generated runtime | All six artifacts match |
| Native mock regression | 56/56 PASS |
| Standalone source/build fixtures | 4/4 PASS; fresh locked upstream patches/native ledger and real SQL receiver separately PASS |
| Independent UI | 9/9 tests, typecheck, build and six independent checks PASS; 16 archived files hash-validated |
| Root E2E inventory | 4/4 offline tests PASS; 15 journeys/69 cases retained, 13/63 executable and 2/6 retired |

The central serial run initially passed five of six groups; only its final Git
whitespace command rejected CRLF as trailing whitespace. All functional commands
had passed. The entire entrypoint runner was then rerun successfully with
process-local CRLF recognition; real trailing-space/tab checks remain enabled.
Source isolation and generated files were checked again after deleting one-shot
archive/audit helpers. No import-boundary exemptions were added.

The public MCP rejection trace for a terminal Run transition is an expected
negative case, not a failed test. Slow local HTTP startup used the explicit
OC_TEST_STARTUP_TIMEOUT=180 override; the default timeout remains unchanged.

Browser cases were collected, not executed. The local browser lacks
libnspr4.so. Extended legacy test TypeScript diagnostics remain outside the
passing product compile. No actual Docker image, multi-architecture runtime,
UID/volume, HTTPS, ordinary live identity, real model or day-to-day scheduling
acceptance is claimed. Those checks belong to the deployment owner; see the
[deployment runbook](../../docs/runbooks/hermes-mock-deployment.md).