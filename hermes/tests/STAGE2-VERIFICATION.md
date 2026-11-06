# Stage2 offline verification — 2026-11-06

Scope: independent Hermes source ownership and OC product isolation. No live
deployment, actual Home migration, production credentials or model execution.

| Check | Result |
| --- | --- |
| Product source/import boundary | PASS; 749 product Python files, 75 external Python files, 212 production UI modules |
| External-Agent Core-exit closure gate | PASS; 11 Core declarations, 11 composition sources, 23 external-owner assets |
| Product artifact source gate | PASS; source boundary, contract, OC App and installer checks |
| Product staging/deployment verification runner | 5/5 PASS; repo-less Application and catalog exercised |
| OC/storage owned verification runner | 13/13 PASS; no Hermes imports, including a real Hermes-source-absent Application and public HTTP |
| Core generated runtime | All six artifacts match |
| Native mock regression | 58/58 PASS; includes direct-dependency state copy, safe link topology and 13-service ownership |
| Standalone source/build fixtures | 4/4 PASS; fresh locked upstream patches/native ledger and real SQL receiver separately PASS |
| Hermes owner runner | 9/9 groups PASS, including public-MCP, reported outbox/domain and generator ownership |
| Real-browser product journeys | 11/11 PASS in Chromium, including task lifecycle, project resources and mobile boundaries |

The current snapshot replaces earlier intermediate Stage2 counts. Source
isolation and generated files were checked after moving the remaining
Assistant/HTTP/Team/Profile and Assistant-only speech/model relay assets under Hermes ownership. No import-boundary
exemptions were added.

The public MCP rejection trace for a terminal Run transition is an expected
negative case, not a failed test. Slow local HTTP startup used the explicit
OC_TEST_STARTUP_TIMEOUT=180 override; the default timeout remains unchanged.

The real-browser suite completed locally. Extended legacy test TypeScript
diagnostics remain outside the passing product compile. No actual Docker image,
multi-architecture runtime, UID/volume, HTTPS, ordinary live identity, real
model or day-to-day scheduling acceptance is claimed by this offline receipt.
Those checks belong to the deployment owner; see the
[deployment runbook](../docs/deployment.md).
