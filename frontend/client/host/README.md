# OC desktop and unified machine entry

OC is one product: download it, start your OC here or connect to an existing
OC, then give the enrollment instruction to your Agent. The Agent executes
installation and actively connects; the desktop does not discover or install
Agents or enable their Host.

This directory (`frontend/client/host`) implements the installed Windows/macOS
host: the Electron main process, preload, packaging and native tests. The
interface it shows is the sibling renderer `frontend/client`, bundled into the
installer. The headless control facade it freezes and ships (`runtime.py`) is
the Python package at the repository's `desktop/`. It reuses
Deployment and Distribution. It does not replace Agent runtimes. The Website now starts with
direct native downloads; `/account` is the canonical shared Account/settings
view, while `/console` and `/app` remain compatibility redirects.

## Status and honest boundaries

This is a developer implementation, not a signed production distribution.
Missing release metadata, Docker, authorization or execution prerequisites are
errors/pending states, not success. A UI fixture is not a real machine admission.
Native macOS CI configuration alone is not evidence that a Mac run has passed.
Earlier native-baseline evidence links a successful Windows/Intel Mac/Apple
Silicon run, including installer lifecycle tests. The current `0.4.1` workspace
record separately documents local Windows checks and remaining Mac release gates.

- Establishing locally needs the existing signed Personal release. After the
  prerequisite check, guided indexing-provider fields generate the canonical
  private configuration; ordinary users do not author JSON. An existing private
  configuration file remains an advanced alternative.
- Agent-executed enrollment uses the existing device authorization and per-target
  configuration. Windows Agent execution retains the existing WSL boundary.
  A Windows desktop viewer does not require WSL, Docker, an Agent, or Provider
  credentials to connect to its OC.
- A usable UI connection does not authorize an Agent or prove real execution.
- Migrating a brain remains governed by existing backup/restore/cutover
  procedures. There is no automatic failover or multi-master sync.
- Every data request is authenticated by the server as the signed-in human
  Account. This implementation does not add a local-authentication bypass.

Design and acceptance:

- [Research](../../../docs/research/oc-unified-desktop-delivery-2026-11-06.md)
- [Detailed design](../../../docs/briefs/oc-unified-desktop-design.md)
- [Implementation and acceptance](../../../docs/briefs/oc-unified-desktop-implementation.md)
- [Executed evidence and remaining release gates](../../../docs/evidence/2026-11-06-unified-oc-desktop.md)
- [Desktop-first acquisition and account design](../../../docs/briefs/oc-desktop-first-entry-product-design.md)
- [Phase 2 implementation](../../../docs/briefs/oc-desktop-first-entry-implementation.md)
- [Phase 2 executed evidence and external release blocker](../../../docs/evidence/2026-11-06-desktop-first-entry.md)
- [Professional workspace design](../../../docs/briefs/oc-desktop-workspace-design.md)
- [Current workspace acceptance and release boundaries](../../../docs/evidence/2026-11-07-professional-desktop-workspace.md)

## Connection, sign-in and account

Official snapshot links use the existing `contextoctopus` OS protocol with a
new, closed `import-share` action:

```text
contextoctopus://import-share?instance=<official-instance-id>&share=<share-id>[&origin=<encoded-https-origin>]
```

Only these identifiers and an optional validated HTTPS/loopback origin are
accepted. The link carries no credential, approval, command, package or
auto-connect flag. Opening it does not switch the current OC. For another OC,
the person first disconnects and confirms the target through the existing
connection/device-login flow. The renderer retains the non-authorizing intent
when the host clears routes during that transition, then verifies
`/v1/account/sharing/status` against the requested official instance ID.
It opens the exact received share's local preview only after that check;
Project/Team acceptance remains an explicit human action. Cancelling withdraws
the intent. Existing `connect`, `open`, `account` and `connection` links keep
their previous behavior.

An address-less local target carries its instance ID only and must be opened
on its own computer. Do not invent a loopback address on another computer.
This action needs the updated native host as well as the renderer; updating
only the server or website does not teach an older installed host a new
action. OS registration and signed installer checks remain release-machine
acceptance tasks.

