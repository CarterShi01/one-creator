# M12 parity and route report

- Evaluated: 2026-09-04 (Asia/Shanghai).
- Current release scope: desktop Web + installable mobile Web, per ADR-0131 and `m10-platform-scope-decision.md`.
- Matrix result: all 25 product Surfaces are `complete`; 24 are Next-native migrations and Workbench Execution is
  the declared Omnigent Provider boundary. All 55 actions are `migrate` or `provider`; unknown is zero.

## Product parity

- Read Surfaces keep loading, empty, unavailable, stale and failure states separate.
- Writes use the existing Panel/OC App Authority, preserve confirmation for high-impact actions and display returned
  receipt/audit state. Next owns no second write model.
- Omnigent owns terminal, files, transcript and diff. Cockpit owns Task/Attempt/Session context, safe entry/return and
  Provider availability; no Provider SDK or credential is embedded in the Next bundle.
- No product Surface links to Legacy as its implementation. Legacy remains only the deployment-level rollback path.

## Route compatibility

- `route-fixtures.json` has 37 stable/legacy fixtures with zero duplicate ids or unresolved query parameters.
- Pure contract tests canonicalize and resolve all 37 fixtures. The browser-controller sweep applies all 37 direct
  URLs, including legacy parameter migration, and a Project Task detail refresh retains object/material/detail state.
- Existing journeys cover Back/Forward, list→detail, Context navigation, mobile More, selected object, scroll bounds
  and focus restoration. Nginx SPA fallback retains path/query rather than redirecting to a parameter-free home page.

Executable gates: `npm run check:migration`, `npm run check:release`, `ui-contract/core.spec.ts` and
`ui-contract/release-quality.spec.ts`.
