# M9 Workbench Center + Execution completion receipt

- Local completion: 2026-09-04 (Asia/Shanghai).
- Scope: Runtime resource center, Task-bound execution entry and the Cockpit/Omnigent ownership boundary.
- Delivery state: implementation and local acceptance complete; included in unified public candidate `m12-20260904a`.
- Product decision: Next owns context, routing, availability and recovery. Omnigent owns terminal, files, transcript,
  diff and all work performed inside the Provider frame.

## Delivered behavior

- Runtime Center composes Project, Runner, Hand, Agent and Host into one source-aware resource index. Search, type
  filters, stable `runtime_resource` deep links and a bounded 250-row reveal keep large sets inspectable.
- Project automation/workspace and Runner create/state changes stay behind explicit preview/confirmation and expose
  Authority receipts. Unknown or unavailable sources are not presented as healthy.
- Execution keeps Task/project/origin context in a Cockpit-owned header, validates the independently hosted Provider
  origin and opens only a credential-free HTTPS session URL in production.
- Omnigent SSO initiation/return, slow load, unavailable, retry, reload, independent-open, focus enter/exit and Task
  return states are explicit. Cockpit does not proxy or recreate the Provider's terminal/files/transcript/diff UI.
- The Provider frame is constrained to declared clipboard/fullscreen permissions and a sandbox that permits the
  Provider's forms, scripts, popups and downloads without granting top-navigation authority.
- Both Workbench Surfaces are lazy-loaded; all 25 catalogued product Surfaces now have real Next support and none
  retain a Legacy UI handoff.

## Verification evidence

- Architecture lint, strict TypeScript/Vite build and migration validation passed with 25 Surfaces, 55 actions and
  37 route fixtures.
- 9 core tests passed, including Provider origin/session validation and the two-way CSP/frame-ancestor declaration.
- 40 Chromium smoke journeys passed. M9 coverage includes 1000 runtime resources, confirmation-bounded writes,
  provider-unavailable fail-closed behavior, lazy chunk/refresh behavior and the full Task → Provider → Task return.
- 42 desktop/mobile Axe scenarios passed with zero critical or serious violations.
- Production JS + CSS: 1,459,689 raw bytes; 348,913 gzip bytes. M9 remains isolated in a 17,861-byte
  (`6,256` gzip) workbench JS chunk and an 8,703-byte (`2,068` gzip) CSS chunk.
- Firefox manual review at 1280px and 390px confirmed the resource/detail layout has no horizontal page overflow.
  The execution frame resolved to `https://runtime.example.test/c/session-m9`, preserved its sandbox/permissions,
  moved focus into the iframe and restored focus to the Cockpit Task action on exit. Evidence lives under
  `../output/playwright/m9/`.
- Firefox reports its expected unsupported `clipboard-read`/`clipboard-write` feature-policy diagnostics; Chromium
  remains the integration gate for those declared permissions. No Cockpit application warning or error was observed
  on the Runtime Center or Execution routes.

M9 was not deployed independently under the unified post-M8 cadence; it was published with mobile-Web M10 and M12
as `m12-20260904a`. No DNS/canonical switch was performed.
