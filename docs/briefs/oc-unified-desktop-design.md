# Unified OC desktop and machine-joining design

Date: 2026-11-06
Status: implementation baseline; not a claim that every acceptance gate passes.
Research: [current-state assessment](../research/oc-unified-desktop-delivery-2026-11-06.md).

## 1. User contract

There is one product: OC. Install it to establish an OC or join an existing OC.
The same OC has exactly one brain; a joined machine cannot silently initialize
a second brain when its connection is unavailable.

The default desktop installation includes the product UI and machine-connection
entry. Execution support is enabled only with explicit consent. Additional
dependencies may be acquired through the verified existing lifecycle, not
through shell commands supplied by a remote page.

Users do not choose "desktop client" versus "machine assistant." On another
execution machine, the headless installation is the same OC product without
the window, not a second brand or authority.

Website, Console and Workspace retain their current page responsibilities and
routes. The desktop entry adds install/connect/lifecycle behavior around them.
It does not inject native privileges into those pages.

## 2. External journeys

### A. Establish locally

1. Install OC and open the application before any backend is ready.
2. Select "Start here"; explain local data placement and local service lifetime.
3. Check Docker/runtime/release prerequisites and show actionable failures.
   Do not ask for provider secrets while the machine cannot run the installation.
4. Acquire only an approved signed Personal release and execute the existing
   deployment transaction. Never mark a dry-run as installed.
5. Continue the existing first-owner authorization journey.
6. Open the existing Workspace in an unprivileged application content window.
7. Agent connection and background execution remain separate explicit actions.

The current storage component requires indexing-provider configuration. Guided
fields use the existing validation/private-config helpers rather than requiring
a novice to author JSON. Keys travel only over local stdin/RPC, are never
returned in metadata/diagnostics or placed in argv, and are cleared from the
installer form after each attempt. They are not Agent login credentials.

During development, advanced release/archive/config inputs may expose existing
deployment prerequisites. These are not accepted as a finished novice journey.
Production packaging must supply approved release metadata/tooling and pass the
real install gate before advertising "download and start."

### B. Join an existing OC

1. Select "Join existing OC" instead of creating local data.
2. Enter/import the center endpoint. Require HTTPS except exact loopback HTTP.
3. Probe without accepting credentials in URLs or redirecting to other origins.
4. Show the selected OC for confirmation. An endpoint probe is not device
   authorization and must not display an authorized machine as "ready."
5. Connect through the existing device authorization and per-Agent registration.
6. Only after explicit consent, enable the existing execution Host and verify
   provider readiness/machine linking.
7. Open the Workspace when desired. Joining does not require opening the UI.

Joining requires connectivity to the center only; no links between workers.
LAN discovery, port forwarding automation and mesh networking remain out of scope.

### C. Add agents on one joined machine

Keep the same device identity and Host. Add target-specific registration and
credentials through the existing client. Do not re-enroll the machine or
restart live Host sessions to add an adapter. Installed, authorized, MCP-ready,
Host-online and actually executable remain distinct facts.

MCP registration does not transfer ownership of existing IDE conversations.
Only explicitly created or provider-supported handed-over sessions are managed.

### D. Move the brain

Migration uses the existing backup/restore and recovery boundaries, not a file
copy or automatic promotion. Verify destination, stop conflicting writes,
confirm the authority cutover, then reconnect workers. Retain recovery evidence.
No automatic leader election or multiple writable brains.

A one-click migration UI is a separate acceptance gate; do not label a shortcut
to backup documentation as completed migration.

### E. Disconnect, stop and uninstall

- Closing a window offers an explicit choice when local services or authorized
  execution remain active: cancel, continue visibly in background, or stop/quit.
- Stopping the brain warns that connected machines lose access.
- A joined machine cannot stop the remote brain.
- Disconnection does not delete projects, provider transcripts or workspaces.
- Uninstall uses existing owned-file/revocation rules; never recursively delete
  a user's OC data, Agent state or unrelated files.
- Stop/revocation failure remains visible. Do not reset a connection to
  "unconfigured" while it still has active authority.

