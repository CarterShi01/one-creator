# Professional OC desktop workspace: executed evidence

Date: 2026-11-07.
Base: `227d80b005eccbdf21eddf5510cc2b7e9da1506e`, including the independently
delivered MCP OAuth changes fetched during implementation.
Desktop package: `0.4.0`, unsigned Windows x64 developer build.

## Delivered outcome

The native app now hosts the complete shared OC business workspace instead of
putting a full browser shell inside a second installation sidebar. A 56px native
titlebar retains connection/run status and bounded history actions. The remote
view uses the full content width; React owns the complete primary/nested
navigation, entity work surfaces, bottom-left account and keyboard palette.

Browser and desktop use one navigation model, route/controller lifecycle,
component/identity gates, queries/mutations and existing domain surfaces.
`app/workspace/` separates controller, route lifecycle and surface dispatch;
`app/shell/` supplies distinct browser/mobile and desktop compositions.
There is no desktop business database, copied domain implementation, Agent
installer or LLM runtime.

Coverage includes Messages; external Agent observations; Agent runtime,
connections, knowledge and automation; Projects and their overview/content/work,
Task board/DAG; Team roles/build/governance/optimization; Notebook/Architecture;
System access/integrations/health/infrastructure.

Related contracts:
[design](../briefs/oc-desktop-workspace-design.md),
[implementation](../briefs/oc-desktop-workspace-implementation.md),
[current Cockpit architecture](../design/30-interfaces/cockpit.md).

## Executed checks

| Check | Result | What it verifies |
|---|---|---|
| Shared frontend build/type-check and lint | Passed | Production bundle and typed shared composition, including final notification-capability fix |
| Existing frontend test command | 14 Node + 16 core checks passed | Shared route/navigation contracts |
| Final `desktop-workspace.spec.ts`, isolated port 5313 | **48 passed** | Complete routes/entities, representative mutations, component/identity boundaries, command palette, collapse, deep links, responsive/a11y cases, browser/mobile Push preservation |
| Representative existing browser/mobile smoke selectors | **14 passed** | Existing Web/mobile navigation and entities remain compatible |
| Native Node suite | **26 passed** | Closed IPC/actions, URL trust, layout, history, packaging and authentication invariants |
| Native onboarding/account journeys | **6 + 4 passed** | Connection, existing Python viewer, explicit failures, safe menus/history, human PKCE and scoped private SSO |
| Actual Electron + real shared Vite frontend | **1 passed** | Actual business navigation/object tabs, one sidebar, safe focus links, current-route restoration, reload/history and no remote Node/IPC |
| Actual Electron minimum content size | **900 x 640 passed** | Remote width 900, no document horizontal overflow; normal remote bounds x0/y56/full width |
| Windows native runtime build and NSIS package | Passed | Real bundled Python/Electron developer distribution |
| Final package resource check and packaged executable launch | **Passed; 1 journey passed** | Final installed-form executable starts with explicitly isolated state, without a backend |
| Current design index and strict documentation validation | Passed | 127 ADRs, three unrelated nonblocking research warnings retained |

Final desktop contract command:

```powershell
Set-Location cockpit\web-next
$env:OC_NEXT_PLAYWRIGHT_PORT='5313'
npx playwright test --config playwright.ui-contract.config.ts desktop-workspace.spec.ts --workers=2
```

Native shared-frontend test:

```text
npm --prefix desktop run test:workspace
```

The latter supplies the existing Web API fixtures before loading the real
application into the isolated remote view. Its first empty bootstrap document
only permits fixture attachment; all business assertions run against the real
shared frontend. Different Vite test servers use isolated caches to avoid
parallel optimizer contention.

An earlier broader exploratory browser run had 55 passes and one unchanged,
stale Agent-setup-copy assertion failure. That is not reported as a complete
baseline pass. The final focused suites above passed.

## Integration defects caught and corrected

- Automatic Workspace activation previously raced tests querying native status.
  Tests now wait for actual surface activation.
- Same-document external-protocol focus links could leave a canceled pending
  navigation. Safe Account/connection links use the denied-new-window handler,
  preserving the work document and its history.
- Official Account -> private scoped SSO previously landed on plain `/cockpit`,
  losing desktop composition. Native guarded navigation retains the hint only
  on the final known Workspace path and selected origin. The signed callback
  and cookie exchange remain unchanged; the fixture verifies exactly the
  original callback followed by the desktop Workspace request, with no official
  cookie sent to the private service.
- The shared Messages page offered an iPhone/browser-only Web Push panel inside
  the native client. Desktop does not mount that panel or its enrollment queries;
  browser/mobile capability and actual Message queries/mutations are preserved.

## Developer installer and previews

Windows artifact: `desktop/dist/OC-0.4.0-win-x64.exe`.
SHA-256:
`790FB550425EAA6231354BAB76405318F39E73057FD8244E7F58284C0E8EE34E`.

Fixture-backed previews include the actual Electron work surface, Project DAG,
palette and upward account menu. They are session deliverables, not copied
production data or committed generated screenshots. The Electron work-surface
capture excludes the separately hosted native titlebar.

## Deployment and honest remaining boundaries

1. Deploy/build the shared frontend and rebuild/install the native `0.4.0`
   client together. Updating only the Website or server does not upgrade an old
   native installation or its presentation entrypoint.
2. Published `0.2.1` installer links remain immutable and unchanged. This record
   does not claim that the final developer installer is already publicly
   released, signed or installed for users.
3. Windows package checks and executable launch ran locally. Fresh Intel/ARM
   Mac installers, target-native acceptance, signing/notarization and production
   deployment did not run here. The existing cross-platform pipeline now
   includes the shared desktop contracts and actual native workspace journey.
4. Fixtures establish frontend behavior and privilege isolation, not real
   Provider execution, entitlement, multi-machine networking or production SSO.
   The deployment machine must accept those with its actual services and data.
5. Browser/phone Push remains a browser capability. Native notification delivery
   is not implemented. Ordinary bare CLI/IDE Session auto-capture is still not
   implied by MCP enrollment or this desktop refactor.
