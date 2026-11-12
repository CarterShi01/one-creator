# OC desktop acquisition and native test lab

> ⚠️ 历史调研档：这是 2026-11-07 的测试实验室设计快照，不是当前发布状态或现行交付合同。

Date: 2026-11-07

Status: research and validation design; not a production native-release claim.

## Decision

Use four evidence layers. No single browser fixture, Electron test, hosted runner,
or manual screen recording is allowed to stand in for all four.

| Layer | Environment | What it proves | Release cadence |
| --- | --- | --- | --- |
| Source and product contracts | Linux, isolated services and browsers | Shared Workspace behavior, API/authorization boundaries, static edge fail-closed behavior | Every relevant change |
| Native deterministic lifecycle | GitHub-hosted Windows x64, Intel Mac and Apple Silicon Mac | Native build, packaged Electron, silent installer/DMG lifecycle, upgrade and data-preserving uninstall | Every relevant `master` change and release candidate |
| Deployed public acquisition | Browser starts at the selected HTTPS website and downloads only repository-pinned bytes | The public first page, catalog, headers, immutable filename, size and SHA are the same released product | Every website/client deployment candidate and after cutover |
| Human OS-security journey | Fresh interactive Windows 11 and macOS machines | Visible installer/Finder flow, Mark-of-the-Web/quarantine, SmartScreen/Gatekeeper, first launch, permissions, accessibility and recovery copy | Signed release candidate, both architectures |

The existing Electron Playwright suite remains the fastest native interaction
contract. Playwright can automate Electron renderer and main-process behavior,
but its Electron API does not own native OS dialogs. SmartScreen, Gatekeeper,
installer UI, Finder, browser chrome, system permissions and OS accessibility
must therefore run in the fourth layer, not be mocked and reported as end-to-end.

## Recommended machines

### Windows

Use a disposable Windows 11 Enterprise x64 Azure VM with an interactive desktop.
Start from a clean managed image or snapshot for every candidate, connect through
RDP for review, and use Microsoft's `winapp ui` automation for browser chrome,
NSIS, SmartScreen and the installed Electron application. It operates through
Windows UI Automation and covers Win32/Electron applications. Windows Sandbox is
useful for a second clean-install pass, but the VM snapshot is the durable CI
unit because it can retain video, event logs and failure artifacts.

Azure Windows 10/11 client images are a dev/test option only when the Azure
account has an eligible Visual Studio subscription. If that entitlement is not
available, use a separately licensed dedicated Windows 11 host or another
properly licensed disposable provider; do not silently substitute Windows
Server for the user acquisition lane. `winapp ui` can inspect and drive ordinary
browser, installer and Electron windows, but input injection cannot operate on a
locked workstation or UAC secure desktop. Keep the RDP/video session and a human
checkpoint for those OS-security prompts instead of disabling secure-desktop or
system protections.

Do not build a new suite on WinAppDriver. Microsoft marks it as superseded and
points new Windows application testing toward Appium Windows driver or current
Windows tooling. The OC lab should prefer first-party `winapp ui`; Appium is a
fallback only when a required control is not exposed.

### macOS

Use real Apple hardware. Keep one Intel lane and one Apple Silicon lane until OC
stops shipping Intel. AWS EC2 Mac supplies dedicated bare-metal Intel and Apple
Silicon hosts; it has a 24-hour minimum allocation and slower host provisioning,
so reserve/reuse a host for a release-candidate window rather than starting it
for every commit. Connect through SSH for orchestration and Apple Remote Desktop
or VNC for the visible review session.

Use XCUIAutomation/accessibility for Safari, Archive Utility/Finder,
`/Applications/OC.app`, Gatekeeper and the first application window. Apple
Virtualization is useful for rapidly restoring multiple clean macOS guests on a
dedicated Apple Silicon host, but it does not remove the need for an Intel host
while an Intel installer remains public.

### CI integration

Attach the interactive machines as narrowly labeled self-hosted runners after
the owners have established an active logged-in desktop session:

- `self-hosted`, `oc-ui`, `windows-11`, `x64`
- `self-hosted`, `oc-ui`, `macos`, `x64`
- `self-hosted`, `oc-ui`, `macos`, `arm64`

One job owns one clean machine. The job must refuse an existing OC installation,
`~/.oc`, running OC process, nonempty browser download directory, or unexpected
protocol handler. Reset the snapshot/profile after the job; never point tests at
a developer workstation or a real user's OC state.

