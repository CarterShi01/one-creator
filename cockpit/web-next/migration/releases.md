# Cockpit Next milestone releases

The canonical preview origin is <https://oc-next.enjoyapier.cloud>. Each release is built remotely, copied into an
immutable revision directory, then activated with an atomic `current` symlink switch. Older revision directories are
retained for rollback.

| Released (Asia/Shanghai) | Revision | Milestone | Stable preview | Receipt |
|---|---|---|---|---|
| 2026-09-01 | `m1-20260901b` | M1 deployment/API/principal probe | `/milestones/m1` | HTTPS, SPA fallback and `/api/health` passed; retained |
| 2026-09-01 | `m3-20260901a` | M3 first Floorplan preview | `/milestones/m3` | public index, unique preview payload and `/api/health` passed |
| 2026-09-01 | `m3-20260901b` | M3 revision-receipt hardening | `/milestones/m3` | public revision marker, SPA fallback and `/api/health` passed; retained |
| 2026-09-01 | `m4-20260901a` | M4 Shell, navigation and recovery | `/` | admission gate, six-entry Shell build, SPA fallback, stable M3 preview and `/api/health` passed; retained |
| 2026-09-01 | `m5-20260901a` | M5 Space + Project | `/` | seven native Surfaces, Task/Attempt/Session commands, public deep link, Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m6-20260904a` | M6 Today + Knowledge + System | `/` | six M6 Surfaces, Authority reads/writes, 14 smoke and 18 desktop/mobile axe scenarios, public Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m7-20260904a` | M7 Assistant + Automation | `/` | three M7 Surfaces, SSE reconnect and non-false completion, Automation receipts, 24 smoke and 24 desktop/mobile axe scenarios, public Firefox and `/api/health` passed; retained |
| 2026-09-04 | `m8-20260904a` | M8 Team + Infra + Architecture | `/` | seven M8 Surfaces, lazy graph engine, receipt-bound Team governance, 1000+ node stress, 33 smoke and 38 desktop/mobile axe scenarios, public Firefox and `/api/health` passed; current |

## Release cadence

1. Complete the milestone's local quality gate.
2. Add or preserve `/milestones/mN` as a stable, read-only preview route.
3. Release with an explicit `mN-YYYYMMDDx` revision.
4. Verify the public revision marker, preview payload, API health and SPA fallback.
5. Record the receipt here; do not delete the previous known-good revision during the release.
