# Stage 2 UI / Distribution physical separation

Base: 1722e21498e7123d79ae062f7f4eb719d8b79f05, dedicated separation worktree.
No commit, push, deployment, model call or real user Home mutation performed.

## 2026-11-06 scoped closeout

- Nine retired dedicated UI/relay/DTO/journey modules now have `.txt` suffixes.
  Their historical imports are provenance only, never runtime exemptions. Generic
  Agent contracts remain in Cockpit. Actual source deletion was independently
  verified after the editing interface initially left duplicate originals.
- Vite rejects modules outside the UI package root at load time. The standalone
  verifier copies only Hermes UI + Hermes facade, installs the own lock, builds,
  proves a real external import is denied, restores/rebuilds, and exercises the
  real TypeScript transport against fake native HTTP. No browser/model was used.
- Independent result: `/tmp/hermes-ui-stage2-dukd44s7/results.json`, six PASS
  steps; sibling `*.log` files contain complete stdout/stderr. The expected
  root-denial build has a nonzero process exit and a passing negative assertion.
- Product result: `/tmp/oc-product-ui-separation-20261105/validation/results.json`:
  28 checks exit 0; one explicit native/Docker skip. Includes Panel, Node script
  tests, lint, migration, TypeScript/Vite product build and compiled boundaries.
- Final receipt: `/tmp/hermes-ui-final-audit-227bf57s/results.json`.
  `native-client.log`: 4 tests PASS. `all-releases.log`: 8 tests PASS, including
  every shipped product tar's dedicated-source/import boundary, both freshly
  generated profiles and stale-manifest rejection. Product stdout logs are copied
  beside the receipt. `staged.log`, `unstaged.log`, `untracked.log` and
  `final-owned-renames.log` record actual and disposable-index final rename state.
  The shared index was not updated; a future integration must stage the full
  coordinated tree, not commit only today's already-staged rename destinations.
- HEAD remains the base above. No commit/push/deploy or gate exception was added.

### Remaining / explicitly not claimed

- Source gate / Hermes compat reverse imports remain the main owner's scope;
  this receipt does not assert the repository-wide source gate passes.
- Retired browser expectations still occur in product `ui-contract` smoke/layout
  and older system journeys (direction/mobile/information). They are not covered
  by the Node script/compiled-output results. Do not claim full Playwright/system
  coverage or re-enable a private product chat surface to satisfy stale tests.
- Root e2e inventory references to moved J05/J13 need the main owner's coordinated
  retirement/update. Generated Panel role-map snapshots also retain historical
  Hermes descriptions; generic DTOs were not moved or runtime-exempted.
- Real native install, Docker, real model, browser rendering and actual user Home
  migration were not run. Client writes in tests affect temporary Homes only.

## Moves

- cockpit/web-next/mock-hermes/{main.tsx,transport.ts,index.html,README.md}
  → hermes/ui/ with independent package.json, package-lock.json and tsconfig.json.
- cockpit/web-next/vite.mock-hermes.config.ts → hermes/ui/vite.config.ts.
- cockpit/web-next/scripts/check-mock-facade.py → hermes/ui/scripts/check-facade.py.
- cockpit/web-next/src/query/assistant.{api,queries}.ts
  → hermes/ui/legacy/web/query/.
- cockpit/web-next/src/mobile-next/MobileResidentChatSurface.tsx
  → hermes/ui/legacy/web/mobile-next/.
- cockpit/web-next/src/surfaces/assistant/{chat-surface.tsx,assistant-state.ts}
  → hermes/ui/legacy/web/assistant/.
- cockpit/panel/src/assistant.ts → hermes/ui/legacy/panel/.
- cockpit/contract/assistant.ts → hermes/ui/legacy/contract/ (legacy DTO preserved).
- Two retired cockpit/web-next/e2e-system/journeys/assistant specs
  → hermes/ui/legacy/tests/ (original assertions preserved, not runnable coverage).
