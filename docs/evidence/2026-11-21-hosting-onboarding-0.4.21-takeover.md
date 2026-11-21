# Hosting/onboarding takeover and 0.4.21 release

Date: 2026-11-21  
Release source: `15a1ef46701fb0f33460fccc5b4b04fb9012ca2b`  
Runtime release: `0.4.21-15a1ef46701f`  
Scope: take over the new in-client Agent-hosting and authentication handoff, close the desktop release gaps, publish Linux OC and Autopilot, update the Carter center, and prepare a protected Windows installed-upgrade canary without moving the public Windows channel before real-machine acceptance.

## Outcome

- `origin/master` contains the takeover fixes at `15a1ef467`.
- The signed Linux 0.4.21 release is public from the official site for `linux-x86_64` and `linux-arm64`.
- Official Home offers the same 0.4.21 installer/catalog coordinates and continues to provide only the provider identity plane; it is not a customer OC instance.
- `https://carter-oc.enjoyapier.cloud` runs `0.4.21-15a1ef46701f` and reports the official-account device authorization contract.
- OC Autopilot 0.1.8 is public for both Linux architectures and is bound to the same source revision.
- The official website release is `20261121T014500Z-15a1ef46701f`; the anonymous human entry remains behind the temporary private-preview gate, while machine acquisition endpoints remain available.
- A protected Windows 0.4.21 x64 NSIS canary was built locally. It is deliberately unsigned and private. The public Windows descriptor remains 0.4.17 until a real installed 0.4.17 -> 0.4.21 upgrade passes on the company workstation.

## Defects closed during takeover

1. A normal Windows update could accidentally replace the person's default browser/device profile with an updater-only state directory. The updater now passes `--oc-state-root` only for an explicitly custom installation.
2. The new hidden Windows title bar had no usable drag surface. Both top-level client screens now expose a drag strip and keep controls `no-drag`.
3. The optional Agent-hosting component could be staged without a complete release-grade custody check. Release gates now bind it to the desktop source revision and target platform, recheck its native protection receipt, and reject source residue before and after packaging.
4. The hosting handoff had unit coverage but no Electron main-process journey. The real fixture now verifies one registration across enable, disable, restart and re-enable.
5. Cold-start auto-resume could issue `status` and `start` under different operation epochs, causing a valid start to be rejected as stale. They now share one operation host session. Five consecutive isolated cold starts passed.
6. Dynamic row measurement made a 10,000-node tree exceed the long-task budget on this two-core deployment VM. Tree rows are now fixed at 44 px with visible-only virtualization. Five consecutive 10k tests passed with zero long tasks.

Desktop version advanced to 0.4.21 and Autopilot to 0.1.8.

## Executed verification

| Surface | Result |
| --- | --- |
| Desktop host contracts | 201/201 pass |
| Workspace | 98/98 pass |
| Client UI | 101 pass, three expected platform/packaged skips, zero failures |
| Electron UI | 17 pass, eight expected platform/packaged skips, zero failures |
| Cold-start runtime resume | 5/5 isolated runs pass |
| 10k tree performance | 5/5 isolated runs pass, zero long tasks |
| Native SSE process | One stream, no healthy polling, pass |
| Autopilot | 51 unit contracts plus one true OC MCP E2E pass |
| Type/lint | Workspace and Client pass; only the existing non-blocking regex warnings remain |

The Windows-hosted Agent engine remains intentionally unavailable in this release because its target-native engine has not passed Windows acceptance. Normal Windows account login, remote-center connection and Workspace use do not depend on that optional component.

## Linux release custody

The controlled release build contains 708 native product modules and 1.41% of product lines in the explicitly allowed interpreted compatibility tier. It contains no proprietary Python source or source maps.

| Platform | Size | SHA-256 |
| --- | ---: | --- |
| linux-x86_64 | 57,094,340 | `10cabfd579c310f8c60337340b08d20422f4596130f6d42b7ff7f9500dcff4e2` |
| linux-arm64 | 48,750,208 | `d847021cea9c8730c8c006587334bac8a2df5f8ed4089bacac924e14940efe5f` |

- Publication package SHA-256: `1ab912d96e3dfdc7253a62efbe77a95df63d483f20069c673c8d2f6fc464b570`
- Manifest SHA-256: `fe695906bdac857cf5c22ad652566e9aa71d7b6936fa79a500cae8e0f6d10090`
- Installer SHA-256: `c7b77ec0fd22cfc9e9e6a38ba3ddde10e4552bf50b1ea18b572494e3902ac650`
- Local retained evidence: `dist/official/0.4.21/`

The public verifier fetched every immutable HTTPS object from the Beijing host and confirmed exact size, SHA-256, no redirect, immutable caching, HSTS and `nosniff`. Its retained result is `dist/official/0.4.21/verification-public.json` with `ok=true`.

## Autopilot custody

Autopilot's proprietary `oc_autopilot` layer is entirely native. The reported 15.24% interpreted share belongs to its retained open-source dependency layer, not proprietary source.

