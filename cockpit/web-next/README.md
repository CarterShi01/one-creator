# Cockpit Next Web

Independent React/PatternFly application for the greenfield Cockpit migration.

```bash
npm install
npm run verify
npm run dev
```

Environment defaults are documented in `.env.example`. The browser only calls same-origin `/api`; it never receives
server credentials. The default application now includes the complete M8 product set through Team, Infra and System
Architecture, alongside M7 Assistant/Automation and M6 Today/Knowledge/System inside the M4 Shell; the immutable M1 and M3 previews remain at
`/milestones/m1` and `/milestones/m3`. M2 provides the tested route/query/platform/state contracts required by
product Surfaces. Today, Assistant, Automation, Capabilities, Goals, Projects, the four Project materials, Team's five
capability and operations Surfaces, Infra, Memory, Notebook, Connections, Files, Health and Architecture are native Next journeys; Legacy is only a subordinate
migration fallback for Surfaces that have not entered implementation yet.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the migration control plane is validated by
`scripts/validate-migration.mjs`. Frozen Legacy routes are golden-tested against the pure TypeScript package at
`../frontend-core`.
