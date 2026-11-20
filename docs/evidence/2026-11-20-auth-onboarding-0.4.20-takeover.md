# Authentication/onboarding takeover and 0.4.20 Linux release

Date: 2026-11-20  
Release source: `cb13e4b230dbf9569eec2bf7f76b9092188540bb`  
Runtime release: `0.4.20-cb13e4b230db`  
Scope: take over the authentication/onboarding refactor, close deployment-machine gaps, publish the Linux runtime and Official Home, update the Carter center, and leave a bounded Windows upgrade handoff.

## Outcome

- `origin/master` contains the handoff fixes at `cb13e4b23`.
- The signed Linux release is public from the official site for `linux-x86_64` and `linux-arm64`.
- `https://oc.enjoyapier.cloud/server/catalog.json` and `install.sh` advertise 0.4.20 and agree byte-for-byte with the retained release evidence.
- The Beijing Official Home runs the identity image built from the same source revision. Its WorkOS upstream monitor is `reachable`.
- `https://carter-oc.enjoyapier.cloud` runs `0.4.20-cb13e4b230db`; App and Edge are healthy with zero restarts after cutover.
- The fixed-origin Linux updater reads the public signed catalog and correctly reports that this center is current.
- The public Windows descriptor intentionally remains 0.4.17 until a real Windows 0.4.17 -> 0.4.20 installed upgrade passes. No untested Windows bytes were published.

## Defects closed during takeover

1. The local-owner Electron journey pointed device authorization at a hard-coded port with no OC fixture. The fixture now supplies a real bounded OC origin and the test owns and closes that server.
2. Owner recognition waited for the first three-second interval after opening the claim page. The Client now checks once immediately, then continues bounded polling.
3. A launch-time auto-enter intent could survive an initial unconfigured state and race with a connection the person started. The initial unconfigured result now consumes that intent so onboarding remains visible.
4. The retained-runtime Electron contract had a five-second infrastructure timing assumption. It now tests eventual recovery with a 15-second bound; no production timeout changed.
5. The Agent refactor changed the canonical instruction from retired `/api/setup` discovery to direct `/mcp`, `/setup`, and `work/claim/register-agent`, but one Workspace test still asserted the retired path. The test now locks the new contract and exact Claude/Codex command set.

Desktop version was advanced from 0.4.18 to 0.4.20. Version 0.4.19 had already been used as an unpublished local center candidate, so it was not reused for immutable public bytes.

## Executed verification

| Surface | Result |
| --- | --- |
| Official Identity | 44/44 Node tests pass |
| Official Site | 55 pass, 1 native-artifact skip; account typecheck, production build, and 12 browser groups pass |
| Host unit contracts | 125/125 pass |
| Electron journeys under a user-local Xvfb | 15 pass, one installed-package-only case skipped; the single shared-machine timing miss passed in isolated rerun after the bounded test correction |
| Client | Typecheck, lint, architecture, and focused onboarding journeys pass |
| Workspace | 98/98 pass under Electron's Node 24 runtime |
| Web Agent setup | 16/16 focused browser contracts pass |
| Python identity/runtime/account contracts | 82 runtime tests plus focused account, MCP OAuth, Agent setup, lease, viewer and distribution contracts pass |
| New Agent backend contracts | 26/26 focused distribution and OC App tests pass |
| Documentation | 141 ADRs valid (three pre-existing non-blocking research TODO notices); 68 current-system document links pass |

The 10k tree long-task threshold remains sensitive to this shared VM's CPU scheduling. Its isolated functional behavior is unchanged; it is not an authentication or release failure.

## Release custody

The controlled release build produced protected bundles with 707 native product modules and 1.4% of product lines in the explicitly allowed bytecode tier. Product artifact gates found no Python source or source maps.

| Platform | Size | SHA-256 |
| --- | ---: | --- |
| linux-x86_64 | 57,108,988 | `64b7bf8a6e0a3a708fde06fb1f9d892eafe148048f3b1f0535c151af52781dc6` |
| linux-arm64 | 48,769,252 | `f73fbb397d738c05e6a1cd642871bccd991fd08900d1455ce8dd54e68358e7d5` |

