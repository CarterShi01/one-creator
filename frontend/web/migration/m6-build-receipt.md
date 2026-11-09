# M6 Today + Knowledge + System release receipt

- Candidate and public release completed: 2026-09-04 (Asia/Shanghai).
- Public revision: `m6-20260904a` at <https://oc-next.enjoyapier.cloud/>.
- Scope: Today Attention, Knowledge Memory/Notebook, System Connections/Files/Health.
- Product decision: Next owns its interaction and visual model. Existing behavior is used only to align functional
  origins, authority contracts and irreversible-action boundaries.
- Acceptance state: published; Founder will perform the concrete experience review after M7 is available.

## Delivered behavior

- Today composes `/api/overview` with Triage state, preserves message deep links and supports complete, snooze and restore.
- Knowledge receives metadata indexes from `/api/knowledge`; Memory and Notebook bodies are fetched one at a time only
  after selection. Missing, empty and unavailable states remain distinct and provenance is visible beside the body.
- Connections reads the account-scoped Hand ledger, signs one machine at a time, never persists or re-lists token
  material, and states the 60-second revocation propagation boundary.
- Files reads the principal-scoped Desk without inventing a Project binding. It supports shallow directory listing,
  direct file/dir deep links, on-demand body reads, upload, mkdir, move, trash and restore. Restore affordances only use
  trash receipts created in the current browser session because the Authority does not expose a trash listing.
- Health renders healthy, empty, unavailable, failure and unknown separately. Refresh re-reads the existing receipt and
  explicitly does not claim to run doctor; stale Storage receipts remain visibly stale.
- All six M6 surfaces use the Next workpaper/instrument-line language at 1440px and 390px rather than copying Legacy UI.

## Verification evidence

- `npm run verify` passed: strict TypeScript/Vite build, architecture lint, 25-Surface/55-action/37-route migration
  validation, 7 core tests, Storybook build, 14 Chromium end-to-end journeys and 18 desktop/mobile Axe scenarios with
  zero critical or serious violations.
- The 1000-node M5 Intent performance guard and every retained M1–M5 journey remain green.
- Production JS + CSS: 842,270 raw bytes; 160,353 gzip bytes.
- Firefox 155 manual review at 1440px and 390px reported zero console errors/warnings and no horizontal page overflow.
  Evidence: `../output/playwright/m6/knowledge-firefox-desktop-1440.png`,
  `../output/playwright/m6/knowledge-reader-firefox-mobile-390.png`, and
  `../output/playwright/m6/system-health-firefox-desktop-1440.png`.
- Local and Beijing `index.html` SHA-256 match at
  `deec29b466391e0fb3d522d2cbb0d3c0c3944d426dab267744dfd482f58d5c20`.
- Public root and Knowledge deep link expose `m6-20260904a`; `/api/health` is healthy; public Firefox preserved the Health
  deep link through admission and reported zero console errors/warnings.
- Legacy <https://oc.enjoyapier.cloud/> remains HTTP 200 with title `oc-cockpit`.
- Atomic pointer is `releases/m6-20260904a`; `m5-20260901a` and all earlier milestone revisions remain retained.