For a Linux-hosted center, choose **Connect to an existing OC**, paste the
HTTPS OC address printed by the server's `connection` command, and submit once.
The labeled submit action confirms the selected origin; no second checkbox,
shared API token or pairing code is required. The device then signs in to that
OC (below) and the workspace follows its private membership rules. Reachability is not
authentication. Server Owner claiming is completed on the server's separate
first-setup journey before ordinary use. Connecting never installs a local
Brain, Docker/WSL, Agent or Host. See the
[Linux center and remote-client acceptance](../../../docs/runbooks/oc-linux-center-publication.md).

Signing this device in uses the OC's own device login, not the official
website. The main process (`lib/device-auth.cjs`) opens the system browser at
`<OC>/v1/auth/client/start` with a one-time loopback callback
(`http://127.0.0.1:<port>/oc-client/callback`) and a PKCE verifier; the person
signs in to the OC in the browser and approves the device; the main process
exchanges the code at `/v1/auth/client/exchange` for a per-device `app_session`
credential. The credential acts as the human Account (never machine admission),
is revocable on its own under members/credentials, and is sealed in the OS
keychain via Electron `safeStorage` (`lib/credential-store.cjs`). Neither the
credential nor the verifier is ever available to the page.

The whole interface is served from `oc-app://workspace` (`lib/app-protocol.cjs`);
the server only answers data requests. The page calls `window.oc.api.request`,
and the main process (`lib/api-proxy.cjs`) forwards only `/v1/` paths to the
currently connected origin with the device credential attached. Before entering
the workspace the client reads `GET /v1/server-info` and refuses an incompatible
`api_contract`.

Account management (**账户与套餐**) opens the official website's `/account` in
the system browser. The official origin comes from the local installation's
public official-origin setting or the app's declared public `ocOfficialHome`
metadata (`https://oc.enjoyapier.cloud`, the active official entry while the
canonical brand domain awaits ICP filing), never an Agent credential or an
arbitrary remote page. An
account-service outage never blocks an already usable private OC.

`contextoctopus://open`, `contextoctopus://account` and
`contextoctopus://connection` open the installed app, the official account page or
the connection screen. `contextoctopus://connect?origin=<https-origin>` opens the
connection screen with that OC pre-filled; the person still confirms and signs the
device in (`lib/app-link.cjs`). All other query parameters, fragments, actions and
authority-changing links are rejected. Opening a public link cannot switch the
Brain, enroll a machine, or enable execution. Desktop installation registers the same scheme on both OSes.
Registration belongs to the installer/bundle metadata, not each app launch, so
an unpacked preview or packaged smoke test does not overwrite the user's handler.
Windows NSIS installs the per-install-context handler and removes it only after
successful cleanup and only when its command still belongs to this installation.
The URI follows a `--` delimiter and cannot become a native state-directory option.
An Account app-link arriving during first-run inspection waits for the runtime
operation to finish instead of presenting a busy-operation error.

## Develop

Node.js 22+ and Python 3.12 are development prerequisites. The installed package
bundles the Python facade and does not depend on system Python.

From the repository root:

```text
npm ci --prefix frontend/client/host
npm --prefix frontend/client/host test
python3 -m unittest discover -s desktop/runtime_tests -v
npm --prefix frontend/client/host run test:ui
npm --prefix frontend/client/host start
```

`OC_DESKTOP_PYTHON` can select an explicit development Python executable.
Packaged apps ignore that override.

`npm --prefix frontend/client/host run app:build` (`scripts/build-app.cjs`) builds
`frontend/client` and copies it to `frontend/client/host/app`; `build` and `dist` run it first.

