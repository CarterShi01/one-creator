# OC professional desktop workspace: implementation plan

Date: 2026-11-07.
Contract: [shared workspace and shell design](oc-desktop-workspace-design.md).

## Ordered implementation

1. Inspect latest master and preserve user work; trace the native double-shell
   layout and Web route/navigation/entity boundaries.
2. Extract a presentation context and shared workspace controller/surface
   dispatch from existing frontend code, preserving route and query behavior.
3. Implement desktop shell with complete shared navigation, bottom account
   entry, keyboard jump palette and restrained token-driven styles.
4. Wire native host to the desktop presentation URL and full-width work surface.
   Native utility pages remain isolated from remote domain views.
5. Refine native connection/bootstrap styling and operational menus so the app
   reads as one product, not three competing frames.
6. Validate domain coverage and behavior through fixture-backed browser and real
   Electron journeys; preserve browser/mobile tests.
7. Update current architecture/UI documentation and record exact execution
   evidence; commit only scoped sources and related generated records.

## Ownership

Native host owns windows/views, origin selection, local Brain lifecycle and
human PKCE/cookie handling. Shared React owns business navigation, entity UI,
route restoration, query/mutation state and component filtering.

The desktop presentation hint is not a trust boundary. Remote content stays
unprivileged even when rendering a desktop-style shell. Native connection and
Account focus links do not carry arbitrary URLs, commands, paths or credentials.

## Required verification matrix

- Browser `/cockpit` and desktop `/cockpit?surface=desktop`: same primary and
  nested destinations, component filtering and principal-scoped queries.
- Messages, Agent connections/knowledge/automation, Project overview/content/
  work, Team sections, Notebook, Architecture and System sections load the
  existing domain surfaces; unavailable fixtures explain absence.
- Native Electron-connected UI: full shared frontend from a local fixture
  server, exactly one sidebar, measured work bounds, safe app links, reload/
  Back/Forward, account and connection recovery.
- Desktop palette/collapse/long-label/minimum-window keyboard and accessibility.
- Existing private/human login, revoked membership, hidden components, offline
  and Provider errors remain actual gates.
- Official Account -> private scoped SSO -> Workspace retains desktop
  presentation without rewriting signed exchange/callback URLs or cookies.
- Desktop does not offer phone/browser-only Push opt-in; browser/mobile retain
  their existing notification capability and enrollment.
- No native Agent install/Host activation, no business state in native files.
- Standard builds/type-check/lint and current documentation validation.
- Production signing, fresh target-native installers and real runtime
  Session control are not inferred from local UI fixtures.

## Deployment handoff

Build/redeploy the shared frontend and native app together; an old shared bundle
will still show browser chrome inside the newer desktop host. Keep the matching
frontend revision visible in diagnostics rather than silently claiming parity.
Published prior installers stay immutable and accurately versioned until a new
native release is built/validated on target operating systems.

The deployment machine verifies real OC identity and complete domain APIs with
its actual data. Local fixtures prove presentation/navigation/mutation wiring,
not real Provider entitlement or cross-machine execution.
