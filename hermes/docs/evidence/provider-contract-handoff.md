# Historical Hermes provider contract test handoff — 2026-11-06

## Scope
- Worktree: one-creator-hermes-separation-20261105.
- Changed 9 existing test/fixture files, added provider-observations.spec.ts, and preserved 7 original files as non-runnable .txt archives under hermes/ui/legacy/tests.
- Existing files: ui-contract/{smoke,layout,a11y,release-quality}.spec.ts, ui-contract/fixtures.ts; e2e-system/journeys/{automation/cron-lifecycle,direction/project-materials,information/triage-lifecycle,mobile/mobile-control}.spec.ts.
- No product source, Panel, runtime, backend, system stack, or other Hermes changes. No commit, push, deployment, production action, browser launch, or browser execution.

## Coverage changes
- Smoke: 78 -> 69 top-level tests. Nine dedicated native-chat/SSE/speech/session-control tests were archived, not skipped. Five affected scenarios were replaced; 64 original titles remain.
- Of the retained titles, only Messages identity, Notebook Provider entry, and Team Skill-pack setup changed. Other retained blocks compare equal after whitespace normalization.
- Added four Provider tests: empty independent use; unreachable != empty and retry; Notebook opaque context across refresh; degraded/stale/partial agent-reported observations with no start authority.
- Layout and both viewport axe scenarios now target generic Provider observations rather than the removed native chat UI.
- Automation tests cover reported/read-only intent and empty Provider behavior without fabricated action receipts.
- Team create asserts record persistence through POST /api/team/ops/acquisitions and absence of fixed-agent start/assistant requests.
- System J02 preserves Project context without writing Authority; J14 tests mobile generic Provider navigation; J15 covers no-Provider automation; J06 checks Information owner/unavailable processor without fake run or delivery.
- Information configured-processor UI fixtures remain as generic external-agent coverage; unrelated Project/Work/Team/Knowledge scenarios remain active.
- Active TypeScript files in the two allowed directories contain no Hermes reference.

## Verification
- Product tsconfig.app TypeScript compile: PASS.
- TypeScript syntax transpilation: PASS, 31 test/support files, zero syntax diagnostics.
- Playwright UI discovery: PASS, 184 tests in 10 files.
- Playwright system discovery: PASS, 13 tests in 13 files.
- Discovery used OC_NEXT_EXPECTED_REVISION=local-test-discovery-only; no release provenance or deployed revision is implied.
- Expanded strict test typecheck: NOT GREEN, 13 diagnostics versus 14 with preserved original sources. Normalized diagnostic comparison found no newly introduced diagnostic. Existing errors include fixture inference, optional strings, browser .ts imports, and Project intent unions; they were not suppressed in product/test files.
- Editor diagnostics: no errors reported for the two changed test directories.
- Scoped git diff --check: PASS. All seven archive byte counts and SHA256 hashes match the captured originals.
- Browser behavior, screenshots, axe results, and running system journeys: NOT VERIFIED. Discovery/compile do not establish runtime success.

## Reproducibility
- Validation snapshot/logs: /tmp/oc-ui-contract-review-20261106.
- Node 22 cache: /tmp/oc-ui-node-22/bin.
- Dependencies reused from /tmp/oc-product-ui-separation-20261105/cockpit/web-next/node_modules; no dependency install in the worktree.
- Logs include source-tsc.log, ui-list-final.log, system-list-final.log, expanded-tsc-final.log and expanded-tsc-baseline.log.
- Archives retain complete original mixed-purpose files for evidence. They are historical snapshots, not a second executable suite.
