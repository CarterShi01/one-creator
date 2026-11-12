# OC Windows Client 与 Field Lab 实施计划

Date: 2026-11-11  
Design: [OC Windows Client 与 Field Lab 闭环设计](oc-windows-client-field-lab-design.md)

## Phase 0 — Freeze the contract

- [x] Confirm Windows x64 is the only desktop acquisition target in this phase.
- [x] Keep macOS unavailable; do not require Mac artifacts for Windows release.
- [x] Reuse the shared protected native runtime and current Windows Client host.
- [x] Keep Docker, Nginx, WSL and Agent runtimes out of local-center onboarding.
- [x] Add tests that prevent the website or release assembly from requiring Mac
  artifacts when the explicitly selected channel is Windows-only.

Exit: the repository states one honest Windows-first contract and does not call
remote-browser testing a local Windows installation.

## Phase 1 — Current-master Windows candidate

- [x] Run the Python facade, Client Host, shared renderer and Web gates.
- [x] Build the protected `windows-x86_64` runtime from exact master, then
  package and execute it on the controlled Windows machine.
- [x] Verify native imports, source inventory, runtime manifest, bundled Web and
  Windows process-tree behavior.
- [x] Package one NSIS installer and record filename, size, SHA-256, source
  revision and signing identity.
- [x] Refuse publication if product `.py`, `.pyi`, `.pyx`, generated C/C++,
  objects, wheels, source maps or source archives are recoverable.

Exit: one sealed installer exists outside the source checkout and can be
independently reverified.

## Phase 2 — Disposable Windows lifecycle

- [ ] Download the candidate through a browser with Mark-of-the-Web.
- [x] Install the private candidate and launch it on a real Windows x64 machine;
  retain a separate clean-state run for the signed website candidate.
- [x] Create a local OC and complete native health checks.
- [x] Complete the real Owner claim and same-account sign-in.
- [x] Enter the complete Workspace, complete the live setup OAuth contract and
  execute a standard MCP read/write round trip.
- [x] Run the same tool call from one authenticated model-backed Agent session.
- [ ] Close to background, restart Windows, verify recovery and data continuity.
- [x] Install an incremented candidate, verify identity/data preservation and atomic upgrade.
- [x] Exercise a deliberately broken candidate and verify automatic rollback.
- [x] Uninstall the app, confirm services stop and data remains; reinstall and
  recover the same Instance.

Checkpoint evidence: [2026-11-11 Windows Client field lab](../evidence/2026-11-11-windows-client-field-lab.md).
Workspace, Codex OAuth and standard MCP read/write passed. A later Windows
Codex login supplied a usable model: the Agent completed OC OAuth, created and
read a manual local Task through Contexture after one allow-once confirmation,
added one PASS comment after a second confirmation, and an independent
read-only model session verified the durable result. Application stop/start
recovery passed, while an OS reboot was denied because the remote session lacks
Windows shutdown privilege. The final unsigned candidate remains intentionally
ineligible for browser/public acquisition.

Exit: a clean Windows environment has completed the newcomer and lifecycle
journeys without repository files, developer Python, Docker or WSL.

## Phase 3 — Official website acquisition

- [ ] Import the operator-owned signed Windows handoff on the Linux publisher.
- [ ] Seal one Windows-only release candidate bound to public verification
  evidence.
- [ ] Publish the exact installer to `oc.enjoyapier.cloud` behind the preview
  gate; keep macOS unavailable.
- [ ] Make Windows the recommended website download only after publication
  verification succeeds.
- [ ] Re-download from the public HTTPS origin on an independent Windows
  machine and repeat install, Authenticode and digest verification.

Exit: a newcomer can start at the website and receive exactly the accepted
installer. No GitHub or registry is in the customer path.

## Phase 4 — Company workstation lived experience

- [ ] Back up the workstation and establish a recovery point.
- [ ] Install the public preview Windows Client as the normal user.
- [ ] Create the workstation-local OC; claim it under the same official account
  as the central OC.
- [ ] Connect the daily Test Agent only to the local OC.
- [ ] Connect the Observer to the central OC and give it a named local
  observation target.
- [x] Make `/api/setup` advertise the verified direct Codex MCP add/login path
  for native Windows and remove the legacy WSL requirement from that path.
- [ ] Run the deterministic onboarding, recovery and upgrade pack.
- [ ] Begin normal daily use and file structured reports to the central Project.

Exit: one real daily-use report travels from local observation to a durable
central Task without copying private transcripts or company source.

