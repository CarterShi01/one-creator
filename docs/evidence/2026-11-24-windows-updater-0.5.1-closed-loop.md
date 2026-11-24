# Windows 0.5.1 updater recovery and field-loop evidence

Date: 2026-11-24  
Status: 0.5.1 is published and the Linux center is upgraded; Windows native recovery and a later in-app canary are pending

## Scope

This release repairs the first real workstation upgrade from OC 0.4.17 to
0.5.0 and makes the `windows-field-lab` Project the durable handoff between the
Windows tester and the Linux release/deployment Agent. It does not claim a
Windows-native pass until the same bytes published by the official website have
run on the workstation.

## Field failure retained in OC

The workstation report is stored at
`project://windows-field-lab/context/resources/reports/windows-workstation-0.5.0-onboarding.md`.
The observed 0.4.17 updater downloaded the exact 0.5.0 installer and verified
its website digest, but **Upgrade and restart** closed OC without bringing it
back. The installed application remained 0.4.17, no terminal update receipt was
written and the Client no longer opened. Task 11 comment 14 supplied the
requested process, recursive transaction, receipt, script-digest, execution
policy and Windows event-log evidence. It also corrected the first top-level
listing: the transaction was not empty; it contained the complete 0.4.17
rollback installer, but no PowerShell process, handoff or receipt ever existed.
The boundary is therefore after the Client assembled the transaction and before
the worker entered its main flow.

The exact 0.4.17 source does not scan unfinished transaction directories during
startup, so renaming the preserved transaction was rejected as an uninformative
repair. The workstation evidence remains unchanged for the controlled 0.5.1
over-install.

## Root cause and correction

Two independent defects could strand the old Client:

1. The update worker was launched with all output discarded and the Client quit
   as soon as PowerShell spawned. A failure before the first receipt therefore
   left no visible error, no rollback receipt and no Client process.
2. Upgrade invoked `OC.exe --prepare-uninstall`. That command deliberately owns
   uninstall semantics: a joined Client revokes its authority, a viewer-only
   placement clears itself and a local center stops. Replacement must preserve
   the placement and its authority.

The 0.5.1 implementation now:

- copies the exact update script beside the rollback installer so replacing the
  application directory cannot remove the running worker;
- gives each transaction a random 256-bit nonce and requires an atomic handoff
  record from the exact spawned PowerShell PID before the old Client exits;
- retains bounded stdout and stderr files inside that transaction, and keeps
  the old Client open with a visible error if spawn, handoff or timeout fails;
- calls only the runtime `stop` action for a live locally-created OC; a remote
  Client has no local product runtime to mutate;
- writes terminal receipts before reopening the accepted or rolled-back
  application, while still reopening OC when runtime resume reports a problem;
- preserves the existing macOS external transaction launch path. Mac remains
  frozen and is not represented as newly accepted by this Windows release.

The old 0.4.17 binary cannot acquire this repaired updater by itself. Its one
recovery step must therefore be a controlled over-install of the exact official
0.5.1 candidate, without uninstalling or deleting `%APPDATA%`, followed by an
in-app 0.5.1-to-later canary. This is a migration exception, not the steady-state
journey.

## Agent connection correction

An MCP OAuth connection appears in the Agent roster before the Agent declares
its kind, but Project resource access is intentionally unavailable until the
connection calls `work/claim/register-agent`. The setup contract and Client now
show that post-connect step explicitly. For an ordinary interactive Agent,
`projects` stays absent so live account authorization decides every accessible
Project; this does not create a second credential or a parallel allow-list.

The release Agent reproduced the field condition with a newly connected Codex
client, registered it once, then read the Project report and created Task 11.
The authorization boundary therefore remains enforced rather than weakened.

## Linux-side acceptance completed

- Desktop host: 204/204 tests after the macOS compatibility guard was added.
- Workspace: 116/116 tests; TypeScript, build, lint and architecture checks pass
  (four pre-existing regular-expression lint warnings only).
- Client: TypeScript, build, lint and architecture checks pass; the focused
  native UI contract passes 3/3.
- Web: build, lint, architecture, CSS and visual contracts pass; Agent adapter
  browser contract passes 2/2.
- Agent setup backend: 11/11 focused unit tests pass.
- `git diff --check` passes.

The protected Windows package was also inspected without claiming Windows
execution: NSIS extraction contains the expected executable, update script and
native product library, and no product `.py`, `.pyx`, generated C, header or
source-map files. Wine loaded the bundled Python and protected native module;
plain-Wine unattended NSIS execution was not counted because that environment
had no interactive Windows desktop.

These checks prove source, packaging contracts and simulated transactional
behavior on Linux. They do not substitute for PowerShell, NSIS and installed
process behavior on Windows.

## Immutable publication and production deployment

The clean source revision is
`eade7ba565c2cf215d676626694860f859923f91`; release metadata is committed at
`4a7f25586`. Both are on `origin/master`.

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| Linux x86_64 runtime | 55,268,584 | `ab10780c9090f04c16a85a75e2345bfec598ffa408eb095ef0b798958f81b93f` |
| Linux arm64 runtime | 47,265,212 | `b8db5154cd066dc5815a45a4a33d8bc484f4eac0f590cb924bb79e31a6c42774` |
| Windows x64 installer | 158,689,160 | `ebe098bc5f3e8ade16fe701227da7482e07970b9c013fc84b2e64eb49100b585` |

- native manifest SHA-256:
  `7076d67305541153d5e2dda9d53a251d4f05709013addd611ff3271706d3e2ad`;
- bootstrap SHA-256:
  `b3c75a229cfd7c7d3862b641beff07b8afbf3c0e69c47c2c1f835b52c52811c9`;
- Windows descriptor SHA-256:
  `f21ca5643904bfd6acd73fc2465e7d9881bf78ab499ecb7bcea90ce9d84b3762`;
- Windows blockmap SHA-256:
  `f39c07fc26732681a1347d65978c177e6cb33f453f1248e65f797b73a0f0d598`.

The Linux publication was independently read back from the public release host
with the repository verifier. The official site then passed its dependency
audit, 56/56 tests, real-byte Vite checks, browser and isolated-Nginx suites,
and was atomically published as
`website-0.5.1-20261124-eade7ba56`. The generated exact Nginx route returns
`206`, the declared MIME and filename, and
`Content-Range: bytes 0-63/158689160`. The public-acquisition browser test uses
the preview Cookie only for the human page and a separate anonymous context for
catalog and installer bytes; it passes. Official Home advertises 0.5.1, is
healthy, and retains rollback file
`runtime.env.pre-native-0.5.1-eade7ba565c2`.

Carter was backed up to
`oc-backup-20261124T051512Z.zip` and transactionally upgraded from
`0.5.0-ad28a6deb473` to `0.5.1-eade7ba565c2`. Instance ID
`10b3cd0fee6d2c8ef45c7e80a72d1bd1`, owner readiness, public origin and Project
data are preserved. `status`, `doctor`, `/v1/server-info` and `/api/setup` pass;
edge and oc-app are healthy with zero restarts. The 0.5.0 runtime remains as a
rollback target.

## Remaining closure gates

1. Preserve the failed 0.4.17 evidence, perform the one-time workstation
   over-install, and verify account, device session, selected center, Project
   access and restart recovery.
2. Publish a later canary and prove the repaired in-app handoff, health check,
   acceptance receipt and injected-failure rollback on the workstation.
3. Append every outcome to the OC report and close Task 11 only after native
   recovery evidence is present.

0.5.1 is published and accepted on Linux. It is not described as Windows-native
accepted until the remaining gates finish.