GitHub-hosted runners remain the deterministic native build/lifecycle layer.
The current explicit labels used here are `windows-2022`, `macos-15-intel` for
x64, and `macos-15` for arm64. GitHub's current official runner table confirms
those architectures; Intel availability is finite, so the label must be reviewed
before August 2027 if OC still ships x64 macOS. Self-hosted runners are also
supported on Windows 10/11 and macOS 11 or later. They are not a reason to weaken
the existing disposable-machine guards.

## Candidate journey

Every native acceptance lane starts from the public website, never a workflow
artifact URL or the build directory:

1. Restore a clean OS snapshot and begin screen/video and system-log capture.
2. Open the exact public HTTPS origin in Edge (Windows) or Safari (macOS).
3. Confirm all platform choices are visible without login and select the lane's
   architecture.
4. Verify the repository-approved catalog, same-origin URL, filename, size,
   content type and SHA-256. Redirects, HTML fallbacks and unavailable files stop
   the journey.
5. Confirm the browser applies Mark-of-the-Web/quarantine; retain its metadata.
6. Complete the visible NSIS flow, or unzip and move `OC.app` to Applications.
   Do not disable SmartScreen/Gatekeeper globally or strip quarantine.
7. Observe the signed publisher/notarization result. An unsigned preview may be
   recorded as an expected release blocker, never silently bypassed as success.
8. Start OC, verify the first window and the create/join/account boundaries, and
   walk the Agent-led setup without claiming that a viewer installed an Agent.
9. Relaunch, replace with an upgrade candidate, and uninstall while preserving
   product/user data according to the existing lifecycle contract.
10. Upload the website screenshot, download receipt, installer UI screenshots,
    first-window screenshot, video, UI automation trace, installer/Gatekeeper
    logs and cleanup receipt. Reset the machine.

## Implemented bridge

The new `OC signed desktop release candidate` workflow now supplies the upstream
artifact producer that the acquisition layers previously lacked. Before native
capacity is allocated, it rejects a source-version split or mutable Personal
coordinates and verifies the exact signed Personal release on Linux with a
hash-pinned Cosign binary. It then creates Authenticode Windows x64 and Developer
ID/notarized Intel and Apple Silicon Mac artifacts on matching hosted runners.
The embedded verifier manifest is sealed to the final OS-signed verifier bytes,
not the unsigned upstream digest. A final Linux job derives one descriptor and
publishable website bundle from the unchanged three artifacts. The workflow does
not deploy or promote stable.

This producer is source- and contract-validated in the current branch, but it has
not produced release evidence: Actions capacity is blocked and the signing and
notarization authorities are external secrets. Its existence closes a code-path
gap, not the release gate.

The artifact-first staging continuation is now implemented as a second protected
workflow. The producer seals the complete tested website/native publication into
one manifest tied to source SHA and workflow run. Staging independently rehashes
that artifact, rejects the production origins/known host/root, copies no source,
rehashes the uploaded distribution on the host, and switches only an isolated
staging symlink after the immutable copy passes again. The remote transaction's
success and checksum-failure preservation paths are locally exercised. Its version-independent Nginx
contract is noindex and serves native downloads only when the physical file
exists. Three browser jobs then perform complete staged downloads against the
sealed descriptor. This path is also source-validated but unexecuted: no separate
staging hostname, certificate, host directories, GitHub Environment or SSH
authority has been provisioned.

`website/scripts/test-public-acquisition.mjs` now makes the deployed first page
and actual browser download a release truth source. The general public check
compares production with checked-in `website/downloads/release.json`; candidate
staging/native lanes instead use the bounded descriptor from the named sealed
candidate artifact. Both reject login/redirect/HTML fallback behavior and can
hash the complete browser-downloaded file. The manual `OC public acquisition
validation` workflow runs all three checked-in public artifacts.

The `OC public native acquisition validation` workflow closes the deterministic
browser-to-native gap on the three matching native runner architectures. An
unprivileged preflight proves the candidate run is the successful producer on
the same master SHA and rehashes its sealed publication; every native lane does
the same before execution. The browser download is handed off as one exact file;
native code independently rechecks the receipt, target, version, directory
contents, size, SHA-256 and signed release state. Windows then verifies
Authenticode on both installer and installed executable and exercises NSIS
install, first window and uninstall.
macOS installs the extracted app in `/Applications`, verifies Developer ID,
Gatekeeper and the stapled notarization ticket, exercises the first window, then
removes the app while preserving isolated product data. Every lane refuses a
non-disposable profile and writes a structured pass/failure receipt containing
the candidate source SHA, workflow run ID, version and descriptor digest.

