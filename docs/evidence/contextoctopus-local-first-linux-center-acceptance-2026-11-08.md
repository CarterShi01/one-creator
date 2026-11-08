# ContextOctopus local-first Linux center acceptance

Date: 2026-11-08

Status: Linux release, publication, installation, update, recovery, and public
ingress accepted as a release candidate; first Owner confirmation and native
Windows/macOS acceptance remain open.

Design authority:

- [Local-first Personal product](../design/50-delivery/local-first-personal-product.md)
- [Local-first Personal delivery execution plan](../briefs/contextoctopus-local-first-personal-delivery-execution-plan.md)
- [Linux center acquisition](../design/50-delivery/linux-center-acquisition.md)

## Decision

The current host is now a real customer-controlled ContextOctopus center, not a
source-checkout development deployment. It runs the signed, website-published
`0.2.2-rc.4` Personal release acquired from the official ContextOctopus origin.
All nine implementation services are healthy and controlled as one product
lifecycle. The private center and its Workbench are reachable through the
existing HTTPS ingress; no public SSH port is part of product acquisition or
operation.

The public product plane remains separate even though it is operated on the
Beijing release host. It supplies the website, Account/Instance pairing,
immutable Linux release bytes, and the official OCI registry. It does not host
or proxy the private center's Projects, Work, Memory, executions, databases, or
backups.

This is not a complete cross-platform GA acceptance. Two gates remain honest
and explicit:

1. the first Owner must confirm the time-bounded Instance claim in a browser;
   the machine is currently waiting for that human confirmation; and
2. signed Windows x64 and notarized macOS x64/arm64 packages have not been
   published and exercised on eligible native machines.

The first gate does not prevent the center from running. The second means that
the `Connect to existing OC` journey is source/contract tested but not yet
accepted as a native Windows/macOS product journey.

## Product topology accepted

```text
                          operator-maintained official plane
                https://oc.enjoyapier.cloud
          website + Account/claim + Linux catalog + OCI registry
                                  |
                                  | signed release / one Account claim
                                  v
                       customer-controlled private plane
          https://mcp.enjoyapier.cloud       https://studio.enjoyapier.cloud
                     |                                  |
                     v                                  v
                   Edge ------------------------ Omnigent Workbench
                     |
                   Panel
                     |
                   OC App
                  /  |  \
          Kanboard Omnigent Prefect/automation
                    |          |
                 PostgreSQL  PostgreSQL
```

The private Compose project is `contextoctopus`. Its nine services are:

| Service | Accepted responsibility | Public host exposure |
| --- | --- | --- |
| `edge` | private Workspace assets and route boundary | loopback `127.0.0.1:8787`, reached only through managed HTTPS ingress |
| `panel` | browser session, identity handoff, frontend BFF | none |
| `oc-app` | Account/domain authority, APIs, MCP, adapters | none |
| `kanboard` | Work persistence adapter | none |
| `omnigent-server` | execution and Workbench runtime | loopback `127.0.0.1:6767`, reached only through managed HTTPS ingress |
| `omnigent-postgres` | Omnigent persistence | none |
| `prefect-server` | private automation orchestration | none |
| `prefect-postgres` | Prefect persistence | none |
| `work-automation` | product-owned flows and worker | none |

These are implementation services, not user-facing products or separate
accounts. OpenViking is not in the base runtime. Hermes is not in the release
or deployment boundary.

## Source corrections found by the first full deployment

The first commercial-path deployment exposed three lifecycle defects. Each was
corrected on `master`, regression-tested, published in a new signed release,
and re-exercised on the real center.

| Commit | Defect | Accepted result |
| --- | --- | --- |
| `37d278c9` | update execution could not safely operate through the packaged installer mounts | updates use a receipt-safe instance root and retain release-switch rollback |
| `721ef6b4` | packaged lifecycle receipts could become unwritable/nested incorrectly | update, snapshot, and restore receipts persist in the owned instance root |
| `0927ed83` | an expired local claim permanently blocked retry and an HTTP error was mislabeled as unreachable Home | ordinary `pair` removes only an expired claim and creates a fresh bounded claim; pending valid claims still fail closed |

The release source is the clean pushed revision
`0927ed8384b8b537a82c7ba32e63537c4dbab95d`, retained in `origin/master`
history. While this acceptance was being recorded, `master` advanced through
`72472f02` with separately versioned Team-runtime and startup-catalog work. The
local source checkout was reconciled to that latest revision, but those later
source changes were deliberately not injected into the already signed rc.4
deployment. They require the next explicit build, signature, publication, and
update cycle.

## Official rc.4 publication evidence

