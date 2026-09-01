# Cockpit Next migration control plane

M0 freezes what the Legacy frontend exposes before Next implementation starts.

- `../surfaces.yaml`: every stable product Surface, its route, queries, actions, owner and migration state.
- `action-inventory.yaml`: every observed write/external action and its existing authority boundary.
- `route-fixtures.json`: canonical and legacy compatibility routes used by future route-codec golden tests.
- `legacy-baseline.json`: reproducible source, screenshot, E2E and bundle baseline references.
- `decisions.yaml`: explicit migrate/provider/redirect/retire/unknown decisions.
- `m0-completion-receipt.md`: M0 inventory counts, evidence and closure record.
- `m1-build-baseline.json`: immutable public M1 artifact and bundle baseline.
- `m1-deployment-receipt.md`: HTTPS, proxy, browser, isolation and rollback evidence.

All entries are evidence from the current Contract, `web/src`, Playwright suite and production baseline captured before
`web-next` existed. M0 does not declare Next feature parity.

Current execution state: M0–M4 are complete, M5 is released for an authenticated Founder journey, and M6.1 Today is
implemented locally. Eight product Surfaces now carry real `read` or `write-preview` support; remaining pending
Surfaces retain a subordinate migration handoff instead of inventing product data.

## Milestone status

| Milestone | State | Executable evidence |
|---|---|---|
| M0 migration control plane | complete locally | `npm run check:migration`: 25 Surfaces, 55 actions, 37 routes |
| M1 independent app/deployment probe | complete and retained | `npm run build`, `e2e/smoke.spec.ts`, `e2e/a11y.spec.ts` |
| M2 core/query/route/platform/state contracts | complete locally | `e2e/core.spec.ts`, architecture checker, strict TypeScript build |
| M3 design tokens and F0–F10 Floorplans | complete | full business-fixture catalogue, Chromium/Firefox visual review and desktop/mobile axe gate |
| M4 Shell, navigation and recovery | released; Founder accepted | `m4-20260901a`, six-entry Shell, Context Navigator/Trace, auth recovery and browser history |
| M5 Space + Project | released; Founder journey remains | `m5-20260901a`, Goals/Projects, four Project materials, Task/Attempt/Session commands, 1000-node bounded Intent index and desktop/mobile evidence |
| M6 Today + Knowledge + System | in progress | Today Overview/Triage read-write journey complete locally; Knowledge and System remain |

Surface `status` remains `pending` until its visible product implementation starts. M5 upgrades seven Goals/Projects
Surfaces and M6.1 upgrades Today; infrastructure alone never upgrades support.

Published milestone receipts are recorded in [`releases.md`](./releases.md). Stable preview paths remain available
after later releases so the Founder can compare stages without checking out old code.
