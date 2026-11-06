# OC unified desktop delivery: current-state research

> 📐 设计深挖（2026-11-06 快照，无现状权威）：当前设计以 `docs/design/` 为准，实施结果见关联验收证据。

Date: 2026-11-06
Status: research snapshot, not an implementation or release acceptance claim.

## Product decision

One OC product has one authoritative brain per connected installation. A machine
either establishes that brain or joins an existing one. UI, local services, and
authorized execution are roles of the same product, not separate products.
Windows and macOS are the desktop targets. Existing Linux server deployment
continues. Peer discovery, LAN networking, automatic leader election, multi-master
sync, internal Cockpit redesign, and Website/Console/Workspace changes are excluded.

## Evidence and reusable boundaries

| Existing surface | Evidence | Reuse | Gap |
| --- | --- | --- | --- |
| Human UI | `cockpit/web-next/package.json`, `docs/design/30-interfaces/cockpit.md` | Load the existing authenticated Workspace; keep business authority in OC App | No installed desktop lifecycle or local recovery screen |
| Deployment | `deployment/contextoctopus.py`, `deployment/executor.py`, `deployment/acquire.py` | Signed Personal release acquisition, doctor, install, receipts, backups | No public start/stop verb; Docker and release-signature tooling are prerequisites |
| Local edge | `deployment/personal/README.md` | Loopback `127.0.0.1:8787`; remote access uses configured HTTPS ingress | A health response alone does not establish product identity or authorize a device |
| Client distribution | `distribution/README.md`, `distribution/cli/oc` | Device authorization, per-Hand credentials, owned-file install, sync, doctor, leave | Bootstrap is human-output CLI, not a desktop JSON API |
| Windows connection | `distribution/cli/oc.ps1` | Existing WSL bridge and native-host MCP registration | Requires usable WSL; do not imply native execution parity |
| Managed execution | `distribution/client/omnigent_host.py`, `docs/design/40-runtime/agent-adapters.md` | One user Host per execution environment; M adapters/sessions share it | Provider login, readiness, machine linking and MCP authorization are distinct |
| Account | `docs/design/50-delivery/instance-deployment.md` | Existing first-owner and device approval rules | Current official-identity-first behavior is not a local-offline first-run experience |
| Release | `.github/workflows/release.yml` | Existing Personal images and verified installer | No desktop signing/notarization or native OS acceptance pipeline |

Repository inspection found no existing Electron/Tauri desktop project. The
repository's GitHub release list returned no published releases on 2026-11-06.
That does not prove a separate official release host has no artifacts. Approved
native release inputs were not supplied/staged for this build. Do not silently
substitute mutable source checkouts or invent a signed release.

## Installation prerequisites are product work, not hidden success

The existing local runtime uses Linux containers. Docker Desktop on Windows/macOS
is a real prerequisite; a desktop shell does not remove it. Signed acquisition
also requires the approved trust verification path. Desktop diagnostics must
name missing prerequisites and preserve retry state. Native binaries must not
depend on a user's system Python installation.

The existing initial-owner flow uses official identity. This phase preserves
that authority rather than adding an unauthenticated local-owner bypass.
Account-free local-first startup is not complete until an explicit, reviewed
identity design and corresponding acceptance tests exist.

## Desktop framework decision

Use Electron for the first implemented desktop host:

- The existing React DOM Workspace needs no renderer rewrite.
- The same Chromium surface reduces differences in existing login, embedded
  workbench, cookies, downloads, accessibility and navigation behavior.
- Native process orchestration can call a packaged, narrow Python facade that
  reuses Deployment/Distribution rather than duplicating their state machines.
- Windows and macOS builds must execute on their native CI runners. A Windows
  build is not evidence that macOS packaging, login or execution works.

Tauri remains a valid alternative but introduces Rust and separate system
WebView behavior while not removing Python/container/Host dependencies. Package
size alone does not justify adding those variables to this first migration.

No new Agent runtime, updater protocol, credential store or business database
is introduced. Use the existing deployment and provider lifecycle underneath
the product facade.

## Verified external references

Retrieved 2026-11-06:

- [Electron security](https://www.electronjs.org/docs/latest/tutorial/security):
  sandbox remote content, disable Node integration, keep context isolation,
  validate IPC senders, restrict navigation and permissions.
- [Electron code signing](https://www.electronjs.org/docs/latest/tutorial/code-signing):
  macOS signing and notarization require Apple identity and native tooling;
  unsigned development packages are not frictionless production releases.
- [Electron deep links](https://www.electronjs.org/docs/latest/tutorial/launch-app-from-url-in-another-app):
  platform-specific entry and early macOS event handling are required.
- [Tauri distribution](https://v2.tauri.app/distribute/): native distribution and
  signing still require platform-specific delivery work.
- [Cosign installation and release verification](https://docs.sigstore.dev/cosign/system_config/installation/):
  native binaries are available, but the verifier itself must be authenticated.
  Production OC packaging must stage an approved native verifier and pin its
  digest inside the signed app, not download an unverified mutable `latest`.
- [GitHub runner images](https://github.com/actions/runner-images):
  native Intel and Apple Silicon macOS require distinct runner labels. The
  developer workflow uses `macos-15-intel` and `macos-15`, plus `windows-2022`,
  rather than treating one unspecified Mac architecture as both.

## Non-negotiable verification distinction

Unit simulations prove orchestration invariants, not real provider execution.
Electron UI tests prove the desktop journey against explicit fixtures, not a
signed Personal installation. An unsigned Windows package proves packaging, not
macOS support or production distribution. All evidence must retain these labels.

## Workspace baseline constraints observed during implementation

- The existing `product_source_boundary.py` check fails on unrelated material
  under `.claude/worktrees/` and `hermes-home/`. The captured failures did not
  identify the added desktop/control files. Those user/environment directories
  were not cleaned or modified to manufacture a passing result.
- The complete npm advisory request was rate-limited (HTTP 429) by the configured
  package feed. This is not a successful dependency-security audit.
