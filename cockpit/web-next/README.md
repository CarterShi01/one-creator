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
product Surfaces. Messages, Assistant Chat, Automation, Information Capabilities, Goals, Projects, the four Project materials, Team's five
capability and operations Surfaces, Infra, Memory, Notebook, Connections, Files, Health, Architecture and both
Workbench Surfaces are native Next journeys. No catalogued product Surface now depends on a Legacy UI fallback.

The same build is an installable mobile Web application. Its service worker caches only static shell assets and never
Authority `/api` responses; offline state is explicit. The mobile Shell exposes Messages, Assistant, Workbench, Space and
a focused More sheet for Knowledge/System. Native iOS and Windows containers are outside the current platform scope.

Resident chat can record browser audio into an editable transcript and can play completed Hermes messages.
Speech is an optional server capability and does not replace Hermes. The Today attention view also owns per-device Web
Push enrollment and quiet-hour preferences. On iPhone, install the PWA from Safari first, reopen it from the home screen,
then enable notifications from the explicit control; denied or unsupported notification capability degrades without
affecting the inbox or text chat.

Messages is the secretary-filtered attention surface. Assistant owns Chat, Automation, and Capabilities & Connections
in that order; the last section reads the Information catalog rather than the Conversation Hermes inventory.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the route and action control plane is validated by
`scripts/validate-migration.mjs`. Historical route aliases are golden-tested against the pure TypeScript package at
`../frontend-core`. `npm run check:migration` validates the checked-in route and action metadata.
