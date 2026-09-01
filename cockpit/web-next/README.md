# Cockpit Next Web

Independent React/PatternFly application for the greenfield Cockpit migration.

```bash
npm install
npm run verify
npm run dev
```

Environment defaults are documented in `.env.example`. The browser only calls same-origin `/api`; it never receives
server credentials. The default application is now the M4 Shell; the immutable M1 and M3 previews remain at
`/milestones/m1` and `/milestones/m3`. M2 provides the tested route/query/platform/state contracts required by
product Surfaces, while M4 routes every still-pending Surface to an explicit, URL-preserving Legacy handoff.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the migration control plane is validated by
`scripts/validate-migration.mjs`. Frozen Legacy routes are golden-tested against the pure TypeScript package at
`../frontend-core`.
