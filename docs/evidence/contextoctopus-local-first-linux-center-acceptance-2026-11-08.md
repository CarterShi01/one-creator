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
`0.2.2-rc.6` Personal release acquired from the official ContextOctopus origin.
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

1. the first Owner must start a fresh time-bounded Instance claim and confirm it
   in a browser; the last unconfirmed claim has expired; and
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

The first commercial-path deployment exposed lifecycle and packaged-runtime
defects. Each was corrected on `master`, regression-tested, published in a new
signed release, and re-exercised on the real center.

| Commit | Defect | Accepted result |
| --- | --- | --- |
| `37d278c9` | update execution could not safely operate through the packaged installer mounts | updates use a receipt-safe instance root and retain release-switch rollback |
| `721ef6b4` | packaged lifecycle receipts could become unwritable/nested incorrectly | update, snapshot, and restore receipts persist in the owned instance root |
| `0927ed83` | an expired local claim permanently blocked retry and an HTTP error was mislabeled as unreachable Home | ordinary `pair` removes only an expired claim and creates a fresh bounded claim; pending valid claims still fail closed |
| `db572c65` | the identity-handoff response depended on an inline script that was rejected after the public and application CSP policies were combined | handoff uses a same-origin meta refresh and reaches the official one-Account login without an inline-script exception |
| `a01f37f1` | a failed update left the instance-global runtime environment pinned to target images before attempting to restart the previous release | same-data-format rollback restores the exact canonical environment of the current release before restart |
| `a01f37f1` | the official OC App selector included Python files below `oc_app/runtime` but omitted the required managed graph JSON seed | the seed is a required, validated product file and both architecture images load all 480 managed nodes |

The release source is the clean pushed revision
`a01f37f159197610b58900f6f96f1e347900cf76`, retained in `origin/master`
history and embedded in every rc.6 product image. The immutable rc.5 candidate
was not mutated after its failure: its evidence was retained, the defects were
fixed on `master`, and a distinct rc.6 release was built and accepted.

## Official rc.6 publication evidence

| Item | Evidence |
| --- | --- |
| Version | `0.2.2-rc.6` |
| Release ID | `0.2.2-rc.6-83010ff4f000` |
| Release manifest | `sha256:83010ff4f0007ad3392493bad460023079445ca91bd35ce030e64efc2363fc05` |
| Manifest signature | `sha256:df572cfc95e3c5565570f507c3a226259de119dbb606f8e96ccf8a1503d88f0b` |
| Installer OCI digest | `sha256:1499d78ebc64ef7074bfd6cf281f56bd812a3fe2ec0ea7263c4afe912345132d` |
| Installer launcher SHA-256 | `cff04bc308cbfe019e7ef81206ff6203a45ae9eb71543518c14ad415a4c7cb6a` |
| Release archive SHA-256 | `6bc6985d4ced53d901d7938064c7a5368d9165cef87b9f1c4c5c3684f79c4b2b` |
| Publication package SHA-256 | `68d633b51661ddd2929c2806d63a9a9486f755a029bf27edf4f78a99967d8b6f` |
| Public bootstrap SHA-256 | `58b2b7b43b08ff8c2016795f7a0fa59a27a67dbea4b11c1e25d2a0754e06e7b6` |

All eight OCI images referenced by the release were anonymously pulled and
verified by exact digest after publication. The active product image digests
are:

| Image | Digest |
| --- | --- |
| Edge | `sha256:8b417a9a60ff43575948b7a82c8368acaeeac75e6e415c8c73d019823af92ffa` |
| Panel | `sha256:d61abdf149be7a28fadd46b5fcef3ff75cfdfd1c350a956842b617bcde7a2b2c` |
| OC App | `sha256:62d4c4910651efccaf8fe5a2fa331749adbda9837108d050d680ffa0374bbf42` |
| Omnigent | `sha256:ee8c16382a7e80bb465e5fdd1c71145e853ef4aa26e4f906f22aa9d3d4e9772c` |
| Prefect/automation | `sha256:718237a2fda4b15ae4b04fe72a08d8d326b870f323541517d63cda0cb85d9e37` |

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
| Current release | `0.2.2-rc.6-83010ff4f000` |
| Previous rollback release | `0.2.2-rc.4-b1d9460d5698` |
| Data format | `1` |
| Product state | `installed=true`, `live=true`, `ready=true`, reason `ready` |
| Runtime | all nine services `running` and `healthy` |
| Business probe | `product-edge-ready=true` |