- distribution/apply/hermes_package_applier.py → hermes/client/package_applier.py.
- distribution/cli/oc-hermes-mock → hermes/client/oc-hermes-mock.
- distribution/targets/hermes.yaml → hermes/compat/distribution/targets/.
- distribution/.gen/releases/hermes{,-architecture}.{tar.gz,manifest.json}
  → hermes/client/releases/; unchanged archives verified against manifest SHA256.

## Dependencies and runtime boundary

UI runtime: react/react-dom 19.2.7 only. Dev: @types/node 24.13.2,
@types/react 19.2.17, @types/react-dom 19.2.3, @vitejs/plugin-react 6.0.3,
typescript 6.0.2, vite 8.3.5. npm ci installed 27 packages from its own lock.
No cockpit aliases, workspace/file dependencies or neighboring node_modules.
Legacy sources explicitly excluded from the build. Python client requires PyYAML;
facade protocol check additionally uses aiohttp from the existing Python environment.

Product renderer/catalog/descriptors/build no longer implement an external mock
target or include_mock option. Product package has no mock build command, private
chat relay, DTO, state reducer or query client. Generic credentials/engine aliases
and old installation metadata remain readable; external uninstall is refused
before resolving its Home. Independent native.py only registers public MCP with
explicit Home, preview default, conflict refusal and environment token references.
Compat uninstall removes only still-matching MCP keys with explicit confirmation
and exclusive backup; user config, sessions and ledger remain.

## Verification commands and results

Executed under WSL Ubuntu with Node 22 from /tmp/oc-ui-node-22/bin and the
existing one-creator .venv Python; no live native/Docker/model invocation.

- In hermes/ui: npm install --package-lock-only --ignore-scripts --no-audit
  --no-fund; npm ci --no-audit --no-fund; npm run typecheck; npm test;
  npm run build. PASS with independent lock, strict TypeScript and Vite output.
- Copied UI alone (excluding node_modules/dist) into
  /tmp/hermes-ui-standalone.jzsxdf; npm ci --no-audit --no-fund;
  npm run typecheck; npm test; npm run build. PASS without adjacent OC sources
  or dependency directories. This is build validation, not browser rendering.
- python -B hermes/ui/scripts/check-facade.py --http: PASS real TypeScript
  transport against temporary fake-native facade: static root, cookie,
  wrong-origin rejection, sessions/history, turns, raw SSE, status and stop.
- python -B hermes/client/test_native.py: final PASS, 4 tests covering public
  registration, native CLI preview/explicit apply/conflict/data preservation,
  explicit compatibility uninstall, both archived release hashes and apply/noop.
- bash hermes/client/oc-hermes-mock plan: PASS, 8 services, writes_state=false.
- With PYTHONDONTWRITEBYTECODE=1, PYTHONPATH=contexture-mcp:., and
  OC_TEST_STARTUP_TIMEOUT=180:
  python -B distribution/tests/run_product_separation.py: final PASS all
  28 checks, including generic distribution selftests, product separation,
  Panel, frontend lint/scripts/migration/build and compiled boundaries.
  Dedicated final receipt: ui-proof-final6.log and ui-proof-final6.err in the
  Windows temporary directory. Earlier notebook action declaration failure
  was corrected before this final green run.
- git --no-pager diff --check and diff --cached --check restricted to cockpit,
  distribution, hermes/ui, hermes/client, hermes/compat/distribution: no patch
  whitespace errors (Git emitted only CRLF normalization warnings).

## Integration handoff (outside this owner's write scope)

- Mock/runtime owner: set UI_DIST / HERMES_MOCK_UI_DIST to hermes/ui/dist,
  run npm ci and npm run build from hermes/ui, and update runtime/compose
  defaults. Facade default remains 8788; optional Vite development port is 8789.
- Main owner: update root documentation and root e2e coverage/migration
  manifests for J05/J13, which still name the two moved legacy journey specs.
  Mark retired assertions honestly or replace them with runnable public-provider
  contracts; archived files have obsolete support imports and are not executable
  browser coverage. This owner did not change root e2e files or claim that
  check-system-e2e/browser tests passed.
- Native Docker installation, actual user Home migration and browser rendering
  remain unexecuted. All mutating client tests use temporary Homes only.