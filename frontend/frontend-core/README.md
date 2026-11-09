# Cockpit frontend core

Pure TypeScript contracts shared by Cockpit frontends. This package deliberately has no React, DOM, PatternFly,
Capacitor or Tauri dependency. It owns canonical route handling, Surface resolution and portable error/state types.

The Web build and the client interface consume the source through the `@frontend/frontend-core` alias. Compatibility tests live beside the
consumer in `../web/ui-contract/core.spec.ts` so the exact migration fixtures remain an executable UI contract rather than
being mislabeled as system E2E.
