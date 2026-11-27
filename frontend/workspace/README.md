# Cockpit Workspace kernel

Shared product source (`@frontend/workspace`), not a browser or client entry point. The
client interface (`../client`) and the Web build (`../web`) are the two entries.
The kernel owns every existing domain/entity surface, route/controller, auth gate,
principal-safe query, preference/UI state, navigation model, UI primitive, floorplan
and design token. `frontend-core` remains pure TypeScript.

## Module boundary

`@frontend/workspace` exports `WorkspaceApplication`, `AdmissionGate`,
`WorkspaceShellProps`, `useWorkspaceController`, `SurfaceWorkspace`, `WorkspaceLink`,
`navigateWorkspace`, `currentWorkspaceHref` and `queryClient`.
`WorkspaceApplication` takes one `shell: ComponentType<WorkspaceShellProps>` and mounts
it only after the existing principal probe/admission checks. No shell registry,
platform authorization override or product controller duplication is introduced.

`@/…` is **kernel-local** in all three packages' Vite/TypeScript configurations.
`@frontend/workspace` resolves this package's index. Platform-local imports are relative;
the kernel must never import either frontend entry, including through a relative path.
`scripts/check-architecture.mjs` checks all three source trees plus pure frontend-core.

Pinned runtime dependencies are shared by version; consumers' Vite `resolve.dedupe`
keeps React, React DOM, React Query, PatternFly and Zustand singletons within a build.
Install kernel dependencies before typechecking either consumer; local file links do
not install a sibling's development/type dependencies.

```powershell
npm ci
npm run typecheck
npm run lint
```

Source dependency graph: `frontend-core/contract <- workspace <- {client, web}`;
`client` and `web` do not depend on each other.
Workspace has no application bootstrap/build artifact, native IPC, credentials or
local API proxy.

## Data access

Every HTTP call goes through `src/query/api-client.ts` (`ApiClient`): full `/v1/...`
paths on the OC App human API, `baseUrl` empty for the same-origin Web build, and an
injectable `fetch` the client uses to route requests through the Electron main
process. A 401 dispatches `cockpit-authentication-required`; the platform decides how
to sign in (`/v1/auth/start` in the browser, the `/connect` screen in the client).
The UI-shaped compositions formerly served by the Node Panel run here as plain
TypeScript in `src/query/views/` (`routes.ts`, `space.ts`, `work.ts`, `dispatch.ts`, …):
they only read/write `/v1` and reshape results, never make authorization decisions.
`src/query/server-info.api.ts` reads `GET /v1/server-info` (product version, official
origin, public origin).

## Source move inventory (historical)

Recorded when the kernel was extracted, before `cockpit/*` moved to `frontend/*`
(`web-next` is now `web`, the old `desktop` package is now `client`).
From `web-next/src` to `workspace/src`, preserving filenames and implementations:

- `design/`, `floorplans/`, `platform/`, `query/`, `routing/`, `state/`,
  `surfaces/`, `ui/`, `types/`;
- `app/navigation/`, `app/workspace/`, `app/handbook.ts`;
- `app/chrome/AccountMenu.tsx`, `app/chrome/account-menu.css`, `vite-env.d.ts`;
- `app/shell/cockpit-next-application.css` → `app/workspace/workspace-application.css`.

The two adapter-only stories instead moved to `web-next/.storybook/stories`:
`FloorplanCatalogue.stories.tsx` and `DeploymentProbeView.stories.tsx`.
`web-next/scripts/check-architecture.mjs` moved to this package's `scripts/`,
with a compatible Web re-export/CLI wrapper left behind.

Desktop-specific moves from `web-next/src` to `desktop/src`:
`app/shell/DesktopWorkspaceShell.tsx`, `app/shell/desktop-workspace-shell.css`,
`app/chrome/WorkspaceCommandPalette.tsx`.
At that migration, Web retained `App`, bootstrap, Home/Account (since moved to `official/site/account`), setup and Mobile Next.
The obsolete Web `SystemTopBar` and full browser/mobile shell have since been deleted:
private Web mounts the independent light scenes, not `WorkspaceApplication`.
The shared `app/workspace/WorkspaceApplication.tsx` and injected full shell remain in active use by the desktop client.
