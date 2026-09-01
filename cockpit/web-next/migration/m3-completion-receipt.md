# M3 completion receipt

- Completed locally: 2026-09-01 18:23 CST
- Scope: semantic design system, PatternFly boundary, F0–F10 Floorplans and Cockpit-owned patterns.
- Product boundary: no business Surface was declared migrated.

## Acceptance evidence

- F0 plus every F1–F10 Floorplan has a named Cockpit business fixture in the Storybook catalogue.
- 1440px and 390px M3 preview screenshots were reviewed in a real Firefox browser.
- Chromium smoke covered public navigation, responsive overflow and keyboard focus.
- Desktop/mobile axe scans reported zero critical or serious violations.
- Touch controls are at least 44px; mobile hides desktop context/detail compression.
- `prefers-reduced-motion`, dark and high-contrast intents are present in the shared token/floorplan layers.
- The architecture checker prevents Surface imports of PatternFly and lower-layer imports of business Surfaces.

## Quality gate

`npm run verify` passed after the complete business-fixture catalogue was added. Storybook production build passed;
application JS + CSS totaled 743,528 raw bytes and 139,972 gzip bytes at the later M4 verification point.

M3 is closed. Its stable preview remains `/milestones/m3`.
