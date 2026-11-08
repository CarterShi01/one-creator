# M4 completion receipt

- Completed locally: 2026-09-01 18:23 CST
- Scope: Next application Shell, six stable entries, Context Navigator/Trace, route recovery, admission recovery and
  unsupported-Surface handoff.
- Public release: `m4-20260901a` at <https://oc-next.enjoyapier.cloud/>.
- Founder review: accepted on 2026-09-01; direction confirmed to continue Next as an independent new product.

## Delivered behavior

- Today, Assistant, Workbench, Space, Knowledge and System are always visible on desktop.
- Mobile exposes Today, Assistant, Workbench and Space directly, with Knowledge/System reachable through More and
  the focused context navigator.
- Context search is distinct from the selected URL Surface.
- Direct URLs, canonicalization, SPA fallback, Back/Forward and object/detail parameters remain recoverable.
- Pending Surfaces render an explicit Legacy handoff that preserves path, query and hash.
- `/api/me` keeps checking, logged-out and connection-failure states distinct.
- Existing account login and one-time invite activation contracts are supported without exposing the HttpOnly session.
- M1 and M3 remain available at `/milestones/m1` and `/milestones/m3`.

## Acceptance evidence

- Full `npm run verify` passed.
- Core route/state suite: 7 passed.
- Chromium smoke: 8 passed, including six-entry navigation, Back, mobile context sheet, Legacy route preservation and
  login-vs-connection recovery.
- Axe: 6 desktop/mobile milestone scenarios passed with zero critical or serious violations.
- Firefox 1440/390 screenshots reviewed; zero console errors and warnings.
- Production application JS + CSS: 743,528 raw bytes; 139,972 gzip bytes.
- Public HTTPS, no-cache entry, CSP, `/api/health`, fresh logged-out admission gate and SPA fallback passed.
- Atomic pointer is `releases/m4-20260901a`; previous `m3-20260901b` remains retained for rollback.
- Public Firefox admission and M3 stable-preview journeys reported zero console errors and warnings.

At M4 release time all business Surface entries remained `pending`. M5 subsequently began taking ownership of Project
facts through the existing Contract; this does not retroactively make the M4 Shell a business implementation.
