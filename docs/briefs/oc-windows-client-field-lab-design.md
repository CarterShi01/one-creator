# OC Windows Client 与 Field Lab 闭环设计

Date: 2026-11-11  
Status: accepted for implementation  
Scope: Windows x64 first; macOS frozen until the Windows contract is accepted

## 1. Outcome

An ordinary Windows user starts at `https://oc.enjoyapier.cloud`, downloads one
Windows installer, installs OC, and chooses either:

1. **Start this computer's OC.** The installer carries the same protected native
   OC runtime used by Linux. It starts a local Instance, opens the Owner claim
   and sign-in journey, and then opens the complete Workspace.
2. **Connect to an existing OC.** The Client verifies an HTTPS origin, completes
   the OC's own browser sign-in, and opens the same Workspace without installing
   a second Instance.

No Docker, WSL, Nginx, system Python, GitHub Release, GHCR or package registry is
part of either customer journey. Product-owned Python is compiled into the
protected native library. Every customer byte comes from the official website.

The installed Windows Client is a product shell and lifecycle owner, not a
second OC architecture. The local and cloud shapes share `deployment.native`,
the OC App API, data model, Workspace build, account authority and backup
format. The shell owns only Windows installation, OS credential sealing,
protocol registration, local process lifecycle and the bundled interface.

## 2. Honest current boundary

The repository already contains the Windows Client, protected Windows runtime
builder, NSIS lifecycle, device login, local-center flow and hardware acceptance
tests. The official website nevertheless advertises Windows as unavailable.
Earlier Windows VPS acceptance proved remote browser access to a Linux center;
it did not prove the public Windows download and fresh-install journey. A prior
protected runtime run is useful evidence but cannot substitute for the final
installer built from current master.

Windows support is complete only after one current-master installer passes the
full public journey below. macOS artifacts stay unavailable and no Mac parity
work blocks Windows.

## 3. Product and security boundaries

- One official account may own both a central OC and a Windows-local OC. They
  remain independent Instances with distinct data and Instance IDs.
- Agent OAuth grants, device sessions and machine credentials are internal
  scoped authority. They never become a second user-visible account or password.
- The official website distributes bytes and owns private-preview admission. It
  does not proxy or synchronize a customer's Instance.
- The public bootstrap/page may be anonymous, but protected installer bytes stay
  behind preview admission until the founder explicitly opens the channel.
- The release descriptor binds version, source revision, filename, size,
  SHA-256, platform and signing identity. The installer and its embedded runtime
  are verified independently before publication.
- Production Windows publication requires Authenticode. An unsigned or
  self-signed artifact may be used only in a named disposable lab and is never
  presented by the official website as a release candidate or stable build.
- Publisher credentials stay on the controlled release side. Windows test
  machines can download and install signed candidates but cannot publish them.
- Uninstall stops product-owned processes and preserves user data by default.
  Explicit data deletion is a separate confirmed action.

## 4. Newcomer journey

```text
official website
  -> private-preview admission
  -> Download for Windows
  -> browser download preserves Mark-of-the-Web
  -> Windows verifies publisher and launches installer
  -> install OC for the current user
  -> first launch
  -> Start this computer's OC
  -> native preflight (OS, disk, runtime, ports, assets)
  -> create and start the local Instance
  -> official Owner claim in the system browser
  -> same-account sign-in and device approval
  -> Workspace ready
  -> copy the live Agent setup instruction
  -> Agent connects to this local OC through MCP
```

The journey must resume safely after closing the window, a failed network call,
a restart, or an already-consumed claim. It must never reset an existing
Instance to make onboarding appear successful.

## 5. Windows lifecycle contract

The installer is per-user in the first release. It installs one product,
registers `contextoctopus://`, and carries a self-contained x64 runtime. The
native supervisor is detached from the visible window and owns its child process
tree through a Windows Job Object. The Client may hide to the tray while a local
OC is running.

Required lifecycle states are:

```text
unconfigured -> creating -> owner-pending -> sign-in-pending -> ready
ready -> stopped -> ready
ready(vN) -> backup -> upgrading -> ready(vN+1)
upgrading -> failed-health -> rolled-back(vN)
ready -> prepare-uninstall -> application-removed + data-preserved
```

