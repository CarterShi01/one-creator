# OC desktop and unified machine entry

OC is one product: download it, start your OC here or connect to an existing
OC, then give the enrollment instruction to your Agent. The Agent executes
installation and actively connects; the desktop does not discover or install
Agents or enable their Host.

This directory implements the installed Windows/macOS host and a shared
headless control facade. It reuses Deployment, Distribution and the existing
Workspace. It does not replace Agent runtimes. The Website now starts with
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
- Official identity and the deployed Workspace's existing login remain in force.
  This implementation does not add a local-authentication bypass.

Design and acceptance:

- [Research](../docs/research/oc-unified-desktop-delivery-2026-11-06.md)
- [Detailed design](../docs/briefs/oc-unified-desktop-design.md)
- [Implementation and acceptance](../docs/briefs/oc-unified-desktop-implementation.md)
- [Executed evidence and remaining release gates](../docs/evidence/2026-11-06-unified-oc-desktop.md)
- [Desktop-first acquisition and account design](../docs/briefs/oc-desktop-first-entry-product-design.md)
- [Phase 2 implementation](../docs/briefs/oc-desktop-first-entry-implementation.md)
- [Phase 2 executed evidence and external release blocker](../docs/evidence/2026-11-06-desktop-first-entry.md)
- [Professional workspace design](../docs/briefs/oc-desktop-workspace-design.md)
- [Current workspace acceptance and release boundaries](../docs/evidence/2026-11-07-professional-desktop-workspace.md)

## Account and browser access

For a Linux-hosted center, choose **Connect to an existing OC**, paste the
HTTPS OC address printed by the server's `connection` command, and submit once.
The labeled submit action confirms the selected origin; no second checkbox,
shared API token or pairing code is required. The isolated Workspace then uses
the existing browser identity and private membership rules. Reachability is not
authentication. Server Owner claiming is completed on the server's separate
first-setup journey before ordinary use. Connecting never installs a local
Brain, Docker/WSL, Agent or Host. See the
[Linux center and remote-client acceptance](../docs/runbooks/oc-linux-center-publication.md).

The native account control opens the system browser, asks for explicit approval,
and returns through a short-lived PKCE-bound loopback callback. The main process
sets the official HttpOnly session cookie; neither tokens nor verifiers are
available to the local UI. Account and Workspace share an unprivileged browser
partition with host-only cookies so existing official-to-private SSO can reuse
the account session. Neither remote view has native IPC or Node access.

The account origin comes from approved bundled `officialHome` metadata or the
existing local installation's public official-origin setting, never an Agent
credential or an arbitrary remote page. Before any Brain is installed, the
app's declared public `ocOfficialHome` metadata supplies the product account
service (`https://oc.enjoyapier.cloud`, the active official entry while the
canonical brand domain awaits ICP filing). Signing in therefore does not require
Docker, a Personal runtime release, or creating a Brain first. An account-service
outage never blocks an already usable private OC. Account logout does not
disconnect machines or stop authorized Agents.

`contextoctopus://open`, `contextoctopus://account` and
`contextoctopus://connection` open the installed app or its focused settings.
All query parameters, fragments, other actions, and authority-changing links
are rejected. Opening a public link cannot switch the Brain, enroll a machine,
or enable execution. Desktop installation registers the same scheme on both OSes.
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
npm ci --prefix desktop
npm --prefix desktop test
python3 -m unittest discover -s desktop/runtime_tests -v
npm --prefix desktop run test:ui
npm --prefix desktop start
```

`OC_DESKTOP_PYTHON` can select an explicit development Python executable.
Packaged apps ignore that override.

The local onboarding window is privileged only through a closed IPC API. The
existing Workspace opens separately with no preload, no Node integration,
context isolation and sandboxing. It never gets product-management IPC.
One native titlebar stays visible around connection, Account and Workspace
content. The top-right control shows role/reachability and opens native settings.
The shared frontend loads with `surface=desktop`, supplying the complete OC
business navigation and bottom account footer without a second Web product bar.
Remote content uses full-width `WebContentsView` with no preload or native IPC
below the 48px titlebar. The native utility sidebar is hidden while remote
content is displayed.
A verified ready connection opens Workspace on relaunch; a stopped, installed local OC is
started through the existing lifecycle first. Failures leave the local recovery
window visible instead of opening a blank remote page.

Connecting opens the actual Workspace immediately. Returning from native
connection settings preserves the current entity/deep link rather than loading
the default page again. The titlebar offers closed Back/Forward/Reload controls;
they cannot supply an arbitrary URL, command or native state option.
`contextoctopus://connection` focuses settings only and never switches the Brain.
Safe native-focus links open through the denied-new-window handler, preserving
the current document and history. Official-to-private SSO retains desktop
presentation only on its final canonical Workspace URL, without changing the
signed handoff/callback or credentials.

The shared desktop/browser architecture is described in
[desktop workspace design](../docs/briefs/oc-desktop-workspace-design.md).
The current client-first architecture and interaction inventory is in
[client-first interaction design](../docs/briefs/oc-client-first-interaction-design.md).
The complete React client is independently owned by `cockpit/desktop`, not the
Web package; shared feature/auth/query code belongs to `cockpit/workspace`.
The host keeps the selected OC origin and private authentication unchanged.
Desktop HTML/assets and Web HTML/assets can publish independently.
Windows native controls share the titlebar; the visible OC button keeps all
application menus accessible. macOS retains native traffic lights and system menus.
`npm run test:workspace` exercises the actual Electron-hosted shared frontend,
using the existing Web fixtures and checking complete navigation and view
isolation. It is separate from the native controller's `test:ui` fixture suite.

