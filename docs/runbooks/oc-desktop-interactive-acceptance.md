# OC desktop interactive native acceptance

Status: source contract implemented and locally validated; no Windows/macOS lab
run has been executed by this validation branch.

This is the fourth and human-visible release layer. It starts at the same staged
HTTPS website as a person, uses Edge on Windows 11 or Safari on macOS, retains
Mark-of-the-Web/quarantine, walks the visible installer and OS-security result,
reviews the first OC window and copy, then proves relaunch, upgrade and uninstall.
It does not replace deterministic hosted-runner lifecycle tests, and those tests
do not replace this journey.

## Lab topology

Provision three dedicated, disposable machines and attach their self-hosted
GitHub runners with all of these labels:

- Windows 11 x64: `self-hosted`, `oc-ui`, `windows-11`, `x64`;
- Intel Mac: `self-hosted`, `oc-ui`, `macos`, `x64`;
- Apple Silicon Mac: `self-hosted`, `oc-ui`, `macos`, `arm64`.

The Windows lane must be a properly licensed Windows 11 workstation VM or host,
not Windows Server. Run the GitHub runner interactively in the same logged-in
desktop session as Explorer; a service-session runner is rejected. Install the
Microsoft `winapp` CLI, keep Edge's dedicated test profile empty, and retain RDP
or another visible review channel. `winapp ui` is currently public preview, so
pin and record its reviewed version instead of silently accepting an update.

Both Mac lanes use real Apple hardware. Run the self-hosted runner as the active
console user, install the reviewed Xcode/XCUIAutomation version, and pre-authorize
only the dedicated lab user for Accessibility and Screen Recording. Use Safari
with an empty dedicated profile. AWS EC2 Mac is suitable for reserved release
windows but its dedicated-host minimum and provisioning time should be planned;
an owned Mac mini lab is also valid. Apple Silicon virtualization can accelerate
fresh snapshots for arm64, but cannot replace the Intel lane while x64 remains
published.

Create protected GitHub Environment `oc-desktop-interactive` and require a
release operator approval. Do not place signing keys or production credentials
on these runners. Each machine needs a reviewed clean snapshot and this marker at
`~/.oc-interactive-lab.json` (use the lane's exact target and tool version):

```json
{
  "schema": "oc.interactive-lab/1",
  "target": "windows:x64",
  "machine_id": "oc-win11-ui-01",
  "automation_version": "winapp-ui-REVIEWED_VERSION",
  "disposable": true,
  "profile_dedicated": true,
  "snapshot_restore_required": true,
  "ui_automation_authorized": true,
  "screen_recording_authorized": true
}
```

The workflow refuses an existing OC installation/process, `~/.oc`, protocol
handler, nonempty browser download directory, wrong architecture, wrong OS,
headless Windows service session, inactive Mac console user, missing `winapp`, or
missing Xcode. A marker is an additional assertion, not a substitute for these
checks.

## Dispatch and operator handoff

Only after candidate assembly, isolated staging browser acquisition and all three
deterministic public-native lanes pass, dispatch `OC interactive native
acceptance` from `master` with the same candidate run ID, source SHA, version,
candidate canonical origin, staging origin and acquisition host allowlist, plus
the successful `OC public native acquisition validation` run ID. Enter
confirmation `RUN-INTERACTIVE-CANDIDATE`. The unprivileged job verifies the
producer workflow and sealed publication, downloads exactly three deterministic
native receipts and binds their candidate identity before an Environment approval
can allocate a lab.

Each lab job reverifies those bytes and prints its repository checkout, empty
browser download directory and evidence workspace. The operator keeps the job
open while working in the active desktop session:

1. Begin video and automation tracing. Use `WINAPP_UI_WORKFLOW_ID` for one
   cooperative Windows flow; use the reviewed XCUIAutomation target on Mac.
2. Open the printed HTTPS origin in Edge/Safari. Confirm that all three native
   choices are visible without login and that architecture wording is explicit.
3. Download the lane's file through the browser into the printed empty directory.
   Run the printed `capture-download` command. It refuses extra files, rehashes
   the sole download against the sealed descriptor, reads native quarantine
   metadata, and writes the `oc.public-acquisition/1` and quarantine receipts;
   do not compose either receipt by hand.
4. Record `Zone.Identifier` (`ZoneId=3`) on Windows or
   `com.apple.quarantine` on the Mac download and extracted app. Do not strip it.
5. Walk NSIS or Finder/Applications visibly. Record the named signer and the real
   SmartScreen/Gatekeeper result. `allowed-without-warning` and a reviewed
   `prompt-allowed` are valid; a block is a failed candidate. Never disable OS
   security globally.
6. Review the first OC window, create/join/Account separation, Agent-led wording,
   keyboard order and a Narrator/VoiceOver smoke pass. The UI must not claim an
   Agent was installed merely because instructions were shown.
7. Relaunch successfully. Collect the upgrade pass from a separately restored
   guest/lab session: install the recorded previous version, then upgrade to this
   candidate. The orchestration runner may remain alive while evidence is copied
   back from that isolated session. The fresh and upgrade snapshot IDs and the
   previous version must be distinct. If no trustworthy previous release exists,
   this gate remains open; do not mark upgrade as passed.
8. Uninstall visibly. Confirm app/process/protocol removal and the documented
   preservation of product data. Record that snapshot restoration is still
   required.

## Evidence workspace

`interactive:prepare` creates `journey.template.json`. Complete it honestly and
place exactly these files beside it:

```text
homepage.png                 download-receipt.json
quarantine-receipt.json      installer.png
security-result.png          first-window.png
relaunch.png                 upgrade.png
uninstall.png                journey.mp4
automation-trace.log         system-security.log
cleanup-receipt.json
```

`download-receipt.json` and `quarantine-receipt.json` must come from the native
download collector printed by the job after the Edge/Safari download, for
example:

```text
node frontend/client/host/scripts/interactive-acceptance-evidence.cjs capture-download <evidence-root>
```

The quarantine receipt uses schema `oc.interactive-quarantine/1`; the cleanup
receipt uses `oc.interactive-cleanup/1`. Their exact fields are enforced by
`frontend/client/host/lib/interactive-acceptance.cjs`. Edit only the prepared template, then
run the finalizer command printed in the job log, for example:

```text
node frontend/client/host/scripts/interactive-acceptance-evidence.cjs finalize <evidence-root>
```

The finalizer verifies every required human claim and receipt, computes size and
SHA-256 for all 13 files, writes `journey.json` plus a digest-bound completion
marker, and removes its temporary context. The waiting job independently
revalidates the final directory and uploads it. A missing, linked, extra, changed
or implausibly small artifact fails closed.

## Pass and recovery

All three jobs must reference the same candidate source/run/version/descriptor
and pass. Approval, screenshots or a video alone are not success. After evidence
upload, restore every machine to its reviewed snapshot before reuse; the workflow
prints this requirement but cloud/hypervisor reset remains an operator-owned
infrastructure action. Failed evidence is retained for diagnosis and never
authorizes production promotion.

Official implementation references:

- Microsoft winapp CLI and installation: <https://learn.microsoft.com/en-us/windows/apps/dev-tools/winapp-cli/>
- Microsoft UI Automation commands: <https://learn.microsoft.com/en-nz/windows/apps/dev-tools/winapp-cli/ui-automation>
- Apple XCUIAutomation: <https://developer.apple.com/documentation/xcuiautomation>
- GitHub self-hosted runner labels: <https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job>
- AWS EC2 Mac: <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-mac-instances.html>