- Publication package SHA-256: `6c4f28ff7bddb6ef7de2c608b58525008de1faaf379093864e431c00fbfdf1d0`
- Manifest SHA-256: `3b24cac6cdbf9305e1f4f2b2b66c7b5c1e911fa5382f077dd0e6ba8934242fa7`
- Installer SHA-256: `e76e675020de2e86420bb897cb889e62447175cf2bad293e1c1b6d2b94f7ccde`
- Local retained evidence: `dist/official/0.4.20/`

The first public-byte recheck from this machine was stopped because its hairpin route to the Beijing public address transferred about 4 KB/s. The same repository verifier and retained package were then run from an isolated temporary directory on the Beijing host against the exact public HTTPS URLs. That route completed successfully; the temporary directory was removed and its verification document was returned to the controlled release directory. No Web-root file was trusted in place.

## Production changes and rollback points

- Official Home image: `sha256:c302ffd8a7e91577aa3f9f07c8b47003a50742da44b62efed52c31bf37b24e3e`
- Official Home source label: `cb13e4b230dbf9569eec2bf7f76b9092188540bb`
- Static website release: `20261120T1045Z-cb13e4b230db-auth`
- Carter previous runtime: `0.4.19-269fda783ea5`
- Carter current runtime: `0.4.20-cb13e4b230db`
- Official Home pre-cutover backup: `/home/deploy/oc-cockpit-backups/identity-auth-cb13e4b230db-20261120T104448Z/`
- Official Home release-offer env backup: `/home/deploy/oc-cockpit-backups/home-offer-0.4.20-20261120T105114Z/`

Both Home changes used guarded recreation and retained the prior env/compose/image. The first backup is verified by the new image and contains no reusable browser sessions. Carter used the native update transaction; its prior runtime remains installed for rollback, and its automatic timer and request path are enabled and active.

## Live acceptance

- Official Home: `ok=true`, `identity=workos`, `home=ready`, upstream `reachable` (observed latency 679-763 ms).
- Website anonymous root still returns the temporary `OC / private preview` gate.
- Machine acquisition stays credential-free: server catalog and install script return 200; a runtime range request returns 206.
- Carter `status` is ready; `doctor` passes OS, architecture, disk, bundle, workspace assets and port checks.
- Carter `/api/setup` returns `oc.agent-setup/2`, direct MCP OAuth/PKCE instructions, exact Claude/Codex commands, and the `work/claim/register-agent` completion step.
- The deployment machine's existing scoped OC MCP credential still initializes `one-creator 2.2.0` and lists the existing `windows-field-lab` project after the runtime update.

## Windows handoff (not yet released)

The Windows workstation control connector was unavailable during this deployment, so an installed Windows upgrade was not claimed as complete. When the workstation is online:

1. Use a clean checkout at approved source `cb13e4b230dbf9569eec2bf7f76b9092188540bb` and build 0.4.20 with the protected Windows runtime.
2. Retain the existing 0.4.17 installed profile as the upgrade baseline. Record its connection target, device credential presence, local OC/data state, and version without exporting credentials.
3. Run the isolated Windows installed-update harness, then install the real 0.4.20 candidate over 0.4.17.
4. Verify that the app opens the existing Workspace directly, retains the Carter connection, device credential, window/data state, and does not repeat claim or device approval.
5. Exercise the new first-run flow in a separate clean Windows profile: only `本地启动 / 连接我的 OC`, account selection, browser device approval, direct Agent MCP setup, restart recovery, refusal, sign-out and reconnect.
6. Export the native handoff and Windows verification receipt. Only after these pass should the official Windows descriptor and update metadata move from 0.4.17 to 0.4.20. The private-preview unsigned channel must not be described as GA or Authenticode-signed.

## OC collaboration project

The requested durable project is staged as:

- slug: `oc-auth-onboarding-e2e`
- title: `OC Authentication & Onboarding E2E`
- parent: `windows-field-lab`
- purpose: authentication refactor, Linux release/deployment evidence, Windows installed-upgrade acceptance, and the cross-machine fix/test/release loop.

The OC Project authority requires the person to confirm the exact slug, title and parent before creation. After that confirmation, publish this evidence as the first project resource so the Windows Claude Agent and this deployment Agent share the same bounded context.
