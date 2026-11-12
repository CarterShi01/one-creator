---
doc: evidence
title: "OC Windows Client field-lab acceptance"
status: lab-passed-release-held
date: "2026-11-11"
plan: ../briefs/oc-windows-client-field-lab-plan.md
source_revision: 26ad1f60bbde
---

# Windows Client field-lab acceptance

## Verdict

The repository now has a real Windows x64 Client journey, not merely a Windows
browser pointed at a Linux OC. On a Windows Server 2022 x64 machine the bundled
Client installed a protected native runtime, recovered the same local Instance,
opened the complete Workspace, completed MCP OAuth, executed an MCP read/write
round trip, uninstalled without deleting data, and reinstalled the same
Instance.

This is a **private lab pass**, not permission to publish. The accepted
installer is unsigned, the final candidate was transferred through the private
lab rather than acquired from the public website, and the website remains
fail-closed. Authenticode, current-candidate browser acquisition, an
administrator-authorized reboot, a real model-backed Agent turn, and a native
broken-candidate rollback drill remain explicit gates.

## Candidate identity

| Item | Accepted value |
| --- | --- |
| Source revision | `26ad1f60bbde` |
| Runtime release | `0.4.1-26ad1f60bbde` |
| Runtime target | `windows-x86_64` |
| Installer | `OC-0.4.1-26ad1f60bbde-win-x64.exe` |
| Installer bytes | `159626156` |
| Installer SHA-256 | `3ef594d71abe79e6e450922b9f682f3265d74f127fe2fd2575a76739d5148297` |
| Installer Authenticode | `NotSigned` — private lab only |
| Protected library | `_oc_native.pyd`, `49694720` bytes |
| Protected library SHA-256 | `074163d04880975054198295a4f526f0a4d0f1ff6a65aa67354a73615b4eea42` |
| Protection coverage | 693 native modules; 15 interpreted resource modules; interpreted line share `0.0155` |
| Product/facade forbidden source inventory | `0` |
| Retained Instance ID | `c660282fa8bffb0bfe3d3d24adbd57c1` |

The cross-build recompiled the one changed OAuth module and reused 693 cached
native modules. `product_artifact_gate`, `protect.py verify`, PE linkage checks,
the packaged-runtime check and a real Windows start all passed. Product and
facade contained no `.py`, `.pyi`, `.pyx`, `.pxd`, generated C/C++, object,
wheel or source-map files. Third-party and CPython source files are not counted
as product source.

The retained private installer is on the Windows lab machine under
`C:\Users\cartershi\codex-workspace\oc-agent-field-lab`. It is deliberately
not copied into the repository or official website artifacts.

## Machine

| Item | Observed value |
| --- | --- |
| OS | Microsoft Windows Server 2022 Datacenter, build 20348 |
| User | `cartershi`, per-user installation |
| CPU | Intel Xeon Platinum 8255C, 2 logical processors |
| Memory | `2146938880` bytes (about 2 GiB) |
| Node/npm | Node `v24.16.0`, npm `11.13.0` |
| Agent CLIs | Codex `0.141.0` globally / `0.167.1` disposable; Claude Code `2.1.170`; Copilot CLI `1.0.105` |
| Customer prerequisites used by OC | no Docker, WSL, Nginx or system Python |

After retaining the accepted installer, exact disposable build directories,
transfer archives and npm cache were removed. Disk free space increased from
about 1.0 GB to about 6.0 GB; the installed Client and
`C:\Users\cartershi\.oc\product` were preserved and remained healthy.

## Journey evidence

1. The earlier fresh private candidate created the Windows-local OC, completed
   the real Owner claim and same-account device sign-in, and established the
   Instance above. Successive current-source candidates upgraded that same
   installation rather than resetting it.
2. The final candidate retained the Owner session and Instance ID, reached
   `http://127.0.0.1:8787/health/live`, and reported `phase=ready`.
