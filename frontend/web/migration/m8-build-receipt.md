# M8 Team + Infra + Architecture release receipt

- Candidate and public release completed: 2026-09-04 (Asia/Shanghai).
- Public revision: `m8-20260904a` at <https://oc-next.enjoyapier.cloud/>.
- Scope: Team capability panorama and Build/Review/Run lenses, Team objects, Infra operations and System Architecture.
- Product decision: M8 is a Next-native capability/load-bearing-path inspection console. Legacy aligns functional
  origins and Authority boundaries only; it does not determine the interaction or visual model.
- Acceptance state: published; ready for Founder experience review.

## Delivered behavior

- Team composes the server-declared Role map into a searchable, layered Cytoscape/dagre graph. Canvas selection,
  keyboard index and `team_node` deep links remain synchronized; viewport state is session-scoped and the accessible
  index reveals large sets in bounded 250-node windows.
- Team Build records reviewed Tasksets and starts bounded dry runs. Review requires an explicit confirmation before
  draft or candidate governance writes. Run keeps provider ceilings, routines, schedules and run receipts together.
  Every write stays behind the existing Team Authority and exposes its audit receipt.
- Team object routes preserve declared Role/resource relationships and never infer capability ownership from file or
  directory names.
- Infra provides four stable observation axes: capability bucket, topology layer, gap and backing capability. A ranked
  exception band, horizontally bounded dense table and inline object inspector keep declarations, assertions, impact
  and recovery paths usable at 1440px, 1024px, effective 200% scale and mobile width.
- Architecture separates runtime and disclosure-only architecture surfaces, restores `role_ref` deep links and keeps
  ancestors when a Role, Skill or Tool matches search. Uses/source evidence remains read-only and source-declared.
- Operations and graph engines are lazy chunks. Ordinary routes do not load Cytoscape or dagre.

## Verification evidence

- `npm run verify` passed after the responsive-index correction: strict TypeScript/Vite build, architecture lint,
  25-Surface/55-action/37-route migration validation, 7 core tests, Storybook build, 33 Chromium end-to-end journeys
  and 38 desktop/mobile Axe scenarios with zero critical or serious violations.
- Nine M8-specific end-to-end journeys cover graph/index/object synchronization, all Team lenses, receipt-bounded
  writes, Infra at effective 200% scale, route-chunk isolation, a 1000+ node Team model and a 1100-Role architecture
  tree.
- Production JS + CSS: 1,429,750 raw bytes; 339,606 gzip bytes. The graph payload is isolated in
  `cytoscape.esm`/`cytoscape-dagre` chunks and the M8 surface remains a separate operations chunk.
- Firefox manual review at desktop and 390px confirmed the selected node, object action and keyboard index remain
  visible with zero console errors/warnings. Evidence:
  `../output/playwright/m8/team-panorama-desktop.png` and
  `../output/playwright/m8/team-panorama-mobile.png`.
- Local and Beijing `index.html` SHA-256 match at
  `cb77f0ee53ae062feea41df43aa8d8ee54c49ed6fe96c69ad8651bd4cc5ce585`.
- Public root, Team deep link, Architecture deep link and a non-root SPA route expose `m8-20260904a`; `/api/health`
  is healthy. Public Firefox preserved the Team deep link through admission and reported zero console errors/warnings.
- Legacy <https://oc.enjoyapier.cloud/> remains HTTP 200 with title `oc-cockpit`.
- Atomic pointer is `releases/m8-20260904a`; `m7-20260904a` and all earlier milestone revisions remain retained.