| Platform | Size | SHA-256 |
| --- | ---: | --- |
| linux-x86_64 | 55,554,428 | `beaf98f699a765c15a3c0ab97b618159046bc573109826127d3a8285e07b10ac` |
| linux-arm64 | 46,912,508 | `ccf704e0d534043f6595c8881b5cc1d097ea93d7bb01898f1e493f59244d96ef` |

## Production state and rollback points

- Carter previous runtime: `0.4.20-cb13e4b230db`
- Carter current runtime: `0.4.21-15a1ef46701f`
- Official website release: `20261121T014500Z-15a1ef46701f`
- Official Home release-offer env backup: `/home/deploy/contextoctopus-official-home/runtime.env.pre-native-0.4.21-15a1ef46701f`
- Official Home installer URL stayed fixed; only the verified hash, release URL and version changed.

Carter used the native update transaction and retains the prior runtime for rollback. Its center status is ready, placement is `private-cloud`, owner readiness is true, and Edge/App have zero restarts after cutover.

## Live acceptance

- `server/catalog.json` reports 0.4.21 and the exact Linux hashes above.
- `autopilot/release.json` reports 0.1.8 from source `15a1ef46701fb0f33460fccc5b4b04fb9012ca2b`.
- The official Windows descriptor still reports 0.4.17 with SHA-256 `7e4ed25be239eea98632b093da222c956bb0e7de4932b0568fb9d0238b17320d`.
- Carter `/v1/server-info` reports `0.4.21-15a1ef46701f`, official origin `https://oc.enjoyapier.cloud`, public origin `https://carter-oc.enjoyapier.cloud`, and device authorization `/v1/auth/client/start`.
- Carter `/setup` exposes direct MCP OAuth/PKCE instructions and does not ask a person to copy a password, cookie or bearer token.
- The Linux updater reads the official signed catalog and reports that this center is already current.

## Private Windows 0.4.21 canary

The canary was cross-assembled from the same master source with the pinned Windows CPython and wheel locks, Zig cross-compilation, and electron-builder's official Wine image. It is not a production-signed handoff and must not be placed in the public release descriptor.

| Item | Value |
| --- | --- |
| Installer | `frontend/client/host/dist/OC-0.4.21-win-x64.exe` |
| Installer size | 160,541,687 bytes |
| Installer SHA-256 | `9f042621ff10bd539fd8d94c23084c6f9bd03548736b804959b490f976b95215` |
| Blockmap SHA-256 | `58a8e2c36da222669da0991c3bbbbc7888a3d0a3a82f2c1b7144a762c7382b03` |
| Unpacked size | 553,342,430 bytes |
| Runtime identity | `0.4.21-15a1ef46701f`, `windows-x86_64` |
| Native product | 708 modules, `_oc_native.pyd` 51,070,464 bytes |
| Native library SHA-256 | `499241afbf035dfa1ac1cc05de81270c72628b69ac148bae740098ed6bc916f7` |
| Proprietary Python/native source residue | 0 files |
| Runtime source maps | 0 files |
| Agent-hosting component | intentionally absent |
| Authenticode | absent; private canary only |

Electron itself necessarily ships JavaScript in `app.asar`, and its open-source updater dependencies include their own JavaScript/source-map files. The proprietary Python product core is native and source-free; this evidence does not claim the entire Electron application is machine code.

## Remaining Windows field gate

The Windows workstation control connector stayed unavailable throughout this takeover, so no real installed upgrade is claimed. When it reconnects, the remaining sequence is bounded:

1. Record the installed 0.4.17 version, Carter endpoint, device-session presence, local-instance state and application-data hashes without exporting credentials.
2. Deliver the exact private canary hash above through the controlled staging path and verify the downloaded bytes on Windows.
3. Install 0.4.21 over 0.4.17. Confirm the default profile is retained, the existing Carter Workspace opens without another claim, device approval is not repeated, and no local OC is created for a remote-only user.
4. Restart Windows and OC; confirm connection recovery, Message tab, Agent instructions, sign-out/reconnect and diagnostics.
5. Use a separate clean Windows profile to execute the first journey: website download, SmartScreen acknowledgement for the unsigned canary, browser account login with PKCE loopback return, connect to Carter, and Agent setup.
6. Exercise the in-client update receipt and an injected failed update; the former must preserve data and the latter must restore 0.4.17/0.4.21 as appropriate.
7. Export the native receipt. Only after those checks pass may a signed Windows 0.4.21 successor replace the public 0.4.17 descriptor.

## OC collaboration project

The durable collaboration project remains staged, not silently created:

- slug: `oc-auth-onboarding-e2e`
- title: `OC Authentication & Onboarding E2E`
- parent: `windows-field-lab`

The OC Project authority requires explicit confirmation of the exact slug, title and parent before creation. Once confirmed, this evidence should be the first project resource shared between the Windows Claude Agent and this deployment Agent.
