# Windows 0.5.1 updater recovery and field-loop evidence

Date: 2026-11-24  
Status: implementation and Linux-side gates passed; immutable publication and Windows native recovery are pending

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
written and the transaction folder was empty. Work Task 11 requests the
remaining process, transaction, receipt, script-digest and Windows event-log
evidence before any repair changes that machine.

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

These checks prove source, packaging contracts and simulated transactional
behavior on Linux. They do not substitute for PowerShell, NSIS and installed
process behavior on Windows.

## Remaining closure gates

1. Commit one clean 0.5.1 source revision and build protected Linux runtimes and
   the unsigned Windows `dev-preview` installer from that revision.
2. Publish only immutable bytes and signed release descriptors through
   `oc.enjoyapier.cloud`; do not use GitHub, GHCR or Microsoft Store.
3. Transactionally update Carter, then pass `status`, `doctor`, public
   `server-info`, setup-contract and website acquisition checks.
4. Preserve the failed 0.4.17 evidence, perform the one-time workstation
   over-install, and verify account, device session, selected center, Project
   access and restart recovery.
5. Publish a later canary and prove the repaired in-app handoff, health check,
   acceptance receipt and injected-failure rollback on the workstation.
6. Append every outcome to the OC report and close Task 11 only after its
   requested evidence is present.

Until gates 1–6 finish, 0.5.1 is not described as published or Windows-native
accepted.