### Company-workstation connection boundary

The company workstation is not a remotely managed deployment target. It does
not need a Tailscale address, inbound SSH, Remote Desktop, or a direct control
channel from the Linux operator. Both workstation Agents initiate ordinary
outbound HTTPS connections:

```text
daily Test Agent -> http://127.0.0.1:8787/mcp       -> workstation-local OC
Observer Agent   -> http://127.0.0.1:8787/mcp       -> named observation target
Observer Agent   -> https://carter-oc.enjoyapier.cloud/mcp -> central OC report/control plane
```

The local and central OAuth confirmations use the same OC account. They are
separate audience-bound browser sessions, not separate product accounts or
user-visible service credentials. The Observer must use distinct connection
names so a report cannot be written back to the target by mistake:

```powershell
codex mcp add oc-under-test --url http://127.0.0.1:8787/mcp
codex mcp login oc-under-test
codex mcp add oc-central --url https://carter-oc.enjoyapier.cloud/mcp
codex mcp login oc-central
```

The daily Test Agent connects only to the local Instance:

```powershell
codex mcp add oc-local --url http://127.0.0.1:8787/mcp
codex mcp login oc-local
```

Human work on the workstation is limited to launching the private installer,
approving the two browser OAuth confirmations, supplying the lived-experience
verdict, and allowing a planned reboot. No Windows password, OC password,
access code, OAuth token, company transcript, or source file belongs in the
central Task.

## Phase 5 — Automated repair loop

- [x] Create the central `Windows Field Lab` Project, templates and state
  transitions.
- [x] Register Linux OC Autopilot and Codex as the bounded Fixer worker.
- [x] Route explicitly fingerprint-confirmed defect Tasks to isolated lab
  branches; never let a free-form or healthy report
  publish directly.
- [x] Build, seal and send private candidates through a Windows canary before the
  company workstation.
- [x] Let the Upgrade Steward invoke only the deterministic digest-bound updater
  (private unsigned candidates require the explicit lab-only switch).
- [x] Record private upgrade, health and rollback receipts centrally.
- [x] Generate a bounded credential-free daily observation deterministically on
  Windows and validate/submit it through the protected Linux Observer edge.
- [ ] Record the founder acceptance receipt from the real company workstation.
- [x] Add report deduplication plus local cooldown, retry, daily-task,
  whole-task-time and free-disk budgets.
- [ ] Bind a provider token/cost budget when the Agent adapter exposes trusted
  usage metering; do not infer it from rounds.

Linux Fixer checkpoint evidence:
[2026-11-11 Autopilot live repair loop](../evidence/2026-11-11-windows-field-lab-autopilot-loop.md).
The center dispatched a real Task, the worker reported a failing gate without
forging acceptance, the fixture was repaired, and the next Task published
findings/acceptance and reached `done`. Private candidate upgrade, injected
failure, automatic rollback, model-backed local MCP use, and idempotent
Observer-to-center reporting now pass. Authenticode/public acquisition and the
real company-workstation daily-use round remain separate gates.

The direct-MCP candidate checkpoint used source `d3747ad46604`, app `0.4.3`
and runtime `0.4.1-d3747ad46604`. The retained Windows Instance completed the
controlled upgrade with semantic identity/data preservation, exposed the exact
native Codex add/login path, and passed an independent read-only model-Agent
query after OAuth reauthorization. The redacted, hash-bound receipt was added
idempotently to central Task 7. The steward correction is revision
`97d4948d5`; public acquisition and founder acceptance remain deliberately
open.

Exit: observation -> report -> repair -> candidate -> canary -> workstation
upgrade -> re-observation is repeatable, bounded and auditable.

## Required evidence per candidate

1. Git revision and clean-worktree receipt.
2. Product-source and protected-native inventory.
3. Windows runtime and NSIS artifact manifests.
4. Authenticode verification of installer and installed executable.
5. Browser download and Mark-of-the-Web receipt.
6. Fresh install, first start, Owner claim, sign-in and Workspace screenshots.
7. MCP read/write proof from a new Agent session.
8. Reboot, update, rollback and uninstall receipts.
9. Public-origin digest/range/header verification.
10. Central OC Task containing the redacted final report and founder verdict.

## External authority gate

The implementation can build and fully test an unsigned private lab artifact,
but official Windows availability requires an Authenticode certificate or an
approved remote signing service controlled by the founder. The release pipeline
must fail closed when production signing identity is absent; it must never
silently relabel an unsigned build as release-candidate or stable.

