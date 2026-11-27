# Cockpit Web (`@frontend/web`)

Private browser / phone `/m` and device-setup (`/setup`, `/link`) entry. The full
Windows/macOS workspace is built independently in `../client`; neither package
imports the other. The official website and identity service live in `official/`,
not in this private-instance business entry.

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

The light entry offers pending items, authorized work progress/results, answers
and stop controls, read-only Project materials, Account sharing and necessary
identity/credential management. It does not duplicate Project Type governance,
Team governance/market adoption, graph editing, hosting installation or native
client controls. An old heavy `/cockpit?...` deep link preserves its original
address in a desktop handoff; Work and Project links map to light detail views.
`system` URLs and HTTP/MCP/OAuth/setup/link protocols remain supported by their
owners. Platform presentation is never an authorization boundary.

The same build is an installable mobile Web application. Its service worker (`src/pwa/sw.js`, built as `dist/sw.js`) caches only static shell
assets and never `/v1/`, `/mcp`, `/health/` or `/api/setup` responses; offline state is explicit. The mobile Shell
exposes four destinations: pending items, Work, materials and User Center.
The retired `/m/review` entry now hands governance to desktop without submitting
any decision. Completed results use the existing bounded `done` board column;
they are not an all-time or archived-history search.
The default `test:ui-contract` and accessibility audit target these light
journeys. Full-workspace UI contracts are exercised by `../client`; historical
full-Web workspace specifications are not the current private-Web acceptance
entry and must not be used to restore retired mobile governance controls.
Production builds emit `dist/private-web-bundle-evidence.json` with the actual
rendered modules, static/dynamic chunk edges and byte counts. The build rejects
rendered desktop surface/floorplan or Cytoscape/Dagre implementations in this
private-Web artifact; this is an ownership boundary, not a byte-size target.
The obsolete full-browser `CockpitNextApplication`, its exclusive `SystemTopBar`
and CSS, and unused app/test barrels have been deleted, not retained as reference.
`scripts/private-web-source.test.mjs` verifies that every Web source is reachable
from the real HTML entry or the separately built worker, and prevents reconnecting
the full workspace in Web. Legacy canonical URL fixtures and explicit desktop
handoffs remain; deleting an implementation does not delete link compatibility.

Account sharing uses only the configured private instance's `/v1/account/sharing`
adapter. Drafts are instance-local, independently editable snapshots. Attachment
file preview/text editing is bounded to 1 MiB and never edits the source Project.
The read-only `draft-package` download uses the same platform file-save port to
review the complete immutable ZIP, including binary or larger files. The helper
checks the displayed revision/digest again and verifies SHA256 where WebCrypto
is available; an account fence cannot save the old principal's bytes.
Only a person can confirm the saved revision/digest and upload on Send. Incoming
Project imports show actual preview conflicts, dependencies and partial results;
Team adoption remains on desktop. Official account management is an explicit
external link, never a business-data proxy.

Postcommit HTTP errors retain their structured `committed`, `retry_safe` and
`result` facts. A 503 receipt failure after acceptance is not rendered as an
unsent share or unapplied import, and never starts another draft/import. Only
the explicit accepted-Team publication-pending response permits a manual retry
with the identical original preview ID and digest on desktop. Authoritative
403/404/410 refusals remain failures, not empty mailboxes. Explicit disabled
sharing status is normal online data.
Mailbox rows and item details show the optional instance-local SQL receipt,
not a cloud-synchronized installed flag. Existing preview IDs are restored
with authenticated GET; applied results are read-only even after refresh or
expiry. Unconfirmed/partial records require verification, and another Project
copy requires an explicit different target slug. The five-entry expert
directory remains desktop-only; harness compatibility is declared, not a
claim that every model or Agent has been tested.

The full desktop's shared route/focus, principal-scoped component availability, lifecycle and domain surfaces live in
`../workspace/src/app/workspace/useWorkspaceController.ts`, `workspace-route.tsx` and `SurfaceWorkspace.tsx`.
They remain owned and used by `../client`; private Web does not mount that full application
or rely on hiding its navigation. Its actual chain is `index.html` →
`src/app/bootstrap/main.tsx` → `App` → `MobileNextApplication` or
`DeviceSetupApplication`. The light admission uses the shared authenticated
query/transport ports, and setup/link use the existing machine-authorization/OAuth
APIs rather than introducing a second authorization decision.

Speech capture, transcription, synthesis and model credentials belong to the selected external Agent, not OC Core.
Cockpit neither exposes a native speech endpoint nor relays provider audio. The Today attention view owns per-device Web Push enrollment
and quiet-hour preferences. On iPhone, install the PWA from Safari first, reopen it from the home screen, then enable
notifications from the explicit control; denied or unsupported notification capability degrades without affecting inbox.

Messages is the secretary-filtered attention surface. Automation and Connections read OC-owned or freshness-qualified
facts; Cockpit does not proxy a supplier Agent conversation inventory.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the route and action control plane is validated by
`scripts/validate-migration.mjs`. Historical route aliases are golden-tested against the pure TypeScript package at
`../frontend-core`. `npm run check:migration` validates the checked-in route and action metadata.

`@/…` resolves **only** to `../workspace/src` in Vite, TypeScript and Storybook.
Web-local source uses relative imports; unused aliases for the full workspace
barrel were removed. The local `@frontend/workspace` dependency retains ownership
of the shared DTO/query/platform/UI implementation, not a Web shell injection.
Neither the shared kernel nor the client build imports Web.
Storybook remains live development tooling: `build:storybook` → `.storybook/main.ts`
and `preview.ts` → `stories/FloorplanCatalogue.stories.tsx` → shared
`floorplans/floorplans` and `ui/patterns`. It neither imports the deleted browser
shell nor enters the product HTML/module graph; shared desktop floorplans were not deleted.
The Web manifest no longer directly declares Cytoscape, Cytoscape-Dagre,
their type package or Zustand. Their actual shared-workspace declarations remain
unchanged; no claim is made that the shared owner has stopped using graph/state libraries.
Clean builds install kernel dependencies before this package; the Edge image
(`deployment/server/edge.Dockerfile`) does so explicitly. Versions remain pinned and
Vite dedupes React/React Query singletons.
