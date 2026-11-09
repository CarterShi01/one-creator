# Cockpit Next milestone releases

The Cockpit Next product origin is <https://oc-next.enjoyapier.cloud>. Each release is built remotely, copied into an
immutable revision directory, then activated with an atomic `current` symlink switch. Older revision directories are
retained for rollback. ADR-0132 keeps this origin independent; `oc.enjoyapier.cloud` remains the existing Cockpit.

| Released (Asia/Shanghai) | Revision | Milestone | Stable preview | Receipt |
|---|---|---|---|---|
| 2026-09-01 | `m1-20260901b` | M1 deployment/API/principal probe | `/milestones/m1` | HTTPS, SPA fallback and `/api/health` passed; retained |
| 2026-09-01 | `m3-20260901a` | M3 first Floorplan preview | `/milestones/m3` | public index, unique preview payload and `/api/health` passed |
| 2026-09-01 | `m3-20260901b` | M3 revision-receipt hardening | `/milestones/m3` | public revision marker, SPA fallback and `/api/health` passed; retained |
| 2026-09-01 | `m4-20260901a` | M4 Shell, navigation and recovery | `/` | admission gate, six-entry Shell build, SPA fallback, stable M3 preview and `/api/health` passed; retained |
| 2026-09-01 | `m5-20260901a` | M5 Space + Project | `/` | seven native Surfaces, Task/Attempt/Session commands, public deep link, Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m6-20260904a` | M6 Today + Knowledge + System | `/` | six M6 Surfaces, Authority reads/writes, 14 smoke and 18 desktop/mobile axe scenarios, public Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m7-20260904a` | M7 Assistant + Automation | `/` | three M7 Surfaces, SSE reconnect and non-false completion, Automation receipts, 24 smoke and 24 desktop/mobile axe scenarios, public Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m8-20260904a` | M8 Team + Infra + Architecture | `/` | seven M8 Surfaces, lazy graph engine, receipt-bound Team governance, 1000+ node stress, 33 smoke and 38 desktop/mobile axe scenarios, public Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m12-20260904a` | unified M9 + mobile-Web M10 + M12 release candidate | `/` | 25 complete Surfaces, PWA, Workbench Provider, 11 core/42 smoke/43 Axe/4 release-quality tests, SBOM, budgets, rollback and public desktop/mobile Firefox passed; retained known-good |
| 2026-09-04 | `m13-20260904b` | M13 independent-product closeout and Provider SSO repair | `/` | top-level Omnigent OIDC handoff enabled; issuer/completion return aligned to `oc-next`; 11 core tests, build, ADR/migration gates and public desktop/mobile Firefox passed; current |
| 2026-09-05 | `workspace-envelope-20260905b` | unified Workspace Envelope across F1–F10 | `/` | shared canvas/main/detail surfaces, URL-bound mobile detail selection and F9 visual convergence; build, lint, 11 core, 67 product/layout, 45 Axe scenarios and public desktop/mobile Firefox passed; current review candidate |
| 2026-09-05 | `adaptive-detail-85353baa` | adaptive optional detail surfaces and Desk index-reader parity | `/` | optional drawers no longer reserve workspace width; Task/Runtime use selection split; Team/Architecture retain persistent split; Desk matches Notebook proportions; 60 product/layout journeys, 45 Axe scenarios and public desktop/mobile Firefox passed; current review candidate |

## Release cadence

1. Complete the milestone's local quality gate.
2. Add or preserve `/milestones/mN` as a stable, read-only preview route.
3. Release with an explicit `mN-YYYYMMDDx` revision.
4. Verify the public revision marker, preview payload, API health and SPA fallback.
5. Record the receipt here; do not delete the previous known-good revision during the release.

Per the Founder cadence decision, M9/M10 were not released separately after M8; the single M12 candidate contains and
verifies both milestones.

On 2026-09-04 the Founder closed M13 with `m13-20260904b` as the current independent-product release at `oc-next`.
The closing artifact repairs the execution Provider login boundary without any DNS or canonical-origin change. The
formal-origin `m13-20260904a` rehearsal artifact remains staged but inactive and must not be selected by the ordinary
`oc-next` release channel.

On 2026-09-05, `workspace-envelope-20260905a` was rejected after activation because overlapping source sync included
an incomplete generated dependency tree and its asset digest did not match the verified workspace. Immutable release
`workspace-envelope-20260905b` was rebuilt after a single clean source sync, produced the expected
`index-B36dD2Nu.css`, and replaced it before Founder review. The rejected directory remains retained for audit only.

`adaptive-detail-85353baa` was exported from the exact Git commit rather than a mutable workspace sync, then built on
the Beijing public host and atomically selected over `releases/9082435f`. Public `index.html` SHA-256 is
`3ec089aaaa16863ba2f214bd5d127cfcba74f9b99816f02360994caf786b99d4`; API health, Desk/Team/Architecture/Health
deep links, the unchanged Legacy origin, and desktop/mobile Firefox release checks passed.
