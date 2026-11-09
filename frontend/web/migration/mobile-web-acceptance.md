# M10 mobile Web acceptance

## Install and lifecycle contract

- Web manifest uses standalone display, stable `/` identity/scope, 192px and 512px maskable icons and four primary
  product shortcuts.
- Service worker caches only the static shell/assets. `/api/*` Authority reads/writes are never cached; navigation
  without a network resolves to an explicit offline page instead of stale business data.
- The viewport opts into safe areas. Bottom navigation and offline status respect the safe-area tokens.
- Browser online/offline and visibility lifecycle flow through the platform bridge; foreground restoration refreshes
  Account state.

## Navigation and interaction contract

- Bottom navigation contains Today, Assistant, Workbench, Space and More.
- More is a modal sheet with direct Knowledge and System destinations. Opening focuses Close, Tab remains within the
  sheet, Escape/backdrop closes it and focus returns to More.
- The depth sheet follows the same focus/scroll-lock rule. Browser Back/Forward remains the route authority.
- All product controls used in mobile smoke paths are at least 44px; dense tables remain locally scrollable rather
  than creating page-level horizontal overflow.

## Evidence state

- Automated acceptance covers all desktop/mobile Surface scenarios plus explicit More→System, focus return,
  offline/online recovery, fail-closed offline shell and manifest/cache-policy assertions.
- Firefox 390px manual screenshots and interaction evidence are recorded under `../output/playwright/m10/` after the
  final local gate.
- Physical-phone experience review is useful product feedback but is not being represented as native iOS acceptance;
  native iOS is outside the current scope decision.