3. `进入工作区` opened the bundled Workspace (`消息 · ContextOctopus`) rather
   than an external page. This validates the custom `oc-app://` origin fix.
4. A real Codex MCP add opened the OC consent page. The first attempt exposed a
   real Chromium failure: `Referrer-Policy: no-referrer` produced
   `Origin: null`, which the transport correctly rejected. Revision
   `26ad1f60bbde` changed the consent page to origin-only referrer policy without
   disclosing the one-time query. A rebuilt installer then completed the OAuth
   callback and Codex reported `enabled / OAuth`.
5. A disposable standard MCP client completed dynamic registration, PKCE,
   OAuth consent, token exchange, MCP `initialize` at protocol `2025-11-25`,
   and `tools/list`. The server identified itself as `one-creator 2.2.0` and
   exposed exactly five progressive-disclosure tools.
6. `contexture_discover` returned the live OC role graph. Following the returned
   opaque `work` reference exposed the live `create-task`, `get-task` and
   `archive-task` contracts.
7. The client created Task `2`, `[FIELD LAB] Windows MCP round-trip
   26ad1f60bbde v2`; the same connection read it back in derived `ready` state,
   then archived it successfully. No access token was printed or persisted.

The Codex CLI could authenticate to OC, but a model-backed Codex turn could not
be counted: the Windows ChatGPT credential rejected even a plain `ready`
inference at the account-policy boundary. Claude Code and Copilot CLI were not
logged in. This is an external Agent-account prerequisite on this VPS, not an
OC transport failure. The company workstation must repeat the final tool turn
with its already authenticated daily Agent.

## Lifecycle evidence

- Installing `26ad1f60bbde` over the preceding candidate preserved the database
  byte-for-byte before service start, then automatically resumed the local OC.
- The NSIS lifecycle runner invoked the installed application entry point
  `OC.exe --prepare-uninstall` (the same path production signing will cover);
  the OC process tree stopped and health became unavailable before file
  removal.
- The uninstaller removed the application directory and executable while the
  database hash and Instance ID remained unchanged.
- Reinstalling and launching the same candidate restored `ready`, the same
  Instance ID, the Owner session, and the existing Agent connection indication.
- A direct remote `Restart-Computer -Force` was rejected with
  `没有相应特权`; the remote Agent session does not possess the Windows shutdown
  privilege. Application stop/start recovery passed, but an OS reboot receipt
  still requires an elevated administrator or cloud-console reboot.
- Repository tests cover pre-update backup and failed-health rollback, including
  `update_rolled_back`, but this lab did not install a deliberately broken
  native candidate. That remains a physical lifecycle gate.

## Regression gates

The final tracked source passed:

- MCP OAuth HTTP, OC HTTP session and human single-facade checks;
- 14 desktop runtime uninstall/viewer tests;
- 48 Client Host tests;
- 9 Electron onboarding UI tests (the packaged test is skipped on Linux; the
  real packaged app was exercised on Windows);
- shared Client typecheck, production build and independent bundle check;
- 41 website tests (40 pass, the real public-artifact test intentionally skips
  because publication is held), unified visual contract and exact download
  route check;
- 19 bundle/native-release tests and 41 native runtime tests, including update
  rollback behavior;
- workflow YAML parse, protected product inventory and PE linkage checks.

## Release gates still closed

1. Obtain an operator-controlled Authenticode certificate or remote signing
   authority; sign both installer and installed executable and repeat package
   verification.
2. Seal/import the signed Windows-first handoff on the Linux publisher. Do not
   reuse the checked-in unsigned dev-preview metadata as a public candidate.
3. Acquire that exact signed candidate through the official HTTPS website with
   Mark-of-the-Web and repeat digest, SmartScreen, install and uninstall checks.
4. Perform one administrator-authorized Windows reboot and one deliberately
   broken-candidate rollback on the disposable canary.
5. On the company workstation, run one authenticated Test/Observer Agent tool
   turn and send the redacted report to the central `Windows Field Lab` Project.

