# Data/actions takeover, onboarding release, and OC 0.4.24 deployment

Date: 2026-11-23

Release source: `62a229010b693523199dff61c951d3baf0a0bb79`

Runtime release: `0.4.24-62a229010b69`

Public descriptor source: `53ad9294e0c95c1e4a5451f81b5c4c9ec7393229`

## Outcome

- The current round-two data/action master passed the complete 11-scenario System E2E suite and the focused Workspace, Client host, native deployment, type, lint and build gates.
- The signed Linux x86_64 and arm64 releases are public through `oc.enjoyapier.cloud`; the retained public verifier checked all four immutable release objects without redirects and with exact sizes and hashes.
- The Carter private-cloud center runs `0.4.24-62a229010b69`. It is installed, live, native, owner-ready and ready; both product services are healthy with zero restarts.
- The Official Home offer, public Linux catalog, bootstrap installer and private-preview Windows descriptor all advertise 0.4.24.
- The unsigned protected Windows x64 candidate is available behind the official website preview gate. Its complete public download was rehashed after deployment and supports byte ranges.
- This Linux deployment machine has a working scoped `oc-app` stdio MCP registration for future Codex sessions. A real initialize and tools/list through that exact proxy returned the five Contexture gateway tools.
- The Windows workstation control connector was unavailable during this takeover. The published candidate is ready for the workstation Agent, but native installed-upgrade, PKCE/device authorization, restart and rollback acceptance are not claimed here.

## Defects closed during takeover

1. A Resource event racing a confirmed direct action could surface React Query's `CancelledError`. The action path now treats that expected invalidation race as completion while preserving real failures.
2. Resource recycling had drifted from the current history contract. The UI and System E2E now exercise the actual move-to-history flow.
3. The Linux updater's systemd transaction allowed too little time for the observed slow official route. The signed resumable update transaction now has a three-hour start timeout.
4. The deployment-contract capability sweep compared instance-bound Contexture capability refs with a historical logical-path baseline. On the new graph runtime this falsely reported 113 additions, 113 removals and 87 invocation errors. The sweep now retains stable role/tool paths for drift, uses each live opaque ref only for its call, classifies declared writes without calling them, and derives required-argument boundaries from the published input schema. The live rerun matched all 113 paths with no error or unreachable result.
5. The deployment machine's old Codex hand credential no longer authenticated after the identity cutover. It was revoked and reissued; both the Codex and generic MCP hands now discover the live center. No credential value is retained in this evidence.

## Executed verification

| Surface | Result |
| --- | --- |
| System E2E | 11/11 passed in 17.7 minutes |
| Workspace unit | 116/116 passed |
| Client host | 201/201 passed |
| Native deployment | 48/48 passed |
| Web and Workspace gates | Typecheck, lint and production build passed; four known regex warnings only |
| Official Site | 56/56 passed; production build and real-browser wide, phone, no-JS, account and degraded journeys passed |
| Live Contexture surface | 113 matched: 22 read-ok, 58 declared writes, 29 required-argument reads, 4 expected authorization denials; zero errors and zero unreachable |
| Linux host | `contextoctopus status` ready; all six `doctor` checks passed; main service active; updater idle with `TimeoutStartUSec=3h` |
| Center identity | `/v1/server-info` reports 0.4.24, the official origin, Carter public origin, official-account sign-in and client device authorization |
| Deployment-machine Agent path | `oc-app` enabled; stdio initialize reports `one-creator 2.2.0`; tools/list returns discover, inspect, open, read-only invoke and invoke |
| Public Windows bytes | Full 158,559,724-byte HTTPS download matched the release SHA-256; a 64-byte request returned HTTP 206 and the PE content type |

The old local `oc doctor` also probes the retired client-bundle bootstrap route and therefore prints a REST warning on this machine. That route is not the current Agent onboarding contract. The current `/api/setup` contract is `oc.agent-setup/3`, prefers direct MCP OAuth/PKCE, and the exact registered stdio proxy was verified independently above.

## Release custody

The protected build contains 596 native product modules and eight compatibility-bytecode modules. Interpreted product lines are 1.06%; the artifact gates found no product source maps.

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| Linux x86_64 runtime | 55,147,968 | `b4637d3cb278b49d50ac3f87ad53526bf20545b47b5507322d13bb460c143f84` |
| Linux arm64 runtime | 47,168,700 | `b1515381953027396ce5d69fa2aaee2c3997ed1488eda4d0d5b6842e084909b2` |
| Windows x64 installer | 158,559,724 | `8f5c637fe73afa394a588921fac674af1a98d212b275bd8fe42cc2d8b9e50f95` |

- Linux publication package SHA-256: `81ad2621929ee405b82b41f111ade48858e66066064d000d68844d6bae0c1b6a`
- Linux release manifest SHA-256: `4ededab0e8fcc7466ff274580b046771eef5b40bf4090e3dc55ba01090e1ea4c`
- Bootstrap installer SHA-256: `b674ce40790a80eabd8aa103ee76b79f22fe6295b1cd301b3b202a6afa70b189`
- Windows blockmap SHA-256: `9e51835bb23cd2b8f9d14648a0cec0acb3b51c16e012bf0b764a867ede01e865`
- Windows update descriptor SHA-256: `9814e877ff09070b98e54c6cb811fc69d41d1c2b07dbba1bab66bbe15ad7aa7a`
- Windows native library SHA-256: `a0e314d30dee693e4c07d0c8b91938fe2ff97473181af866f48ad6a4406a1fed`
- Retained controlled evidence: `dist/official/0.4.24/`

The Windows package was built with the pinned `electronuserland/builder:22-wine` image. Linux can verify its closed contents and update metadata but cannot execute its PE runtime, so that static verification is not substituted for native Windows acceptance.

## Production state and rollback

- Official website release: `20261122T193530Z-53ad9294e0c9`
- Website current pointer: `/var/www/contextoctopus/current -> releases/20261122T193530Z-53ad9294e0c9`
- Carter current runtime: `0.4.24-62a229010b69`
- Official Home release-offer backup: `/home/deploy/contextoctopus-official-home/runtime.env.pre-native-0.4.24-62a229010b69`

Carter used the native signed updater and retained its previous runtime for rollback. After activation, the current installer was rerun against the already verified local runtime to apply the updated three-hour systemd integration without changing the instance identity or owner.

## Windows workstation handoff

The normal user journey is ready at the preview-gated official website. The workstation Agent should not manually inject a bearer token or bypass the Client:

1. Install or upgrade from `https://oc.enjoyapier.cloud/downloads/oc/0.4.24/OC-0.4.24-win-x64.exe` and verify the SHA-256 above.
2. Confirm the existing OC profile and account survive the upgrade. The current candidate is an unsigned dev preview, so the unknown-publisher warning is expected.
3. Use **connect to an existing OC**, target `https://carter-oc.enjoyapier.cloud`, and complete browser PKCE/device approval through the Client.
4. Verify Workspace and Message, use the product's Agent connection instruction, restart both Windows and OC, and confirm automatic reconnection.
5. Record Client diagnostics and the updater receipt. Exercise the failed-candidate rollback path when a later canary is available.

The durable cross-machine handoff is also stored in OC at `project://windows-field-lab/context/runbook/deployment-takeover-2026-11-23.md`.