Updates use a separate `lab`, `preview` or `stable` release channel. The updater
downloads only an exact signed descriptor and immutable artifact, creates a
whole-Instance backup before a schema change, switches atomically, performs a
bounded health check, and restores the previous version and backup on failure.
An Agent may request and observe an update; deterministic product code performs
the verification, mutation and rollback.

## 6. Field Lab topology

```text
daily Test Agent -> Windows local OC (system under test)
Observer Agent --read/test--> Windows local OC
Observer Agent --MCP report--> central Linux OC
central OC --Task/Message--> Linux Fixer (Codex + OC Autopilot)
Fixer -> tests -> lab branch -> protected candidate
candidate -> disposable Windows canary -> company workstation
company workstation -> Observer -> central OC
```

The company workstation is the lived-experience authority but not the first
canary. Candidate order is:

1. disposable clean Windows VM;
2. restrictive Windows environment (standard user, Defender, proxy where
   available);
3. company daily workstation;
4. older or lower-resource Windows machine;
5. Linux reference Instance when a platform/core split is unclear.

The Test Agent connects only to the local OC and retains its real accumulated
daily context. The Observer has an explicitly named central connection and a
local observation target. It does not read or upload the Test Agent's private
transcript. The Upgrade Steward is a separate task and authority even when the
same Agent product hosts it.

## 7. Durable feedback, not chat-only reports

The central OC Project is `Windows Field Lab`. Each observation becomes a Task
or is deduplicated into an existing Task. A Message only wakes the responsible
Agent. Every report records:

- test-run ID, source (`daily`, `regression`, `onboarding`, `upgrade`, `chaos`);
- local Instance ID, OC version and full source revision;
- Windows build, locale, CPU, memory, free disk, Defender/proxy posture;
- Agent products and versions, without model credentials or transcripts;
- shortest reproduction, expected and actual behavior;
- redacted logs, screenshots and evidence hashes;
- severity, reproducibility and rollback impact;
- fixing commit, candidate identity and acceptance result;
- founder verdict: `符合`, `有摩擦`, `错误`, or `未演练`.

The issue lifecycle is:

```text
observed -> triaged -> reproduced -> fixed -> candidate
         -> canary-passed -> workstation-upgraded
         -> founder-accepted -> closed
```

Failures enter `blocked` or `rolled-back`; retries are bounded and duplicate
fingerprints do not create unbounded repair loops.

## 8. Automation levels

- **L0:** a person starts both Agents; reports and upgrades are manual.
- **L1:** Observer writes structured central Tasks; Fixer prepares a lab branch.
- **L2:** Linux Autopilot wakes Codex, runs bounded repair tasks and publishes a
  candidate only after all gates pass. Founder approves merge/promotion.
- **L3:** deterministic low-risk fixes may merge after clean canary and company
  workstation acceptance; security, migration and account changes remain human
  gated.

This conversation is not a persistent worker. Automatic wake-up requires the
published Linux OC Autopilot registered to the central OC, scoped to this
repository and Project, with time, retry and token budgets.

The local runner additionally enforces budgets that OC cannot raise remotely:
daily task starts, whole-task wall time, restart/round limits and minimum free
disk. Daily usage survives process restarts. Exceeding a task limit stops its
session and returns it for human handling; low disk consumes no daily task
slot and triggers claim backoff. Provider token/cost limits remain a separate
gate until the Agent adapter supplies authoritative metering.

## 9. Acceptance

Windows is not advertised as available until all of these are true:

- current-master protected x64 runtime and installer contain no product source;
- production artifact and installed executable pass Authenticode verification;
- website download, size, SHA-256, Content-Type, range and immutable headers
  match one sealed candidate;
- fresh browser download, NSIS install, first launch, local create, Owner claim,
  sign-in, Workspace and Agent MCP connection pass on a clean Windows machine;
- close/background, reboot recovery, stop/start, backup, update, rollback and
  uninstall-preserving-data pass;
- an existing local Instance survives repair and upgrade without identity or
  data replacement;
- Defender remains enabled and no instruction asks the user to weaken system
  protection;
- the company workstation completes a real daily-use cycle and the central OC
  receives a redacted, reproducible report;
- anonymous visitors cannot obtain held product bytes during private preview.

## 10. Implemented private upgrade boundary (2026-11-11)

