# Cockpit Next Web

Independent React/PatternFly application for the greenfield Cockpit migration.

```bash
npm install
npm run verify
npm run dev
```

Environment defaults are documented in `.env.example`. The browser only calls same-origin `/api`; it never receives
server credentials. The visible application still exposes the M1 deployment/API/principal probe while M2 now provides
the tested route/query/platform/state contracts required by product Surfaces. Visible product work begins with M3.

Architecture rules are enforced by `scripts/check-architecture.mjs`; the migration control plane is validated by
`scripts/validate-migration.mjs`. Frozen Legacy routes are golden-tested against the pure TypeScript package at
`../frontend-core`.