The instance-root directory name retains its first installed version for stable
storage identity; the authoritative current release is the immutable release
pointer and status above. Renaming the live storage root during an update would
create risk without changing product identity.

The rc.4 to rc.6 update passed backup validation, stopped the previous release,
started the exact target release, waited for all nine services, ran the product
probe, and atomically retained rc.4 as the previous release. Update receipt:

```text
state/receipts/update-620b6559d124f58e5fc0f9cf2ebe07f6.json
operation_id = 620b6559d124f58e5fc0f9cf2ebe07f6
result       = updated
restore_required = false
```

The rejected rc.5 attempt is also retained as evidence. It failed before the
release pointer changed because its OC App image omitted the managed graph
seed. The original updater then also failed to restart rc.4 because it reused
rc.5's instance-global environment. The host was recovered to a healthy rc.4,
both defects were regression-tested, and rc.6 proved the corrected update path.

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

Immediately before rc.6, a further all-nine-services snapshot passed:

| Property | Evidence |
| --- | --- |
| Operation | `2a987f4849858fdbb6601e55f6e28d41` |
| Receipt | `state/receipts/snapshot-2a987f4849858fdbb6601e55f6e28d41.json` |
| Archive SHA-256 | `066e4d80ab2df997aa251c0c79b5265fb2e5b243352e38e6647669efe336f24b` |
| Payload | 181,184,197 bytes, 4,048 files |
| Coverage | OC App, Kanboard, Omnigent artifacts/database, Prefect server/database/worker, private config, instance identity |
| Result | `verified=true`, `services_resumed=true` |

## Public ingress and domain evidence

Observed after rc.6 cutover:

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
publication bridge. An external probe found port 22 on the Beijing release host
unreachable. The current private-center host still has its separate SSH daemon
listening and had active administrator sessions during acceptance, so it was not
disabled as a side effect of installing the product. That host-administration
channel is not used by website download, OCI acquisition, browser access, or
remote OC clients.

`home=disabled` on `mcp.enjoyapier.cloud` is the expected separation-of-planes
signal, not a degradation. Account/claim authority lives only at the official
origin.

## Pairing and one-Account state

The expired-claim recovery behavior was exercised against the real official
Home during this release series:

1. the installer detected the expired local claim;
2. it durably removed only that expired claim;
3. it completed the signed registration challenge;
4. it wrote a new owner-only pending claim; and
5. `claim-status` returned `state=waiting_for_owner`, not the former false
   `official Home is unreachable` result.

That unconfirmed claim later expired, and rc.6 now reports that state honestly.
No claim secret is included in this evidence. The remaining Owner confirmation
is deliberately human-only and time bounded. After a fresh claim is confirmed,
the installer must exchange it for the local one-Account binding and then the
Owner Workspace/Omnigent single-sign-on journey can be accepted.

The unauthenticated browser path was nevertheless accepted through the human
boundary. A real Chromium session followed:

```text
mcp.enjoyapier.cloud/cockpit
  -> private /api/auth/start
  -> oc.enjoyapier.cloud/api/home/identity-handoff
  -> official /api/auth/start
  -> WorkOS AuthKit Sign in
```

All product-owned requests returned HTTP 200 or 302 and the former inline-script
CSP rejection did not recur. The browser stopped at the expected email/social
sign-in page without supplying Owner credentials.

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

## Native desktop acceptance boundary

A 2026-11-09 recheck confirmed that the missing Windows/macOS acceptance is an
execution-authority and native-lab boundary, not a failing product test being
hidden as success:

- the latest Windows, macOS, Linux, and Web GitHub-hosted jobs were rejected
  before a runner was allocated (`runner_id=0`, no executed steps); the GitHub
  check annotation reports failed account payments or an insufficient Actions
  spending limit;
- repository Actions secrets contain only the restricted website publication
  bridge credentials. The required Windows signing certificate/password, macOS
  signing certificate/password, Apple ID app-specific password, and Apple Team
  ID are not configured; and
