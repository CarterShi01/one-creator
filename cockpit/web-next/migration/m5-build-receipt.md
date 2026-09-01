# M5 Space + Project build receipt

- Local candidate completed: 2026-09-01
- Scope: Goals, Projects, Project Overview/Intent/Memory/Tasks and Task → Attempt/Session controls.
- Product decision: Next is an independent new product; functional origins and authority boundaries align with the
  existing system, while Legacy behavior and visual structure are not copied.
- Public release: `m5-20260901a` at <https://oc-next.enjoyapier.cloud/>.
- Release state: published; Founder authenticated journey remains to be recorded.

## Delivered behavior

- Goals and Projects indexes read the composed `/api/space` resource model.
- Goal and Project object routes read authority-composed resource pages and preserve stable object refs.
- Project Overview uses the fixed `Identity → Gap → Next → Evidence` decision spine.
- Intent graph metadata stays bounded; node bodies load only on selection. Graphs above 200 nodes progressively reveal
  200 rows per batch, while a selected deep-link node remains directly reachable.
- Project Memory bodies load one document at a time from the owner Resource.
- Project Tasks read Kanboard authority and support create, transition and archive through the existing mutation contract.
- Task detail reads Attempt, Session, Agent and Host facts without copying Provider state. Manual Session create/attach,
  binding release, attempt takeover and return use the existing command endpoints and invalidate authority reads after success.
- Unknown counts render as `—`, never `0`; unavailable Intent is distinct from a confirmed empty graph.

## Candidate evidence

- Strict TypeScript/Vite production build and architecture lint pass.
- Core route/state suite: 7 tests.
- Chromium smoke suite: 10 journeys, including the full four-material read path and a 1000-node bounded Intent graph.
- Axe suite: 8 desktop/mobile scenarios with zero critical or serious violations.
- Firefox manual review: 1440px and 390px, zero console errors/warnings, no horizontal page overflow.
- Screenshots: `evidence/m5/project-overview-desktop-1440.png` and `evidence/m5/project-overview-mobile-390.png`.
- Production JS + CSS: 790,734 raw bytes; 149,989 gzip bytes.
- Remote and local `index.html` SHA-256 match at `ae8e3ad0fd04`; the public root and a non-root SPA deep link expose
  `m5-20260901a`, `/api/health` is healthy, and the Legacy origin remains HTTP 200 with title `oc-cockpit`.
- Public Firefox retained the complete Project/Task deep link, rendered the admission gate, and reported zero console errors/warnings.
- Atomic pointer is `releases/m5-20260901a`; `m4-20260901a` and all prior milestone revisions remain retained.

## Remaining acceptance boundary

Real authenticated `algorithm_practice` command execution and Founder approval of Project as default Next remain
acceptance work. They are not inferred from fixture-backed browser evidence.
