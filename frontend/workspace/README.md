# Cockpit Workspace kernel

Shared product source, not a browser or desktop entry point. Desktop is the complete
business client and may release first; Web/mobile/public Account and setup are adapters.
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

Source dependency graph: `frontend-core/contract <- workspace <- desktop <- web-next`
(Web's Desktop edge is only the backward-compatible desktop-hint shell).
Workspace has no application bootstrap/build artifact, native IPC, credentials or
local API proxy. APIs, SSO and admission continue under the selected OC origin.

## Source move inventory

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
Web retains `App`, bootstrap, Home/Account, setup, Mobile Next, SystemTopBar and
browser/mobile shell; its old application gate is extracted into this package's
new `app/workspace/WorkspaceApplication.tsx` with the simple shell prop.