The repository now contains
`frontend/client/host/scripts/windows-field-upgrade.ps1` for the private Field
Lab. It is not a public updater and does not discover releases from GitHub or
from an unsealed "latest" URL. An Upgrade Steward supplies exact candidate and
rollback installer paths, SHA-256 values, application versions and protected
runtime release IDs.

The steward fails closed on an unsigned artifact or installed executable. The
only exception is the explicit `-AllowUnsignedPrivateCandidate` switch used by
the held, non-public lab while the commercial Authenticode identity is not yet
available. It safely stops the installed product, fingerprints the Instance,
database, installation ID and encrypted device-session file, installs with
NSIS, probes the bundled facade and `/v1/server-info`, and compares every
fingerprint before resuming the visible Client. A failed install or health
probe installs the separately digest-bound rollback artifact and repeats the
same health and preservation gates.

Exit status and receipt status are deliberately different from a false pass:

- `0` / `accepted`: candidate is running and preservation passed;
- `2` / `rolled-back`: candidate failed, the previous candidate is healthy;
- `1` / `rollback-failed`: neither candidate acceptance nor recovery is proven.

The first native drill upgraded the retained Windows lab Instance from
`0.4.1-26ad1f60bbde` to a versioned `0.4.2` fixture. A second drill installed a
`0.4.3` canary, injected a post-install health failure and automatically
returned to `0.4.2`. Both drills preserved the same Instance ID, creation time,
native placement, `oc.db`, installation ID and encrypted device-session bytes.
This closes the private canary/rollback mechanism; it does not satisfy the
signed public-download or clean company-workstation acceptance gates above.

The Observer handoff is `oc-autopilot field-report validate|submit`. It accepts
the legacy local-Instance `oc.windows-field-observation/1` and the current
`oc.windows-field-observation/2`: bounded JSON objects with environment,
short reproduction, expected/actual behavior, founder verdict, candidate
identity and hashes of already-redacted evidence. Unknown fields, transcript
content, credential-shaped values, unredacted evidence, unsafe filenames and
linked input files fail before any network call. A submission either creates a
manual, unattended-false, fingerprint-idempotent central Task or, with
`--task-id`, adds one fingerprint-deduplicated comment to that Project Task.
This is the durable Observer-to-center edge; it does not give the Observer
automatic repair, merge or release authority.

Routing to repair is a distinct operator action. The operator must select the
manual source Task and confirm the exact validated report fingerprint. The
Fixer refuses healthy observations, detached reports, fingerprint changes and
automatic-Task chaining; it also requires a configured Git project with
`worktrees=always`. A successful route creates one idempotent automatic Task
pinned to the local machine and selected Agent. Its authority ends at a
protected private candidate: merge, website publication and founder verdict
remain outside that Task.

The currently released OC Automation matrix remains Linux x86_64/arm64. In
this phase the Windows Agent writes the redacted JSON and a connected Linux
Autopilot performs validation/submission; alternatively, a Windows Agent that
already has the central OC MCP may implement the exact same Task/comment
contract. The document must not describe `oc-autopilot` as an installed
Windows command until a protected Windows OC Automation package has its own
native build and clean-machine acceptance.

For the private Field Lab, `windows-field-observe.ps1` removes the need for an
Agent to hand-compose a healthy daily report. Version 2 records the explicit
Client mode: `create` keeps the local Instance, loopback and read-only SQLite
checks; `join` checks the installed Client plus one HTTPS central origin and its
direct OAuth MCP contract; `unconfigured` proves the first-launch shell without
inventing a local Instance ID. It reads no conversations, browser sessions,
credentials or arbitrary logs and performs no upload. It atomically emits the
strict observation for the protected Linux Observer to validate and submit. A
failing health check produces a high-severity report and nonzero exit, but still
needs the independent fingerprint-confirmed route before any repair Task can
exist.

When passed an exact `-UpgradeReceipt`, the same collector validates the closed
`oc.windows-field-upgrade/1` shape and converts `accepted`, `rolled-back` or
`rollback-failed` into an upgrade observation. It records only the attempted
candidate identity, final result and receipt filename/SHA-256; it never copies
the receipt body, local path or failure log into the report. A recovered
rollback is high severity and therefore reviewable/routable, while a healthy
accepted upgrade remains a non-routable `severity=none` observation. The
collector also refuses a completed receipt whose declared final version does
not match the installed runtime.

