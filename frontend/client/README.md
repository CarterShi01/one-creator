# OC client interface (`@frontend/client`)

The renderer of the Windows/macOS client. The native container (Electron main
process, preload, keychain, local-server control) is owned by the repository's
top-level `desktop/`. Five primary categories, all domain surfaces, mutations and
privacy gates come from `../workspace` (`@frontend/workspace`), never from Web
source/runtime.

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

`build` produces `dist` and (`scripts/check-bundle.mjs`) checks the bundle; the Vite
build fails if any module from `frontend/web` is pulled in. `npm --prefix ../../desktop
run app:build` (`frontend/client/host/scripts/build-app.cjs`) builds this package and copies `dist`
(without source maps) to `frontend/client/host/app`, which the installer ships.

## How the client loads and talks to the server

- The whole interface is bundled into the installer and served by the main process
  from `oc-app://workspace/` (`frontend/client/host/lib/app-protocol.cjs`). The server is never
  asked for HTML or scripts; it only answers data requests.
- `src/native.ts` detects the preload bridge `window.oc`. When present, the shared
  `apiClient` is configured with `baseUrl: ""` and a fetch that forwards every
  `/v1/...` request over IPC to the main process (`frontend/client/host/lib/api-proxy.cjs`), which
  attaches this device's `app_session` credential from the OS keychain
  (`frontend/client/host/lib/credential-store.cjs`). The credential is never visible to the page.
- `/connect` (`src/connection/ConnectionApplication.tsx`) is the connection screen:
  become primary / connect an existing OC, first Owner setup, device sign-in
  (`frontend/client/host/lib/device-auth.cjs`, loopback + PKCE against `/v1/auth/client/*`),
  start/stop the local server and uninstall preparation.
  Sign-in and sign-out navigate here. The first screen has one main button
  (「在这台电脑上开始」, or 「继续使用这台电脑上的 OC」 when a local OC is
  installed); connecting an OC on a server is the link button below it. First
  Owner confirmation and device sign-in then open one after the other in the
  system browser without further clicks. When this visit went through getting
  started, the client enters the Workspace directly: on Agent › 接入新 Agent
  when `/v1/work/dispatch` lists no Agent yet, else on Agent. Connect
  instructions are not shown here; they come from the server's setup contract
  (`GET /v1/distribution/setup`) and live on Agent › 接入新 Agent. The
  verification page defaults to this OC's own `/link`; the official origin
  comes from `/v1/server-info`. `localStorage` only remembers that the guide
  was finished. `ui-contract/first-run.spec.ts` pins the flow against a
  scripted `window.oc`.
- Everything else is `WorkspaceApplication` wrapped in `DesktopWorkspaceShell`
  (`src/App.tsx`). The account menu sits at the top right of the header.
  Account management opens the official website `/account` in the system
  browser via `window.oc`.
- The layout is fixed to Desktop at startup (`initializeWorkspacePresentation("desktop")`);
  the client never registers a PWA service worker.

`playwright.ui-contract.config.ts` runs `ui-contract/entry.spec.ts` and
`ui-contract/desktop-workspace.spec.ts` against the Vite dev server, mocking the `/v1` human API.

## Windows and macOS

The interface is the same on both systems. What differs is where the native
window keeps its buttons, and that is the only thing the styles ask about:

- `data-platform` on the shell and on the connection screen is the host's
  `window.oc.platform`. Windows keeps room on the right of the header for its
  control overlay. macOS keeps the top-left corner free for its window buttons
  and makes the top strip the place the window is moved by; every control in
  the header stays out of that strip.
- In full screen macOS takes its buttons away. `src/main.tsx` listens to
  `window.oc.windowState` (macOS only) and sets `data-oc-fullscreen` on the
  document; the rules that keep the corner free apply only without it.
- The screens shown before the shell (restoring the session, sign-in required)
  have no header. On macOS `App.tsx` renders `.oc-mac-drag-strip`, which shows
  only while one of those screens does.
- The update panel (`UpdateControl`) is shown on both; its `notice` is a plain
  statement that is not an error, such as a release with no installer for
  this system yet.

`ui-contract/macos-window.spec.ts` runs the interface with the platform a Mac
reports and pins the Windows layout as it was. The host side is described in
[`host/README.md`](host/README.md#macos).

## Shell

Interaction: one current/previewed navigation branch, conditional duplicate
domain tabs, object sections/views retained, compact account/tools and an
optional project directory controlled from the path bar. Narrow directory
selection uses HTML dialog with Escape/focus restoration; choosing a project
does not replace its existing features or mutation handlers.

The package has no library entry: `src/main.tsx` is the only entry and nothing
imports `@frontend/client`. It never imports Web.
`@/…` always means the shared Workspace kernel, not this package or Web.

Stable selectors remain `[data-workspace-shell="desktop"]`, `[data-desktop-sidebar]`,
`[data-desktop-header]`, `[data-desktop-canvas]`, `[data-desktop-collapse]`,
`[data-desktop-command-trigger]`, `[data-desktop-palette]`, `[data-desktop-account]`.
