# M1 deployment receipt

- Completed: 2026-09-01 17:05 CST
- Public origin: <https://oc-next.enjoyapier.cloud/>
- Published revision: `m1-20260901b`
- Atomic release: `/var/www/oc-cockpit-next/releases/m1-20260901b`
- Current pointer: `releases/m1-20260901b`
- `index.html` SHA-256: `e9fe56e7766e0b3c99bb711f4b8f8946930a9dee4546c24d0e87ed6ceac11858`

## Public verification

| Gate | Result |
|---|---|
| DNS/HTTPS | HTTP/2 200; certificate SAN is `oc-next.enjoyapier.cloud` |
| Certificate | Let's Encrypt YE2; valid 2026-09-01 through 2026-11-30; automatic renewal installed |
| Entry caching | `no-cache, no-store, must-revalidate` |
| Hashed assets | one-year `immutable`; gzip transport enabled |
| Security headers | CSP, nosniff, strict referrer policy and SAMEORIGIN present |
| SPA fallback | `/non-existent-spa-route?x=1` returns the Next application |
| API proxy | `/api/health` returns `ok: true` through the existing Panel |
| Identity contract | `/api/me` returns the same fresh unauthenticated contract on Next and Legacy |
| Stream proxy | Panel SSE route is reached and correctly returns 401 for the fresh unauthenticated session, not a proxy error |
| Browser | desktop and 390px mobile render; 0 console errors and 0 warnings |
| Isolation | Legacy remains HTTP 200 with title `oc-cockpit` |
| Logging | dedicated `oc-cockpit-next.access.log` and `oc-cockpit-next.error.log` exist |

The new origin has its own host-scoped session cookie. A fresh browser therefore truthfully shows “当前会话未认证”;
it does not copy a Legacy credential. Both origins reached the same Panel identity contract. Interactive login and the
full authentication recovery Surface belong to the later application-shell milestone.

## Quality evidence

- Strict TypeScript production build passed for the published M1 source.
- Oxlint and the enterprise architecture boundary checker passed.
- Storybook production build passed.
- Playwright smoke: 3 passed.
- Axe desktop/mobile: 2 passed with zero critical/serious findings.
- npm audit: zero known vulnerabilities at capture time.
- Production JS + CSS: 683,349 raw bytes; 124,696 bytes over Nginx gzip.
- Screenshots: `output/playwright/cockpit-next-m1-public.png` and
  `output/playwright/cockpit-next-m1-public-mobile.png`.

## Rollback rehearsal

The `current` symlink was atomically changed from `m1-20260901b` to retained release `m1-20260901a`. The previous
bundle and API health were verified, then the pointer was atomically restored to `m1-20260901b` and its full index
hash rechecked. Legacy was not involved.

## Scope boundary

M1 deploys a release/API/principal probe only. It does not claim that a business Surface has migrated. Zustand 5 is
locked and the state-ownership registry is present, but the three production client stores remain an M2 concern and
are not part of the published M1 artifact.

After this artifact was published, separate uncommitted M2 work appeared in the shared workspace under
`frontend/frontend-core` and the Next route/platform/state layers. It was not included in this receipt or the public
artifact. Its first isolated Docker build was rejected by strict TypeScript/package-resolution checks, so it must be
reconciled and verified as M2 work before any later release.