- the available Windows real-machine control endpoint was unreachable at the
  transport layer during the recheck, while no eligible macOS x64/arm64 lab was
  available as a substitute.

Therefore no unsigned package, source build, browser-only check, or Linux-side
simulation is being promoted as native acceptance. The already-passed local
desktop contract tests remain useful engineering evidence, but the public
catalog correctly keeps Windows and macOS unavailable until the signed bytes
and real native journeys pass the existing release gates.

The code-side handoff to the current center was re-proved independently of
those native gates. From a clean source snapshot, desktop `0.4.1` accepted the
immutable rc.6 release URL and installer digest, verified the downloaded
Personal archive with its embedded ContextOctopus Ed25519 public key, and
matched release ID `0.2.2-rc.6-83010ff4f000` and manifest
`sha256:83010ff4f0007ad3392493bad460023079445ca91bd35ce030e64efc2363fc05`.
The desktop security/release suite passed 43/43, the independent Desktop
frontend built and passed lint/architecture boundaries, and all ten viewer and
private-browser transport tests passed.

Against the live installation, the stable `connection --json` contract
returned `https://mcp.enjoyapier.cloud`, the `/cockpit` Workspace URL, no
credential, and `agent_authorized=false`. It correctly reports
`owner_setup=required`: the address handoff is ready, while the human Owner
claim remains an explicit prerequisite rather than a hidden second account or
an Agent token.

The repository now also has a GitHub-independent operator-owned native release
path. A controlled Windows x64, Intel Mac, or Apple Silicon Mac builder must
prove a clean checkout at the approved `master` SHA, use an explicitly
disposable build environment, run the same signing/notarization and packaged
runtime gates, and export one source-bound handoff containing no signing
credential. The Linux publisher accepts only the exact three-target set,
rehashes all bytes, verifies their native and Personal-release receipts agree,
and emits a closed import receipt before website assembly. Candidate sealing
accepts explicit operator-owned source/build coordinates, so neither native
production nor website publication requires a GitHub-hosted runner or artifact.

This new path is contract-tested, not represented as native acceptance: no real
Windows/macOS signing identity or three-platform handoff has yet passed through
it. The public catalog therefore remains correctly unavailable for Windows and
macOS.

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

Disposable build cache cleanup after rc.6 reclaimed 6.157 GB without pruning
images or volumes. Root filesystem use fell to 83%, leaving approximately
17 GiB free at final inspection.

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
| rc.5 immutable candidate rejection | passed; failure retained and not overwritten |
| rc.4 -> rc.6 guarded update and previous pointer | passed |
| Rollback pointer retained | passed |
| Consistent backup and isolated restore | passed |
| rc.4 and pre-rc.6 consistency snapshots and service resume | passed |
| HTTPS public center and Workbench ingress | passed |
| Expired claim renewal | passed against production Home |
| Unauthenticated center -> official one-Account login redirect | passed in Chromium; no product CSP error |
| First Owner browser confirmation | fresh claim and owner action required; prior claim expired |
| One-login Owner -> Workspace -> Workbench journey | waiting on the human confirmation boundary |
| Hermes and historical OC runtime retirement | passed |
| Windows x64 signed native acquisition/connect journey | not accepted; signing authority absent, hosted runner blocked by billing, and real-machine control endpoint unavailable |
| macOS x64/arm64 notarized acquisition/connect journeys | not accepted; signing/notarization authority and eligible native labs absent; hosted runner blocked by billing |

## Next authorized actions

1. Start a fresh time-bounded claim; the Owner opens its URL, signs in with the
   one OC Account, and confirms this Instance.
2. Run `claim-status` and the normal first-Owner completion path, then verify
   Workspace and Omnigent admission without a second credential form.
3. Keep rc.6 labeled as a release candidate until the first-Owner journey is
   accepted.
4. Produce platform-signed Windows x64 and notarized macOS x64/arm64 artifacts
   through the existing native candidate gates, publish them on the official
   website, and run the protected real-machine acquisition/connect suites.

No architecture or deployment change is required merely to assign a different
domain later. That can be handled as a controlled ingress/identity-origin
migration after the current one-Account acceptance is complete.