The renderer has no `connect-agent`, `enable-execution`, `disable-execution`,
legacy `disconnect` or enrollment `join` action. `connect-view` records browser presentation
only; Workspace itself authenticates and authorizes business access. Offline
disconnect and viewer uninstall never revoke independently installed Client or
Host services. Legacy desktop-owned execution metadata is preserved for explicit
compatibility cleanup, not silently adopted by the new viewer role.

Current design and implementation:
[final entry contract](../docs/briefs/oc-agent-led-entry-design.md) and
[deployment acceptance](../docs/briefs/oc-agent-led-entry-implementation.md).

## Build on the target operating system

Create an isolated Python environment and install `requirements-build.txt`.
`build_runtime.py` uses `desktop/.venv` if present, otherwise the invoking Python.

Windows:

```powershell
python3 -m venv desktop\.venv
desktop\.venv\Scripts\python.exe -m pip install -r desktop\requirements-build.txt
npm --prefix desktop run build
npm --prefix desktop run dist:check
npm --prefix desktop run dist
```

macOS:

```sh
python3 -m venv desktop/.venv
OPENSSL_STATIC=1 desktop/.venv/bin/python -m pip install -r desktop/requirements-build.txt
npm --prefix desktop run build
npm --prefix desktop run dist:check
npm --prefix desktop run dist
```

`build` creates an unpacked native developer application. `dist` creates the
platform installer (NSIS on Windows, DMG/ZIP on macOS). Builds are native; do not
call a cross-compiled or configured target a passed native acceptance run.
Artifacts are under `desktop/dist`; the native facade is under
`desktop/build/runtime/oc-runtime`.
`dist:check` executes the frozen dependency/resource closure and reads the
packaged OC icon through Electron; it does not merely check that files exist.
These checks use isolated temporary state, not the user's installed OC.
On Intel macOS, if `cryptography` must build from source, keep
`OPENSSL_STATIC=1`: dynamically linking it to Homebrew OpenSSL can collide with
CPython's separately bundled `libssl.3.dylib`. The frozen self-check validates
the real cryptographic binding rather than accepting a successful compilation.

### Resource-only Mac developer archives

When only the JavaScript, UI, version, or bundle metadata changes, the existing
`scripts/package-validated-mac.cjs` can reuse the exact native payload from the
successful two-architecture hardware run `42246580152`. This is a separate
developer ZIP packaging path, not a claim of a new Mac execution or a substitute
for signed/notarized production release.

Run in an isolated Linux workspace with the locked desktop dependencies,
`unzip`, Python 3, and access to the committed source repository:

```sh
node desktop/scripts/package-validated-mac.cjs x64 \
  /inputs/OC-0.2.0-mac-x64.zip /outputs/x64 /source-repository
node desktop/scripts/package-validated-mac.cjs arm64 \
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
signing identity and approved Personal release metadata; macOS also requires
Apple signing/notarization configuration. Do not supply fake identities.
Stage approved public assets in the ignored `desktop/release-inputs/` directory:
`personal-release.json` and `tools/cosign.exe` (Windows) or `tools/cosign` (macOS).
Include the verifier's upstream license as `tools/COSIGN-LICENSE`.
The build copies only these named assets beside the facade. Do not put signing
credentials in this directory; signing credentials remain in the native build
environment.

The metadata is placed beside the facade as `personal-release.json`, with an
approved HTTPS `releaseUrl`; existing signature verification still applies.
Production also bundles the approved native Cosign executable under `tools/`;
its SHA-256 must match `cosignSha256` in that metadata. A missing verifier is a
packaging failure, not a prerequisite silently transferred to a novice user.
Windows also requires `installerImage` (the approved Personal installer OCI
digest) and `installerVersion`. The approved HTTPS `officialHome` origin supplies
the existing account/owner flow without asking a novice for another server URL.
Production metadata accepts only these five
public fields. Private configuration, credentials and machine-specific paths
must never be shipped in it; advanced development inputs remain local requests.
The verifier digest must describe its final OS-signed bytes. Production packaging
therefore seals the packaged verifier before the outer application signature:
Windows records the copied verifier after Authenticode processing; macOS signs the
inner verifier with the selected Developer ID identity, records that digest, and
excludes only that exact path from the later recursive signer. The existing
`afterSign` hook rechecks the final bytes. Do not repair a mismatch by disabling
verification or editing a sealed app.

`scripts/prepare-release-inputs.cjs` is the only automated input preparer. It
downloads the exact Cosign v3.1.4 asset and license from Sigstore's immutable
release, enforces checked-in SHA-256 values, and accepts only the versioned
Personal archive path, digest-pinned installer image and approved public origins.
The Linux x64 asset is used only by the candidate trust preflight; Windows and
macOS builds embed their matching native asset. `verify_personal_release.py`
then performs the existing bounded acquisition and fixed GitHub Actions identity
verification once before any signed native jobs are allocated.

The native runtime includes Python and dependency notices under
`third-party-notices/`. Electron/Chromium notices remain in the application
distribution. The checked-in OC icon can be regenerated from its owned SVG with
`npm --prefix desktop run icon:generate`; no remote assets or fonts are fetched.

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
npm --prefix desktop run test:packaged
CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only npm --prefix desktop run build:upgrade-fixture
CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only npm --prefix desktop run test:lifecycle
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
[`docs/runbooks/oc-desktop-interactive-acceptance.md`](../docs/runbooks/oc-desktop-interactive-acceptance.md).
