# M12 accessibility, performance and rollback report

## Accessibility and responsive behavior

- The retained desktop/mobile Axe catalogue has zero critical or serious findings.
- Keyboard journeys cover Shell navigation, dialogs, focus trap/return and Provider enter/exit controls. Graphs retain
  an accessible, progressively disclosed index.
- Effective 200% scale, 390px width and long CJK values remain within the document width; dense tables keep local
  horizontal scroll. Reduced motion collapses animation/transition timing; forced-colors maps product tokens to system
  colors. Desktop browser and mobile Web are the active acceptance targets.

## Performance budget

- `migration/m12-performance.json` remains the release-performance artifact name for compatibility. M12 established a
  400,000-byte total gzip baseline; the Founder approved the v2.6 revision on 2026-09-09 after the post-M12 Task,
  Session, Context and TeamOps product increments. The current limits are no minified JS/CSS chunk above 500,000
  bytes, total JS/CSS at or below 450,000 gzip bytes, representative DOM interactive below 10 seconds and JS heap
  below 256 MiB where Chromium exposes the metric.
- Cytoscape/dagre load only after Team panorama requests its graph. Ordinary Today/Knowledge routes do not fetch it;
  Omnigent remains an independent iframe origin with no SDK in the application bundle.
- Existing 1,000+ Team/Intent/Architecture and 1,100 Infra/Role stress fixtures preserve 250-row progressive windows.
  The generated performance report fails the release if a chunk or total budget is exceeded.

## Release and rollback

- `npm run rehearse:release` copies the built candidate into an immutable release directory, atomically changes a
  relative `current` symlink, verifies the exact index SHA-256, injects a post-switch P0 and atomically restores the
  known-good artifact.
- `migration/m12-rollback-rehearsal.json` records the result. Static rollback requires no database rollback because
  Next introduces no schema migration or alternate Authority.
- Remote release uses the same immutable-directory and symlink mechanism. The canonical cutover runbook adds an exact
  Nginx backup and automatic configuration restore on failed public smoke.
