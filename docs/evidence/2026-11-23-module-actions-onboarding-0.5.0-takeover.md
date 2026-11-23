# Module/actions takeover, onboarding release, and OC 0.5.0 deployment

Date: 2026-11-23  
Release source: `ad28a6deb4735aa1ac1b4111f87ccbc305009c02`  
Website descriptor source: `dd44c11607ce`  
Runtime release: `0.5.0-ad28a6deb473`

## Outcome

- The module-consolidated, action-prompt master is published as OC 0.5.0 for invited Windows and Linux testing.
- Carter runs the protected Linux runtime `0.5.0-ad28a6deb473` at `https://carter-oc.enjoyapier.cloud`. Its instance identity, owner, public address and data survived the transactional update; `status`, `doctor` and public `server-info` pass, with `edge` and `oc-app` healthy and zero restarts.
- The preview-gated official website advertises 0.5.0. Product acquisition remains credential-free: Linux uses the signed native release and Windows uses the signed desktop descriptor plus its exact immutable installer route.
- The Windows candidate is still an unsigned `dev-preview`. The Linux release machine can prove its closed contents and public bytes but cannot substitute for installed execution on Windows. Native workstation upgrade, sign-in, connection and restart acceptance remain the workstation Agent's next gate.

## Source takeover gates

- Current System E2E passed all 11 scenarios on the same module-consolidated product core before the version-only 0.5.0 release commit.
- Direct backend checks passed 91/91; storage passed 28/28 relational, 32/32 preflight and 19/19 transaction cases; focused backend/module checks passed 50/50; graph management passed 27/27; deployment tests passed 104/104.
- Architecture validation has zero violations. The current contract ledger contains 113 Agent Tools, 83 REST routes and 250 nodes in both managed and offline projections.
- The live 0.5.0 Carter wire matched all 113 baseline paths: 22 read successfully, 58 were declared writes, 29 required arguments and 4 enforced expected authorization boundaries; there were zero errors and zero unreachable tools.
- Workspace tests passed 116/116, Web build/type/lint/migration gates passed, and the 0.5.0 Client host passed 201/201 tests including PKCE/device authorization, signed-update checks, profile preservation and rollback.
- Website release verification passed 45/45 plus browser, edge, unified-entry and public-acquisition gates.

## Exact release artifacts

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| Linux x86_64 runtime | 55,270,512 | `9a4852620d96b5fd8d45f210a96964fac7e0f68c165f83f1a282732341ad70f4` |
| Linux arm64 runtime | 47,266,812 | `ad5746f6d1b549d6293759a873a86131360182b0c01c66c92f99415530751886` |
| Windows x64 installer | 158,686,484 | `02823f5c90ad87367d448b44a9de13046762d5225f71aa98a3fea1d6d3801fe6` |

- Linux publication package SHA-256: `59b6634ba9bb9deeaf1522995b6ce1e327090016a0b23775f5ceaa28267dba89`.
- Linux release manifest SHA-256: `bac4a774751f89e6d1280dcb77fe8026a9e466ae5e44d611085420153e537ce7`.
- Bootstrap installer SHA-256: `57ae640a233c00234a5bf428d419b525d11bd758178716f281af51dc0ce6f6e9`.
- Windows blockmap SHA-256: `a4c1587a2259dd59b2bd996840067130242958dc023ab9c817bd4a9cbde39ee1`.
- Windows update descriptor SHA-256: `c1b560989657bef262ab07b7c3e4b50193561c797d4da164d1996af0bd2022b5`.
- Windows native library SHA-256: `105f8ee88dae6339296b2abccaedb0ec83c18515acc2d786ae0b452ab203508d`.

The protected product has 611 native modules and 8 bounded compatibility-bytecode modules, with a 1.06% interpreted-line share. Product gates found no shipped product dependency, Python source map or recoverable product source. The public Linux verifier matched all four immutable files with no redirect. Public Windows acquisition matched the signed catalog, exact route, size, MIME, attachment filename and byte-range response; an independent hash on the origin matched the installer above.

## Production state and rollback

- Official website release: `20261123T095856Z-dd44c11607ce`.
- Official Home offer version: `0.5.0`; container health: `healthy`.
- Official Home release-offer backup: `/home/deploy/contextoctopus-official-home/runtime.env.pre-native-0.5.0-ad28a6deb473`.
- Carter current runtime: `0.5.0-ad28a6deb473`; previous runtime retained by the transactional updater: `0.4.25-1240dac322d7`.
- Carter update path and timer are active. The owner-facing update API reports `ready`, the 0.5.0 current release and no error.

The normal owner update request correctly discovered the signed 0.5.0 release and entered resumable download. This machine's public-loop route measured about 6.5 KB/s, so the controlled deployment completed with the exact locally built and publicly verified bundle through the same transactional updater. A second official check then reported the installed release as current. This is an infrastructure-route limitation, not a release-integrity failure.

## Windows workstation handoff

Use the product journey rather than a hand-written MCP registration:

1. Open the invited website and upgrade from the existing Client, or download `https://oc.enjoyapier.cloud/downloads/oc/0.5.0/OC-0.5.0-win-x64.exe`. Verify the installer SHA-256 above. The unknown-publisher warning is expected for this `dev-preview`.
2. Confirm the existing OC profile, account and selected center survive the upgrade. If sign-in is requested, complete the Client's browser PKCE return; do not copy a bearer token into the application.
3. Select **connect to an existing OC**, use `https://carter-oc.enjoyapier.cloud`, and finish device authorization.
4. Verify Workspace and Message, obtain the Agent connection instruction from the Client, restart both Windows and OC, and confirm automatic reconnect.
5. Record the Client diagnostics and updater receipt in the `windows-field-lab` project. Exercise a failed-candidate rollback when a later canary is available.

The Windows control connector was unavailable during this Linux release turn, so native Windows execution is deliberately not claimed here. The public candidate, signed metadata and upgraded center are ready for the workstation Agent to continue immediately.