The window loads only the bundled interface. The preload (`preload.cjs`) exposes
a small `window.oc` bridge — `api.request`, `auth` (status/signIn/cancel/signOut),
`server` (invoke/compatibility/onState), `openAccount`, `openExternal`,
`selectFile` and `openMenu` — and every call is validated again in the main
process (`lib/policy.cjs`). No remote page is loaded into the app window.
The connection screen (`/connect` in the same app: become primary / connect an
existing OC, first Owner setup, device sign-in, start/stop the local server,
Agent instructions and uninstall preparation) and the workspace are the same
React application. A verified ready connection opens the workspace on relaunch;
a stopped, installed local OC is started through the existing lifecycle first.
Failures stay on the connection screen instead of opening a blank page.
Windows native controls share the titlebar; the OC button keeps all application
menus accessible. macOS retains native traffic lights and system menus; see
[macOS](#macos) for what differs there.

The shared feature/auth/query code belongs to `frontend/workspace`; the client
renderer is `frontend/client`. See
[client-first interaction design](../../../docs/briefs/oc-client-first-interaction-design.md)
and [frontend restructure design](../../../docs/briefs/contextoctopus-frontend-restructure-design.md).
`npm run test:ui` (`ui-tests/`) runs the Electron journeys against fixtures.

The renderer has no `connect-agent`, legacy `disconnect` or enrollment `join`
action, and the desktop has no execution toggle: OC never runs Agents, which
connect over MCP and claim Tasks themselves. `connect-view` records the
selected connection only; the server authenticates and authorizes business access. Offline
disconnect and viewer uninstall never revoke independently installed Client services.

Current design and implementation:
[final entry contract](../../../docs/briefs/oc-agent-led-entry-design.md) and
[deployment acceptance](../../../docs/briefs/oc-agent-led-entry-implementation.md).

## macOS

The macOS client is the same application as the Windows one. What follows is
only what the system does differently. None of it has run on a Mac yet: it was
written against the documentation and checked by the unit tests and, for the
layout, in a browser. The acceptance steps are in
[`docs/runbooks/oc-desktop-mac-acceptance.md`](../../../docs/runbooks/oc-desktop-mac-acceptance.md).

- **Window.** The window has no title bar; the native buttons sit over the
  top-left corner (`lib/mac-chrome.cjs` centres them on the 48px connection
  header or the 40px workspace header as the window moves between the two). The
  interface leaves that corner free and the window is moved by its top strip
  (`data-platform="darwin"` rules in `desktop-workspace-shell.css` and
  `connection.css`). In full screen macOS takes the buttons away; the window
  reports that (`window.oc.windowState`) and the interface takes its corner
  back. The screens shown before the shell borrow a strip that only macOS
  renders. Windows has none of these rules.
- **Menus.** `commandMenuTemplate(commands, invoke, "darwin")` puts the published
  commands inside the menus every Mac application has: About, Services and Hide
  under the application's name; system edit roles, so that editing also works in
  native dialogs; a Window menu with Close (Cmd+W), Minimise and Zoom. With no
  window showing, `macIdleMenuTemplate` offers the way back and the way out.
  Quitting is always the product's own command, never the system role, so the
  question cannot be bypassed.
- **Closing.** Closing the last window hides it (`lib/mac-lifecycle.cjs`): OC
  stays in the Dock, the OC on this computer keeps running, notifications keep
  arriving. Nothing is asked because nothing is stopped. Quitting (Cmd+Q, the
  menu, the Dock) asks the same question as on Windows. "Keep running in the
  background" hides the windows; there is no tray icon, and the Dock menu
  carries the tray's entries. Coming back from the Dock shows every window that
  was hidden.
- **Updating.** `lib/mac-updater.cjs` reads the same signed release manifest as
  Windows and takes the `macos` installer for this CPU, which must be a zip
  holding `OC.app`. `scripts/mac-apply-update.sh` applies it after OC has quit:
  it checks the archive's SHA-256 again, unpacks it, checks version and
  signature, moves the installed application aside, puts the new one in place,
  checks health and the data that must be kept, and opens it. Any failure after
  the swap moves the previous application back, and so does being interrupted
  (logging out, shutting down), which the receipt records as `interrupted`. The receipt (`oc.mac-client-update/1`) has the
  fields of the Windows one. Once OC has quit the script never ends silently:
  a Mac that is not in the state the client saw gets a `failed` receipt and OC
  is opened again.
  - The installed application is the rollback baseline, so no installer is
    cached. In-app update is unavailable, with the reason shown, when OC runs
    from a disk image, from a translocated download, or from a location this
    person cannot write.
  - Signature and channel must agree: `dev-preview` is unsigned or ad-hoc
    signed; every other channel is Developer ID signed, notarized, and of the
    same team as the installed application.
  - The script never removes a quarantine attribute, changes a Gatekeeper
    setting or asks for administrator rights.
  - `tests/mac-apply-update.test.cjs` runs the script with stand-ins for the
    macOS tools. That proves the order of the steps, the swap and the way back;
    it proves nothing about the real tools.
  - `scripts/mac-update-rehearsal.sh <zip>` runs the installed application's
    own update script against a zip built on a test Mac, for the acceptance
    run. It checks no release signature and is not shipped.
- **Journeys.** `ui-tests/macos.spec.cjs` drives the real main process on a
  Mac (window buttons, menus, closing and the Dock, the quit question) and is
  skipped elsewhere; `ui-contract/macos-window.spec.ts` checks the layout in a
  browser on any system.
- **State directory.** `--oc-state-root` under `/tmp`, `/var` or `/etc` is named
  by its real location under `/private`, because the runtime refuses a path
  that traverses a link.
- **Local OC.** Services run under `deployment/native/parent_guard.py`, which
  ends them when the supervisor is gone; macOS has neither Linux's parent-death
  signal nor Windows' Job Objects.

Every place where the client treats the two systems differently is listed in
`tests/platform-ledger.json` with what the other system does there.
`tests/platform-ledger.test.cjs` fails when such code is added or changes, so
the entry is written at that moment; what is left for later goes in its
`deferred` list.

A release manifest of scope `all-desktop` lists three installers. Clients
released before this section was written accept only `windows-first`, so the
official manifest must not change scope until those Windows clients have been
updated; see the handoff in
[`docs/briefs/mac-client-catchup-handoff.md`](../../../docs/briefs/mac-client-catchup-handoff.md).

## Build on the target operating system

The installer carries the whole OC center: `scripts/build-runtime.cjs` runs
`deployment/native/build_bundle.py`, which assembles `build/runtime/` from the
pinned CPython (`deployment/native/locks/python.json`), the hash-locked
`core` environment, the product, the facade and the Web
Workspace build. It needs Python 3.12 with `uv`, and network access to
the package index and the CPython release (or `OC_PYTHON_ARCHIVE` +
`OC_PYTHON_SHA256` for a local archive).

The product and the facade ship without Python source: the builder compiles
them into one native library (`deployment/native/protect.py`, ADR 0153) with a
pinned toolchain it downloads itself, so no compiler has to be installed. The
first build on a machine takes about five minutes longer; later builds reuse
the compile cache (`.gen/native-cache`, or `OC_NATIVE_CACHE`). `OC_SOURCE_PRODUCT=1`
builds a developer runtime that keeps the sources; `OC_DESKTOP_RELEASE=1`
refuses it.

```sh
python ops/source_manager.py prepare --id contexture
python -m pip install uv==0.13.7
npm --prefix frontend/client run build
npm --prefix frontend/web run build
npm --prefix frontend/client/host run build        # unpacked developer application
npm --prefix frontend/client/host run dist         # installer (NSIS on Windows)
npm --prefix frontend/client/host run dist:check
```

`dist:check` runs a fresh-install status probe with the bundled interpreter,
both from `build/runtime` and from the packaged application, and reads the
packaged icon through Electron. Optional inputs: `OC_RUNTIME_PLATFORM`,
`OC_RELEASE_ID`, `OC_WEB_DIST`.

### macOS packages from a Linux machine

An unsigned Apple-chip package can be cross-built on Linux: the runtime builder
takes `--platform macos-arm64` (the protected library is cross-compiled, the
dependencies are fetched as macOS wheels) and electron-builder can write the
macOS `zip` target there. Signing, notarization and the `dmg` need a Mac. The
exact commands are in section 2b of
[`docs/runbooks/oc-desktop-mac-acceptance.md`](../../../docs/runbooks/oc-desktop-mac-acceptance.md).

An Intel Mac runtime cannot be built at present, on any machine: the locked
`cryptography` release has no x86_64 macOS wheel and dependencies are
binary-only. See R13 in
[`docs/briefs/mac-client-catchup-handoff.md`](../../../docs/briefs/mac-client-catchup-handoff.md).

### Resource-only Mac developer archives

This path predates the bundled native runtime: its pinned baseline is the
`0.2.0` hardware run, whose native payload no current release can reuse. It is
kept until a new Mac baseline exists; build on a Mac instead.

When only the JavaScript, UI, version, or bundle metadata changes, the existing
`scripts/package-validated-mac.cjs` can reuse the exact native payload from the
successful two-architecture hardware run `42246580152`. This is a separate
developer ZIP packaging path, not a claim of a new Mac execution or a substitute
for signed/notarized production release.

Run in an isolated Linux workspace with the locked desktop dependencies,
`unzip`, Python 3, and access to the committed source repository:

```sh
node frontend/client/host/scripts/package-validated-mac.cjs x64 \
  /inputs/OC-0.2.0-mac-x64.zip /outputs/x64 /source-repository
node frontend/client/host/scripts/package-validated-mac.cjs arm64 \
  /inputs/OC-0.2.0-mac-arm64.zip /outputs/arm64 /source-repository
```

The script pins the input archive hashes and native source revision. It refuses
dirty application sources, changed native inputs, new application dependencies,
wrong CPUs, and production mode. It uses electron-builder's custom distribution
support, rebuilding the ASAR from current sources instead of carrying the old
application archive forward.

Before publishing a ZIP it verifies:

- every frozen-runtime file, symlink, permission, and byte digest is unchanged;
- all Mach-O executable bytes and permissions match the hardware-tested input;
- the current ASAR files, version, public account origin, and header integrity;
- the actual `CFBundleURLTypes` registration in the generated plist;
- ZIP CRC, executable permissions, and native framework symlinks.

Each archive has a `.provenance.json` recording its source revision, acceptance
baseline, hashes, unchanged native inventories, and `freshMacExecution: false`.
Unzip it and move `OC.app` to Applications; unsigned preview warnings still
apply. A native-source change must return to the real Mac build/acceptance path.

The native facade also supports headless product operations using the same
stdin JSON protocol as the desktop. It is not a second branded machine app.
An example fresh status request is:

```json
{"action":"status","input":{},"stateRoot":"<absolute private state directory>"}
```

The default desktop and headless state root is the same `~/.oc/product`; existing
client credentials remain in `~/.oc/client`. The selected state root must be private and stable. Never point a test at a
real installation or copy client credentials between machines.

## Distribution gates

`OC_DESKTOP_RELEASE=1` enables the production packaging gate. It requires a
signing identity (macOS also Apple notarization) and a complete bundled runtime
whose `runtime.json` names an exact release identity, the approved official
account origin and the Web Workspace build. There are no separate Personal
release coordinates or installer images any more: the OC center is part of the
application. Do not supply fake identities.

Upstream notices ship in place: CPython's license under `runtime/python/` and
each Python package's license inside its `*.dist-info`, indexed by
`runtime/THIRD-PARTY-NOTICES.txt`. Electron/Chromium notices remain in the
application distribution.

The CI workflow runs unit tests, isolated Electron journeys and native developer
builds on Windows x64, macOS Intel x64 and macOS Apple Silicon. Signing, real server installation, real device approval,
provider execution, upgrade and data-preserving uninstall are additional release
acceptance gates, not silently waived by those tests.

The manual `OC signed desktop release candidate` workflow is the production
candidate producer. It accepts one source-coherent version and immutable Personal
release coordinates, requires Windows certificate secrets plus macOS Developer ID
and notarization secrets, and builds on `windows-2022`, `macos-15-intel` and
`macos-15`. Each lane verifies its final signer state and sealed runtime before
uploading exactly one installer/archive. A Linux assembly job derives the website
descriptor and exact edge routes from those three bytes, runs source/browser/edge
checks with required downloads, and uploads one publishable website candidate.
It does not deploy, promote `stable`, or substitute for the interactive OS journey.

An equivalent operator-owned producer is available for controlled Windows and
Mac build machines when GitHub-hosted runners are unavailable. It enforces the
same master/source, signing, notarization, packaged-runtime and native receipt
gates, exports three source-bound handoffs, and lets the Linux publisher import
only their exact bytes. See
[`docs/runbooks/oc-desktop-owned-native-release.md`](../../../docs/runbooks/oc-desktop-owned-native-release.md).

The separate `OC desktop candidate staging acceptance` workflow is the only
artifact-first continuation. It downloads one named candidate run, verifies its
closed publication manifest, requires approval through the
`oc-desktop-staging` Environment, refuses known production targets and publishes
only to the isolated staging root. Three Linux browser jobs then fully download
and hash the Windows x64, Mac x64 and Mac arm64 artifacts from staging. Native
execution still belongs to `OC public native acquisition validation`; the
interactive Windows/macOS security journey remains a fourth, human-visible gate.

## Quit and recovery

- Closing an unconfigured app does not leave a background product service.
- A configured app offers cancel, visible background operation, or stop/quit.
- Stopping the brain warns about connected machines.
- A joined machine cannot stop the remote brain.
- Stop failure keeps the app visible and reports the failure.
- Missing/offline state never creates a new local brain.
- Uninstall does not automatically delete application data, projects or Agent
  state. Credential revocation and runtime ownership follow existing ledgers.

## Installed lifecycle

The local `--oc-state-root=<absolute-directory>` launch option selects explicit
product metadata and its browser profile. Defaults remain `~/.oc/product`.
The renderer cannot supply this option or change the native operation scope.
It is used for disposable packaged-app checks; normal Agent credentials retain
the existing per-machine Client authority.

Before removing OC on macOS, use **卸载前准备**. The same strictly confirmed
`prepare-uninstall` operation stops only owned local execution and, on a joined
machine, revokes that machine's own connection. A local brain is stopped but its
role, private configuration, receipts and data are retained for reinstallation.
Failure or unknown revocation is not reported as safe removal.

Windows NSIS invokes this operation before deleting application files and blocks
unsafe removal. Version replacement/reinstallation skips credential revocation;
it must not accidentally turn an update into leaving the OC network.

Native lifecycle verification is deliberately restricted to disposable CI:

```text
npm --prefix frontend/client/host run test:packaged
CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only npm --prefix frontend/client/host run build:upgrade-fixture
CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only npm --prefix frontend/client/host run test:lifecycle
```

The lifecycle job installs the real native artifact, launches the bundled app
without a backend, replaces it with a different version, verifies retained data,
checks refusal of unsafe removal, and removes only its own installation. Do not
set the CI guard on a shared workstation to run system installer tests.

### Public-download native acceptance

The stricter release-candidate bridge starts at the deployed HTTPS website on
the same native runner that will execute the artifact. The browser step requires
an exact same-origin catalog and URL, performs a complete browser download, and
checks size and SHA-256 before placing the single approved file in a clean handoff
directory. The native step independently rechecks the receipt, bytes, target,
release version and signing state before any execution.

`npm run test:public-native` is guarded by `CI=true`,
`OC_DESKTOP_LIFECYCLE_CI=ephemeral-only`, and
`OC_PUBLIC_NATIVE_CI=ephemeral-only`. It additionally requires the exact
candidate source SHA, workflow run ID, version and an explicit bounded descriptor
from that sealed candidate artifact; it does not substitute the repository's
older preview descriptor. On Windows it verifies both installer and
installed-executable Authenticode identities, installs with NSIS, launches the
real first window, prepares removal, uninstalls, and checks scheme/data cleanup.
On macOS it extracts the browser artifact, installs `OC.app` into `/Applications`,
checks code signing, Gatekeeper and the stapled notarization ticket, launches the
real first window, prepares removal, deletes the app, and checks data isolation.
The source package version and public descriptor version must match.

The manual `OC public native acquisition validation` workflow first verifies the
named candidate run came from the successful signed-candidate workflow on the
same master SHA, then independently rehashes that publication before allocating
the three native lanes: `windows-2022` x64, `macos-15-intel` x64 and `macos-15`
arm64. Each lane reverifies the candidate and writes its source/run/version plus
descriptor digest into native evidence.
It is deterministic native evidence, not the human OS-security journey: it uses
Chromium and unattended native operations, so it does not claim visible Edge or
Safari chrome, NSIS/Finder interaction, SmartScreen/Gatekeeper prompts,
permissions, accessibility, video, or upgrade UX. Those remain separate
interactive release gates.

### Interactive OS-security acceptance

`OC interactive native acceptance` is the protected, human-visible fourth lane.
It targets only dedicated self-hosted Windows 11, Intel Mac and Apple Silicon Mac
runners with active desktop sessions and a reviewed `~/.oc-interactive-lab.json`
marker. Candidate provenance and bytes are verified before approval and again on
each machine; preflight also requires all three candidate-bound deterministic
public-native receipts. Dirty/shared/headless labs fail before a browser opens.

The job prepares a bounded evidence workspace and waits while an operator uses
Edge/`winapp ui` or Safari/XCUIAutomation to execute download, quarantine,
visible install/security, first-window copy and accessibility review, relaunch,
separate-snapshot upgrade and uninstall. `interactive:capture-download` rehashes
the one browser file and reads Mark-of-the-Web/quarantine instead of accepting a
handwritten download claim. `interactive:finalize` hashes the exact screenshots,
video, traces and receipts; the waiting job independently verifies them. This
orchestration does not fabricate automation output and cannot reset a
cloud/hypervisor snapshot. Provisioning and the full procedure are in
[`docs/runbooks/oc-desktop-interactive-acceptance.md`](../../../docs/runbooks/oc-desktop-interactive-acceptance.md).