## 3. Implementation boundaries

```text
Trusted local onboarding window
        | narrow validated IPC
Electron main process
        | bounded stdin/stdout JSON, no token argv
Packaged OC runtime facade
        +-- Deployment: signed acquisition / doctor / install / lifecycle
        +-- Distribution: enrollment / registration / Host lifecycle

Existing Workspace window -- HTTP/HTTPS --> existing Panel / OC
                (no preload, no Node, no product-management IPC)
```

The Python facade is bundled as a native executable. The installed desktop does
not require system Python or a source checkout. Development may explicitly use
Python 3.12. All child commands use argument arrays, fixed executables and
bounded output; no renderer-provided shell commands.

Local desktop metadata contains role/endpoint/receipts only, not a shadow
business database. Credentials stay in the existing client/private provider
stores. The remote Workspace does not receive local configuration or secrets.

## 4. Runtime protocol

One bounded JSON request per process on stdin:

```json
{"action":"status","input":{},"stateRoot":"<absolute private directory>"}
```

One JSON response:

```json
{"ok":true,"result":{"mode":"join","endpoint":"https://oc.example","phase":"offline"}}
```

Errors are explicit and fail the process:

```json
{"ok":false,"error":{"code":"prerequisite_missing","message":"Docker is not available."}}
```

Actions: `status`, `doctor`, `create`, `join`, `start`, `stop`, `disconnect`,
`connect-agent`, `enable-execution`, `disable-execution`. The facade's documented
request validation is authoritative for exact fields. Mutations require consent.
An unknown completion state cannot be retried under a new identity automatically.

## 5. Desktop host trust boundary

- Local onboarding HTML only gets closed-set product actions.
- Remote content has no preload/Node access and runs sandboxed.
- IPC sender must be the exact trusted local main frame.
- Same-window HTTPS identity redirects stay in the unprivileged browser and
  expose their actual host in the native title. Blocking them for an async
  confirmation would abort existing OAuth navigation. Popups/external browser
  links require confirmation; unsafe protocols and remote HTTP are blocked.
  No certificate-error bypass or arbitrary protocol execution.
- Permissions default to denied unless an explicit product use case is added.
- No command, token, release URL or server change can arrive via a remote page.
- Single-instance behavior avoids accidentally launching a second controller.
- Do not enable desktop startup persistence by default. Enabling a Provider
  whose user service persists across login must explicitly disclose and obtain
  consent for that behavior. Background mode remains visible and stoppable
  through the local controls and tray/menu-bar entry.

## 6. Packaging and release

One desktop product name/identity for Windows and macOS. Package the Python
facade and required owned launchers, not entire source trees or credentials.
Build on Windows and macOS runners, with explicit architectures. Developer
packages and signed releases have different acceptance labels.

Native signature/notarization, approved Personal release metadata, release
provenance and real provider authentication are release gates. No fake signing
identity, bypassed Gatekeeper, mutable install source or unverified download.
Updates initially reuse existing verified deployment/client operations;
desktop replacement uses a new signed installer. Do not invent an unsafe
self-updater for this phase.

## 7. N-machine / M-Agent acceptance model

Baseline simulation: one center plus four workers, each with three adapters
(`claude`, `codex`, `mcp`). Parameterize N and M and test a larger grid too.

Required assertions:

1. Exactly one create operation; workers only join.
2. Exactly one machine enrollment/Host identity per environment, not N*M Hosts.
3. Adding an adapter does not restart a live Host or mutate other machines.
4. Repeat joins/registrations are idempotent and preserve pending operations.
5. Center offline does not create local brains or invent completed commands.
6. One worker offline does not mark the other workers offline.
7. Revoking a worker preserves project data and other machine credentials.
8. Remote stop requests cannot stop the central service.
9. Provider absent, login required and authorization pending are not "ready."
10. Real desktop launch exercises first-run, persisted join, error recovery,
    protected remote content and explicit exit behavior.

Simulations must call production orchestration boundaries with fake transports,
not reimplement a toy network that merely asserts its own behavior.
