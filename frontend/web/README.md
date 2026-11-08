# Cockpit Web (`@frontend/web`)

Browser, mobile `/m` and device-setup (`/setup`, `/link`) build of the shared Cockpit
Workspace kernel (`../workspace`). The Windows/macOS client interface is built
independently in `../client`; neither package imports the other.

```bash
npm --prefix ../workspace ci
npm ci
npm run verify
npm run dev
```

The browser calls the OC App human API `/v1/*` on the same origin with the HttpOnly
`oc_session` cookie (sign-in via `/v1/auth/start`, session probe `GET /v1/me`); it never
receives server credentials. UI-shaped compositions run in the browser
(`../workspace/src/query/views/`). The dev/preview server proxies `/v1`, `/mcp`,
`/api/setup` and `/health` to `OC_API_ORIGIN` (default `http://127.0.0.1:8932`, see
`vite.config.ts`). Other environment defaults are documented in `.env.example`.

Messages, external Provider observations, Automation, Information Capabilities, Goals, Projects, the four Project
materials, Team's five capability and operations Surfaces, Infra, Memory, Notebook, Connections, Files, Health,
Architecture and both Workbench Surfaces are native journeys. No catalogued product Surface depends on a Legacy UI
fallback.

The same build is an installable mobile Web application. Its service worker (`public/sw.js`) caches only static shell
assets and never `/v1/`, `/mcp`, `/health/` or `/api/setup` responses; offline state is explicit. The mobile Shell
exposes Messages, Agent observations, Workbench, Space and a focused More sheet for Knowledge/System.

Shared route/focus, principal-scoped component availability, lifecycle and the actual domain surfaces live in
`../workspace/src/app/workspace/useWorkspaceController.ts`, `workspace-route.tsx` and `SurfaceWorkspace.tsx`.
Surfaces declare desktop/web/mobile availability; `../workspace/src/platform/presentation.ts` fixes the
presentation at startup (`initializeWorkspacePresentation`), so the Web build always renders the browser
presentation and the client always renders the desktop one.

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
Web-local source uses relative imports. `@frontend/workspace` exports the shared gated
application; its `shell` prop injects either Web's browser/mobile chrome or the client's
desktop shell. Neither the shared kernel nor the client build imports Web.
Storybook adapter fixtures live in `.storybook/stories` and render kernel UI/floorplans.
Clean builds install kernel dependencies before this package; the Edge image
(`deployment/personal/edge.Dockerfile`) does so explicitly. Versions remain pinned and
Vite dedupes React/React Query singletons.
