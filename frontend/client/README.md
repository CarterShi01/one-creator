# Cockpit Desktop frontend

Independent React client: source/package/lock/build live here; the native container
is separately owned by the repository's top-level `desktop`. Desktop owns the complete
business entry and may ship before Web. Five primary categories, all existing domain
surfaces, mutations and privacy gates come from `../workspace`, not Web source/runtime.

## Build and development

From this directory (Node >=20.19):

```powershell
npm --prefix ..\workspace ci
npm ci
npm run typecheck
npm run build
npm run lint
npm run test:ui-contract
npm run dev -- --port 5309
```

`build` produces `dist` and checks its source maps for zero `web-next` dependencies.
Production assets use `/_oc_desktop/`; dev uses `/` for the existing `/cockpit`
fixture journeys. The normal remote entry is `/cockpit?surface=desktop`.
`playwright.ui-contract.config.ts` independently tests canonical entry, explicit Desktop
composition, reload and private admission. To also run the 45 existing Desktop contracts
against this artifact, use `npm --prefix ..\web-next run test:desktop-contract`. That
reuses Web's existing fixture runner (avoiding duplicate Playwright instances), not its
product source/runtime. The three browser/mobile-only Web Push cases still run in Web's
complete 48-contract suite.

The production host selects this index by the desktop hint and mounts this artifact
under `/_oc_desktop/` **on the same selected OC HTTPS origin**. This is not a packaged
local-origin app: cookies, CSRF, admission/login return, `/api` and Provider SSO retain
their existing OC authority. Development intentionally has no API proxy; tests intercept
fixture requests. No native IPC/preload, session-token bridge or fake authenticated
dashboard is provided. The desktop bootstrap fixes the layout to Desktop, initializes
the existing browser platform capabilities and mounts the shared principal/admission
gate. Account/setup/mobile routes remain the Web host's responsibility.

All existing `VITE_APP_*`, `VITE_API_BASE`, `VITE_BUILD_REVISION`,
`VITE_OMNIGENT_WORKBENCH_URL` and `VITE_OMNIGENT_SSO_ENABLED` flags are retained;
see `.env.example`. The desktop bootstrap never registers a PWA service worker.
Web's service worker also bypasses desktop-hint requests and `/_oc_desktop/`.

`bash ../deploy-desktop.sh` builds/publishes only the client to its independent
`/var/www/oc-cockpit-desktop/releases/<revision>` and atomic `current` pointer.
It does not build, replace or activate Web. Existing hashed client assets are
retained for already-open clients. The combined deployment calls this publisher
and separately publishes Web. First migration also installs the HTTP-context map
and static alias; building an artifact alone does not deploy it.

Interaction: one current/previewed navigation branch, conditional duplicate
domain tabs, object sections/views retained, compact account/tools and an
optional project directory controlled from the path bar. Narrow directory
selection uses HTML dialog with Escape/focus restoration; choosing a project
does not replace its existing features or mutation handlers.

The exported compatibility API is `DesktopWorkspaceShell`,
`WorkspaceCommandPalette` and `registeredWorkspaceDestinations`. Its entry never
imports Web; Web can import this shell without executing the desktop bootstrap.
`@/…` always means the shared Workspace kernel, not this package or Web.

Stable selectors remain `[data-workspace-shell="desktop"]`, `[data-desktop-sidebar]`,
`[data-desktop-header]`, `[data-desktop-canvas]`, `[data-desktop-collapse]`,
`[data-desktop-command-trigger]`, `[data-desktop-palette]`, `[data-desktop-account]`.