The Linux public gate still never executes a remote binary. The native bridge
uses Chromium and unattended installation; it does not observe visible Edge or
Safari chrome, NSIS/Finder interaction, SmartScreen/Gatekeeper prompts,
permissions, accessibility, video, upgrade UX, or human comprehension. The
interactive lab above therefore remains a non-substitutable fourth layer.

That fourth layer now has a source-validated orchestration and evidence contract,
not a claimed machine result. `OC interactive native acceptance` verifies the
same candidate provenance before protected Environment approval, then targets
the exact self-hosted labels above. Preflight also requires the successful
deterministic native workflow and verifies its three platform receipts share this
candidate source/run/version/descriptor. Each runner must prove it is a clean active
desktop lab with a persistent disposable-machine marker; Windows additionally
requires the current reviewed `winapp` CLI and Mac requires Xcode. A human/tool
session has up to two hours to provide candidate-bound screenshots, MP4, UI trace,
security log, browser receipt, quarantine receipt and cleanup receipt. The
native download collector generates the browser and quarantine receipts only
after rehashing the single Edge/Safari file against the sealed candidate. The
finalizer hashes every file and refuses incomplete UX/accessibility/upgrade
claims or mutated evidence. This workflow remains unexecuted until the three labs
and a version-coherent candidate exist; it does not provision hardware or pretend
that a template is a passed journey.

## Current release blockers observed on 2026-11-07

- `https://oc.enjoyapier.cloud/` still presents the retired Console/sign-in
  funnel rather than the download-first page from current `master`.
- `/downloads/catalog.json` and an installer-shaped unknown path return the
  Cockpit HTML document with HTTP 200 instead of JSON/native bytes or 404.
- Current desktop source is `0.4.1`; the public descriptor remains the honest,
  unsigned `0.2.1` developer preview and explicitly predates the new Agent-led
  path. They cannot be called one release candidate.
- The canonical `contextoctopus.com` origin was not reachable with a valid TLS
  journey from the validation environment.
- GitHub Actions jobs are currently rejected before their first step because of
  the account billing/spending state. The latest `master` native matrix has not
  executed; adding the `master` trigger or candidate producer does not manufacture
  signed/notarized evidence.
- The repository currently has no protected Environments and no self-hosted
  runners. Its repository-level Actions secret names contain only the existing
  Personal release-host SSH pair, not the Authenticode, Developer ID/notarization
  or isolated staging credentials referenced by the desktop workflows. Billing,
  signing authority, scoped Environments and all three lab registrations are
  separate prerequisites; restoring only one will not make the release runnable.
- The Windows desktop reachable during this audit is an interactive x64 RDP
  session, but it is Windows Server 2022 Datacenter (`ProductType=3`), has an
  already populated shared desktop and lacks `winapp`. It correctly fails the
  Windows 11 clean-lab contract. Edge InPrivate was still safe for a read-only
  public journey and independently reproduced the old login funnel plus the
  `200 text/html` catalog/installer fallbacks; no download or install was attempted.

Do not deploy around these blockers. Restore CI capacity and signing authority,
run the version-coherent candidate workflow, pass all four layers, then cut over
the website and immediately rerun public acquisition against the live origin.

## Official references

- GitHub-hosted runner labels: <https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job>
- GitHub self-hosted runner requirements and labels: <https://docs.github.com/en/actions/reference/runners/self-hosted-runners>
- Playwright Electron automation boundary: <https://playwright.dev/docs/api/class-electron>
- Microsoft Windows app testing direction: <https://learn.microsoft.com/en-us/windows/apps/develop/testing/>
- Microsoft `winapp ui`: <https://learn.microsoft.com/en-nz/windows/apps/dev-tools/winapp-cli/ui-automation>
- Azure Windows client images: <https://learn.microsoft.com/en-us/azure/virtual-machines/windows/client-images>
- AWS EC2 Mac instances and host allocation: <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-mac-instances.html>
- Apple XCUIAutomation: <https://developer.apple.com/documentation/xcuiautomation>
- Apple Virtualization: <https://developer.apple.com/documentation/virtualization>
