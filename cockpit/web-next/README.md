# Cockpit Web

Canonical React/PatternFly application for Cockpit.

```bash
npm install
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
a focused More sheet for Knowledge/System. Native iOS and Windows containers are outside the current platform scope.

Speech capture, transcription, synthesis and model credentials belong to the selected external Agent, not OC Core.
Cockpit neither exposes a native speech endpoint nor relays provider audio. The Today attention view owns per-device Web Push enrollment
and quiet-hour preferences. On iPhone, install the PWA from Safari first, reopen it from the home screen, then enable
notifications from the explicit control; denied or unsupported notification capability degrades without affecting inbox.

Messages is the secretary-filtered attention surface. Automation and Connections read OC-owned or freshness-qualified
facts; Cockpit does not proxy a supplier Agent conversation inventory.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the route and action control plane is validated by
`scripts/validate-migration.mjs`. Historical route aliases are golden-tested against the pure TypeScript package at
`../frontend-core`. `npm run check:migration` validates the checked-in route and action metadata.