| Item | Evidence |
| --- | --- |
| Version | `0.2.2-rc.4` |
| Release ID | `0.2.2-rc.4-b1d9460d5698` |
| Release manifest | `sha256:b1d9460d5698249d3303336cf26142ec6264038cc49c5ed08137b08651861b4e` |
| Manifest signature | `sha256:73f1b2cc3b722b03f20212cc37e605d634adf38cb7d52b6675792c53bf5b82ab` |
| Installer OCI digest | `sha256:59da347e08a3b460894d9f366ba2f50c622f2a0308643dd6e4d8227135227ea5` |
| Installer launcher SHA-256 | `1c7606570eda45bddebb954be50e3046b1363c9d45cb014ecea57c88984140e3` |
| Release archive SHA-256 | `914e890f1e3a65d83db35bb30c2594e7235645bc0d6fb4f4b9f0e8c19cb4e28e` |
| Publication package SHA-256 | `dccfdefaf4699518cb9d8ebed4f51f2eacfd3c446c70f243a558642e295f17c8` |
| Public bootstrap SHA-256 | `1bbf1e64dc1a8578743914e8318beef14053c248104fc03c8686c2f9e83895e2` |

All eight OCI images referenced by the release were anonymously pulled and
verified by exact digest after publication. The active product image digests
are:

| Image | Digest |
| --- | --- |
| Edge | `sha256:34828a672ebefcd20fb9c6e51695f23c7570e3a42acc499aa13ffa418b2fb9b3` |
| Panel | `sha256:64efc8f7efae77836ae0afcc7021e73f29f8108c0994367c2916e9cabd965843` |
| OC App | `sha256:9eaf458e6c9e45f495e1da3ae3cf23b1bde2b90a016a3d32aa9b3240d42cbaa4` |
| Omnigent | `sha256:1267a53116cf54992a7373e149b9d7fcd323b7243b375f466dd83447ce42a5e8` |
| Prefect/automation | `sha256:31803323b198ca315d0eec46a887479ec66222b74ade481b5e45009e7e2c3972` |

The official Linux catalog reports `status=available`, the same version and
the same installer/release hashes. The acquisition command is:

```sh
curl -fsSL https://oc.enjoyapier.cloud/install.sh | bash
```

This route has no GitHub Release, GitHub Actions artifact, GHCR, source
checkout, public SSH, or mutable image-tag dependency.

## Installed center evidence

The installed instance is:

| Property | Observed value |
| --- | --- |
| Instance ID | `404ea2f83f0cc77dfe725374b675fc4a` |
| Target | `existing-server` |
| Instance root | `/home/claude-user/.contextoctopus/official-0.2.2-rc.1` |
| Current release | `0.2.2-rc.4-b1d9460d5698` |
| Previous rollback release | `0.2.2-rc.3-d78ba84a6143` |
| Data format | `1` |
| Product state | `installed=true`, `live=true`, `ready=true`, reason `ready` |
| Runtime | all nine services `running` and `healthy` |
| Business probe | `product-edge-ready=true` |

The instance-root directory name retains its first installed version for stable
storage identity; the authoritative current release is the immutable release
pointer and status above. Renaming the live storage root during an update would
create risk without changing product identity.

The rc.3 to rc.4 update passed backup validation, stopped the previous release,
started the exact target release, waited for all nine services, ran the product
probe, and atomically retained rc.3 as the previous release. Update receipt:

```text
state/receipts/update-c066de5ebb2923afe1ba972fe4b3da2d.json
operation_id = c066de5ebb2923afe1ba972fe4b3da2d
result       = updated
restore_required = false
```

## Backup and recovery evidence

Before rc.4, the complete rc.3 recovery path was exercised, not only planned:

- snapshot operation `47eb11a42602bbd15a78b973ef0016ce`;
- archive SHA-256
  `1d8b0ced0422ad0e7a337757b3c360b68d78d1df5c02e5200e52577eaa74ed20`;
- isolated verified restore operation `07d2206bede9c16df81f13537cedc203`;
- restore completed at `2026-11-08T14:44:46.372786Z`; and
- the lifecycle consumed the receipt from the installed instance root, proving
  that the packaged writable-receipt fix works in the real layout.

After the rc.4 update, a new all-nine-services consistency snapshot passed:

| Property | Evidence |
| --- | --- |
| Operation | `fb17953a4bd1cf98c581f19707f59ce6` |
| Receipt | `state/receipts/snapshot-fb17953a4bd1cf98c581f19707f59ce6.json` |
| Archive SHA-256 | `abbe32ff5b9b01f20f5cdd7c268aeb10816c99dbb4ba98220ce6bb50b1553350` |
| Payload | 163,424,741 bytes, 3,607 files |
| Coverage | OC App, Kanboard, Omnigent artifacts/database, Prefect server/database/worker, private config, instance identity |
| Result | `verified=true`, `services_resumed=true` |

The snapshot archive and receipts are owner-local operational material and are
not publication artifacts.

## Public ingress and domain evidence

Observed after rc.4 cutover:

| Request | Result | Meaning |
| --- | --- | --- |
| `https://oc.enjoyapier.cloud/api/health` | HTTP 200, `home=ready` | official website/Account plane is live |
| `https://mcp.enjoyapier.cloud/api/health` | HTTP 200, `home=disabled` | private center is live and does not embed Official Home |
| `https://studio.enjoyapier.cloud/health` | HTTP 200, `status=ok` | private Workbench runtime is live |

Therefore a new domain is not required to make this center publicly reachable.
The current production names already terminate HTTPS and traverse the retained
managed reverse ingress. A future owner-chosen domain is a product/branding
change, not a repair for current connectivity. Public port 22 is unnecessary;
the website publisher continues to use the pre-existing restricted private
publication bridge.

`home=disabled` on `mcp.enjoyapier.cloud` is the expected separation-of-planes
signal, not a degradation. Account/claim authority lives only at the official
origin.

## Pairing and one-Account state

The expired-claim recovery behavior was exercised against the real official
Home after installing rc.4:

1. the installer detected the expired local claim;
2. it durably removed only that expired claim;
3. it completed the signed registration challenge;
4. it wrote a new owner-only pending claim; and
5. `claim-status` returned `state=waiting_for_owner`, not the former false
   `official Home is unreachable` result.

No claim secret is included in this evidence. The remaining Owner confirmation
is deliberately human-only and time bounded. After confirmation, the installer
must exchange the claim for the local one-Account binding and then the Owner
Workspace/Omnigent single-sign-on journey can be accepted. If the claim expires,
the ordinary `pair` command now safely generates another one.

## Runtime integration evidence

The retained open-source engines are real runtime components, not advertised
health mocks:

- Omnigent answered its real health endpoint;
- Prefect answered its real API health endpoint;
- the worker registered `oc-work-dispatch`, `oc-work-hitl-reconciler`, and
  `oc-work-task` flows;
- Prefect held `scan-ready`, `resume-human-waits`, and `execute-task`
  deployments; and
- completed Prefect flow runs were observed before the final release cutover.

The base content adapter is the local filesystem implementation. Neither
OpenViking nor a vector/model/embedding credential is required for first boot.

## Retirement and host hygiene

The following exact historical product-owned runtime was removed after route
and ownership checks:

- Hermes configuration/data/runtime roots and historical Hermes release roots;
- the retired Hermes provider storage roots;
- old `oc-gateway`, `oc-tailscale`, `oc-panel`, and `oc-omnigent-edge`
  containers on the Beijing release host; and
- their exact unreferenced historical images.

Final checks found no Hermes image, container, service, or process. The
`oc-notebook-autocommit.service` unit remains installed only as an inert
historical unit and is confirmed `disabled` and `inactive`.

Unrelated `shadowbox`, `lisa-cn-upstream-relay`, and
`oc-beijing-ssh-bridge` workloads were preserved. No global image/volume prune
was used. The current and previous signed OC release images remain intentionally
available for rollback.

Disposable build cache cleanup reduced root filesystem use from 85% to 80%,
leaving approximately 19 GiB free at final inspection.

## Acceptance ledger

| Gate | Result |
| --- | --- |
| Terminal local-first design and execution plan | accepted and committed |
| Base runtime without OpenViking | passed |
| Nine-service release contract | passed |
| Clean source tests and publication tests | passed |
| Signed multi-architecture OCI publication | passed |
| Anonymous exact-digest registry acquisition | passed for all release images |
| Official website Linux acquisition | passed |
| Fresh Linux install path | passed in this execution series |
| rc.2 -> rc.3 -> rc.4 update chain | passed |
| Rollback pointer retained | passed |
| Consistent backup and isolated restore | passed |
| rc.4 consistency snapshot and service resume | passed |
| HTTPS public center and Workbench ingress | passed |
| Expired claim renewal | passed against production Home |
| First Owner browser confirmation | waiting for owner |
| One-login Owner -> Workspace -> Workbench journey | blocked by the pending human confirmation |
| Hermes and historical OC runtime retirement | passed |
| Windows x64 signed native acquisition/connect journey | not accepted; signed native artifact and eligible lab run absent |
| macOS x64/arm64 notarized acquisition/connect journeys | not accepted; notarized artifacts and eligible lab runs absent |

## Next authorized actions

1. The Owner opens the current time-bounded claim URL, signs in with the one OC
   Account, and confirms this Instance.
2. Run `claim-status` and the normal first-Owner completion path, then verify
   Workspace and Omnigent admission without a second credential form.
3. Keep rc.4 labeled as a release candidate until the first-Owner journey is
   accepted.
4. Produce platform-signed Windows x64 and notarized macOS x64/arm64 artifacts
   through the existing native candidate gates, publish them on the official
   website, and run the protected real-machine acquisition/connect suites.

No architecture or deployment change is required merely to assign a different
domain later. That can be handled as a controlled ingress/identity-origin
migration after the current one-Account acceptance is complete.
