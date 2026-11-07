# Cockpit Web

Browser/mobile/public Account and setup adapter for the shared Cockpit Workspace kernel.
The complete Desktop business client is independently built in `../desktop` and may
release first; this Web adapter can lag without owning Desktop source or runtime.

```bash
npm --prefix ../workspace ci
npm --prefix ../desktop ci
npm ci
npm run verify
npm run dev
```

Environment defaults are documented in `.env.example`. The browser only calls same-origin `/api`; it never receives
server credentials. The local release candidate now includes the complete M9 product set through Runtime Center and
the Omnigent execution boundary, alongside Team, Infra and System Architecture inside the M4 Shell; the immutable M1 and M3 previews remain at
`/milestones/m1` and `/milestones/m3`. M2 provides the tested route/query/platform/state contracts required by
product Surfaces. Messages, external Provider observations, Automation, Information Capabilities, Goals, Projects, the four Project materials, Team's five
capability and operations Surfaces, Infra, Memory, Notebook, Connections, Files, Health, Architecture and both
Workbench Surfaces are native Next journeys. No catalogued product Surface now depends on a Legacy UI fallback.

The same build is an installable mobile Web application. Its service worker caches only static shell assets and never
Authority `/api` responses; offline state is explicit. The mobile Shell exposes Messages, Agent observations, Workbench, Space and
a focused More sheet for Knowledge/System. Desktop containers load the independent
`../desktop/dist` artifact on the same OC origin; this Web build retains a compatibility
desktop-hint wrapper for existing browser journeys. The service worker never caches or
handles `surface=desktop` requests or `/_oc_desktop/` HTML/assets.

## Desktop Workspace presentation

`/cockpit?surface=desktop` selects a presentation-only shell; it does not grant authorization,
Node, preload or native IPC access. Browser `/cockpit` keeps the existing SystemTopBar/mobile sheets.
`../workspace/src/app/workspace/useWorkspaceController.ts`, `workspace-route.tsx` and `SurfaceWorkspace.tsx`
share route/focus, principal-scoped component availability, lifecycle and the actual domain surfaces.
`../desktop/src/app/shell/DesktopWorkspaceShell.tsx` composes the shared navigation model with a compact work header,
persisted sidebar collapse, an upward account popover and a registered-destination Ctrl/Cmd+K palette.
No product API or entity controller is copied into either shell.
Desktop surface composition passes `showBrowserPushSetup={false}` to Messages: browser/phone Web Push
enrollment is not mounted or queried in the unprivileged desktop view. Browser and Mobile Next retain
their existing per-device opt-in; the shared Messages queries and disposition mutations are unchanged.

`../workspace/src/platform/presentation.ts` exports `readWorkspacePresentation(href)`, document-stable
`getWorkspacePresentation()` and `withWorkspacePresentation(href, presentation?, baseHref?)`.
The latter retains the desktop hint only on same-origin Workspace URLs. Pure frontend-core route
canonicalization/patching also retains the exact `surface=desktop` value across object tabs and reloads.
Safe, parameter-free utility constants are `DESKTOP_ACCOUNT_HREF` (`contextoctopus://account`) and
`DESKTOP_CONNECTION_HREF` (`contextoctopus://connection`); private logout remains the admission API.
Native focus links use `target="_blank" rel="noopener noreferrer"` so the native safe-URL handler
can focus utility views and deny a new window without cancelling the current Workspace document.
Native owns the full-width remote view below its own header, never a simultaneous business sidebar.

Stable integration selectors: `[data-workspace-shell="desktop"]`, `[data-desktop-sidebar]`,
`[data-desktop-header]`, `[data-desktop-canvas]`, `[data-desktop-collapse]`,
`[data-desktop-command-trigger]`, `[data-desktop-palette]`, `[data-desktop-account]`;
business navigation retains `aria-label="业务导航"` and destination `data-navigation-id`.

Run `npx playwright test --config playwright.ui-contract.config.ts ui-contract/desktop-workspace.spec.ts`
for desktop route/entity/accessibility contracts. Fixture-backed screenshots are saved under
`output/desktop-workspace/`; these prove shared UI wiring, not real Provider entitlement or execution.

Speech capture, transcription, synthesis and model credentials belong to the selected external Agent, not OC Core.
Cockpit neither exposes a native speech endpoint nor relays provider audio. The Today attention view owns per-device Web Push enrollment
and quiet-hour preferences. On iPhone, install the PWA from Safari first, reopen it from the home screen, then enable
notifications from the explicit control; denied or unsupported notification capability degrades without affecting inbox.

Messages is the secretary-filtered attention surface. Automation and Connections read OC-owned or freshness-qualified
facts; Cockpit does not proxy a supplier Agent conversation inventory.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the route and action control plane is validated by
`scripts/validate-migration.mjs`. Historical route aliases are golden-tested against the pure TypeScript package at
`../frontend-core`. `npm run check:migration` validates the checked-in route and action metadata.

`@/…` now resolves **only** to `../workspace/src` in Vite, TypeScript and Storybook.
Web-local source uses relative imports. `@cockpit/workspace` exports the shared gated
application; its `shell` prop injects either Web's browser/mobile chrome or Desktop's
compatibility shell. Neither the shared kernel nor the Desktop build imports Web.
Storybook adapter fixtures live in `.storybook/stories` and render kernel UI/floorplans.
Clean builds install kernel and Desktop dependencies before this package; the Dockerfile
does so explicitly. Versions remain pinned and Vite dedupes React/React Query singletons.
