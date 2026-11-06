# Historical product / Hermes separation handoff

Productsite, Console and Workspace do not depend on a default assistant. The old chat route and
Notebook agent deep link now render generic Provider observations, not a native transcript proxy.
No provider, an unavailable observation service, and partial/stale reports are different UI states.

## Main OC App assembly must synchronize

- Keep authenticated `GET /v1/resident/providers` and `GET /v1/resident/connections?limit=500`.
  Panel projects these into `GET /api/resident/connections` using the existing Resident DTO.
  No-provider returns successful empty `providers`/`connections` arrays with `partial=false`.
  Reported offers, refs, control mode, observations and freshness must not contain native source UI.
- Default Resident adapters must be empty/reported, not implicitly constructed Hermes adapters.
  `agent-reported` providers have no fabricated start/pause API. Existing automation controls are
  enabled only for explicit `api-managed` metadata plus declared supported actions.
- Keep Information events, history, triage, delivery, connections and ordinary business processing
  routes. `provider` and `processor.instance_id` can be null, or any configured external identity.
  `POST /v1/information/process` must choose an explicitly configured generic processor; no Hermes fallback.
  Its no-provider state must not be represented as a network outage or an automatically queued run.
- `POST /v1/team/ops/acquisitions` must persist a construction record without starting a fixed assistant.
  Product UI no longer invokes `acquisitions/start` or Team assistant session/run/control endpoints.
  Preserve Task, Team drafts/review, capability construction and ordinary approval owner routes.
- Product Panel no longer imports native assistant relay. `/api/assistant/**`,
  `/api/notebook-assistant/**` and `/api/team/ops/assistant/**` are not product API contracts.
  Legacy compatibility may live on the independent mock facade, never the product default router.
- Distribution's product `ReleaseCatalog` excludes Hermes. Explicit legacy/mock consumers opt in with
  `include_mock=True`; preserve prior credentials, Home and legacy refs instead of migrating/deleting them.

## Environment and artifacts

Product needs its existing `OC_APP_BASE_URL`/tunnel authentication; no Hermes URL/key/engine variable
is added. Existing auth/official Home assembly is unchanged. External agents use common MCP credentials.
Mock uses separately built **dist-mock-hermes**, served at the dedicated authenticated facade origin,
with fixed relative `/api/assistant/**` requests (no OC origin, cross-origin API override or OC cookies).
Product **dist** has no conditional native chat branch. Neither this artifact
nor the mock-only CLI is included by the default client payload, product image or installer here.

Build evidence is generated only in `/tmp/oc-product-ui-separation-20261105`; no release or deployment.

## 2026-11-05 integration handoff to main agent

- Actual independent renderer has eight services, project `hermes-mock`, native service
  `hermes-agent`; the mock CLI now delegates directly to the real operator, never an old
  `docker exec` container/project. Runtime operations still require explicit confirmation/env file.
- Facade defaults to loopback **8788**, while the requested **8768** needs both
  `HERMES_MOCK_FACADE_PORT=8768` and exact `HERMES_MOCK_ORIGIN=http://localhost:8768`.
  For HTTPS use the actual dedicated HTTPS origin. Mount the absolute dist directory via
  `HERMES_MOCK_UI_DIST`. Root index output now agrees with facade `/ui/index.html`.
- Its API is Conversation only: capabilities/sessions/history/turns/run/status/events/stop/
  approval/steer. No Notebook/Team/speech/product principal endpoints. Native SSE is not
  the old normalized Panel schema; UI shows bounded raw native frames, no fake queue or
  unverified cursor replay. `context_ref` must not inject OC facts through this facade.
- **Main-agent action, not fixed here:** OC Windows defaults still force `claude` in
  `ShellLauncherRenderer.render_windows`, `DistributionService.windows_launcher` and their
  ports/facade declarations. Generic HTTP entry must choose MCP; explicit Claude/Codex paths
  must retain their adapters. Distribution's renderer default alone does not fix those callers.
- Main owner should migrate old generic Team profile/intent fallback tests away from Hermes.
  Do not remove ownership, permission, uninstall or old user-state preservation assertions.
  Distribution Architecture compatibility opts in explicitly; uninstall still checks all descriptors.

## Offline verification and limits

All Distribution selftest/check entrypoints except live native installation were executed,
including Agent adapters/catalog, common MCP bridge/registration, credentials, Codex lifecycle,
Architecture/runtime v2 and ownership uninstall. Default release CLI was actually rebuilt into
temporary runtime/Architecture directories; both exclude Hermes, freshness passes current data
and rejects corrupted manifests. Explicit Hermes applier tests retain native-mode skip.
Shell generic bootstrap executes MCP even with a fake Claude detector; pending/explicit selection
and compatibility credentials remain. Seven product-separation tests pass.

Full Panel **82/82**, frontend script tests **14/14**, lint, migration, production build,
mock build and strict mock TypeScript check pass. Compiled Panel transitive imports omit native
assistant modules; all emitted product JS bundles pass dedicated-signature scans. Real private
facade + actual TypeScript transport + fake native HTTP/SSE passes login cookie, wrong-Origin
rejection, root artifact, history, turn, raw stream, run status and stop.

No live native install/Docker/model/deployment ran. Browser rendering was attempted but cannot
launch because host `libnspr4.so` is absent; the HTTP/transport result is not browser certification.
Original 40-second bootstrap cold start timed out; diagnostic rerun at 180 seconds passed,
without changing the test's default threshold. Temporary cache uses actual canonicalization
vectors from adjacent Contexture source because the vendor checkout is not materialized.
No commit/push; unrelated Hermes/OC/ops changes are neither edited nor reverted.
