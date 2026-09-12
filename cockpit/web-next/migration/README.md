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

Current execution state: M0–M8 are released; M9, the revised mobile-Web M10 and M12 technical release gate are
complete and released as the unified `m12-20260904a` candidate. All 28 product Surfaces are now `complete`; no
product Surface retains a Legacy UI handoff. ADR-0132 closed M13 by retaining Cockpit Next at the independent
`oc-next` product origin and leaving the Legacy `oc` product unchanged. Canonical switching and Legacy retirement are
cancelled for this phase; any future retirement requires a new Founder decision.

## Milestone status

| Milestone | State | Executable evidence |
|---|---|---|
| M0 migration control plane | complete locally | `npm run check:migration`: 28 Surfaces, 61 actions, 54 routes |
| M1 independent app/deployment probe | complete and retained | `npm run build`, `ui-contract/smoke.spec.ts`, `ui-contract/a11y.spec.ts` |
| M2 core/query/route/platform/state contracts | complete locally | `ui-contract/core.spec.ts`, architecture checker, strict TypeScript build |
| M3 design tokens and F0–F10 Floorplans | complete | full business-fixture catalogue, Chromium/Firefox visual review and desktop/mobile axe gate |
| M4 Shell, navigation and recovery | released; Founder accepted | `m4-20260901a`, six-entry Shell, Context Navigator/Trace, auth recovery and browser history |
| M5 Space + Project | released; Founder journey remains | `m5-20260901a`, Goals/Projects, four Project materials, Task/Attempt/Session commands, 1000-node bounded Intent index and desktop/mobile evidence |
| M6 Today + Knowledge + System | released; Founder review deferred | `m6-20260904a`, Overview/Triage, indexed Memory/Notebook retrieval, Hand admission, principal Desk and receipt-bounded Health |
| M7 Assistant + Automation | released; Founder review ready | `m7-20260904a`, Session/SSE Chat, receipt-backed Automation and explicitly classified Capabilities |
| M8 Team + Infra + Architecture | released; Founder review ready | `m8-20260904a`, lazy capability graph, four Team lenses, Infra load-bearing axes and source-declared Role map |
| M9 Workbench Center + Execution | complete; unified candidate released | 42 smoke, 43 desktop/mobile axe, Provider ownership boundary and Task → Provider → Task return |
| M10 installable mobile Web | complete; unified candidate released | PWA shell, complete mobile navigation, fail-closed offline behavior, 42 smoke and 43 Axe scenarios |
| M11 Tauri Windows | deferred by Founder scope decision | current product scope is desktop Web + installable mobile Web; no native container remains in the worktree |
| M12 full release quality | technically complete; unified candidate released | 25 complete Surfaces, 55 actions, 37 routes, release audit/SBOM/budgets and injected-failure rollback |
| M13 independent-product closeout | complete; released | `m13-20260904b`; ADR-0132 keeps `oc-next` and Legacy `oc` independent, with cutover assets dormant and Founder-gated |

Surface `status` remains `pending` until its visible product implementation starts. M5 upgrades seven Goals/Projects
Surfaces, M6 upgrades Today plus five Knowledge/System Surfaces, M7 upgrades three Assistant Surfaces, M8 upgrades
five Team Surfaces plus Infra and Architecture, M9 closes the final two Workbench Surfaces, and M12 closes the release
matrix to `complete`; infrastructure alone never upgrades support.

Published milestone receipts are recorded in [`releases.md`](./releases.md). Stable preview paths remain available
after later releases so the Founder can compare stages without checking out old code.
