# M10 mobile Web application completion receipt

- Local completion: 2026-09-04 (Asia/Shanghai).
- Scope: desktop Web + installable mobile Web application, following the Founder platform decision in
  `m10-platform-scope-decision.md`.
- Delivery state: local acceptance complete; included in unified public candidate `m12-20260904a`.
- Native status: Capacitor/iOS and Tauri/Windows are deferred and absent from the worktree.

## Delivered behavior

- The same 25-Surface Next application is installable as a standalone PWA with branded 192/512 maskable icons,
  stable application identity and direct Today/Assistant/Workbench/Space shortcuts.
- The service worker caches only shell/static assets. It never caches `/api/*`; offline navigation presents an
  explicit fail-closed page and live surfaces show a safe-area-aware offline banner.
- The mobile Shell now has complete Today/Assistant/Workbench/Space/More navigation. More provides direct Knowledge
  and System entry instead of treating Knowledge as an implicit catch-all.
- Context and More sheets lock background scroll, trap Tab, support Escape/backdrop close, focus their first control
  and restore focus to the invoking button.
- Browser Back/Forward remains the route authority. Online/offline and foreground lifecycle flow through the shared
  platform bridge; foreground restoration refreshes Account state.
- A pre-existing Today metadata min-content constraint was fixed: long CJK/meta content no longer expands a 390px
  page to 413px. All Floorplan slots now allow their responsive content to shrink without hiding local table scroll.

## Verification evidence

- Full `npm run verify` passed: architecture lint, strict TypeScript/Vite build, 25-Surface/55-action/37-route
  migration validation, 10 core tests, Storybook build, 42 Chromium smoke journeys and 43 desktop/mobile Axe
  scenarios with zero critical or serious violations.
- M10-specific tests cover installability, icon sizes, safe-area viewport, Authority cache exclusion, More→System,
  modal focus return, online/offline recovery and the static offline shell.
- Production JS + CSS + service worker: 1,469,211 raw bytes; 353,582 gzip bytes. No application chunk exceeds 500kB;
  the 435,334-byte Cytoscape engine remains route-isolated.
- Firefox manual review at 390px confirmed exact 390px document width, More initial focus, System navigation and zero
  online console errors/warnings. Offline network errors were expected and accompanied by the explicit product
  status rather than a false success state.
- Manual evidence: repository-root `output/playwright/m10/mobile-more-firefox.png`,
  `output/playwright/m10/mobile-system-firefox.png` and `output/playwright/m10/mobile-offline-firefox.png`.

M10 was not deployed independently under the unified post-M8 cadence; it was published with M9/M12 as
`m12-20260904a` after the final release gate passed.
