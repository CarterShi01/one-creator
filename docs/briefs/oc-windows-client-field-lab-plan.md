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

- [ ] Run the Python facade, Client Host, shared renderer and Web gates.
- [ ] Build the protected `windows-x86_64` runtime from exact master on the
  controlled Windows machine.
- [ ] Verify native imports, source inventory, runtime manifest, bundled Web and
  Windows process-tree behavior.
- [ ] Package one NSIS installer and record filename, size, SHA-256, source
  revision and signing identity.
- [ ] Refuse publication if product `.py`, `.pyi`, `.pyx`, generated C/C++,
  objects, wheels, source maps or source archives are recoverable.

Exit: one sealed installer exists outside the source checkout and can be
independently reverified.

## Phase 2 — Disposable Windows lifecycle

- [ ] Download the candidate through a browser with Mark-of-the-Web.
- [ ] Install into a fresh directory and launch it.
- [ ] Create a local OC and complete native health checks.
- [ ] Complete the real Owner claim and same-account sign-in.
- [ ] Enter the complete Workspace and connect one Agent through the live setup
  contract.
- [ ] Close to background, restart Windows, verify recovery and data continuity.
- [ ] Install an incremented candidate, verify backup and atomic upgrade.
- [ ] Exercise a deliberately broken candidate and verify automatic rollback.
- [ ] Uninstall the app, confirm services stop and data remains; reinstall and
  recover the same Instance.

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
- [ ] Run the deterministic onboarding, recovery and upgrade pack.
- [ ] Begin normal daily use and file structured reports to the central Project.

Exit: one real daily-use report travels from local observation to a durable
central Task without copying private transcripts or company source.

## Phase 5 — Automated repair loop

- [ ] Create the central `Windows Field Lab` Project, templates and state
  transitions.
- [ ] Register Linux OC Autopilot and Codex as the bounded Fixer worker.
- [ ] Route eligible defect Tasks to lab branches; never let a free-form report
  publish directly.
- [ ] Build, seal and send candidates through clean Windows canary before the
  company workstation.
- [ ] Let the Upgrade Steward invoke only the deterministic signed updater.
- [ ] Record upgrade, health, rollback and founder acceptance receipts centrally.
- [ ] Add deduplication, cooldown, retry and resource budgets.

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

