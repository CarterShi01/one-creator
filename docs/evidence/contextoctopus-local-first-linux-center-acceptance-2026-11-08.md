# ContextOctopus local-first Linux center acceptance

Date: 2026-11-08; final native re-acceptance 2026-11-10

Status: native Linux center, lifecycle, direct HTTPS ingress, external access,
retired-runtime cleanup, and a protected Windows x64 runtime journey are
accepted. Public product acquisition is deliberately closed by ADR 0152; first
Owner confirmation, Windows signing/security scanning, and signed/notarized
macOS packages remain open.

Superseded ingress conclusion (2026-11-09): the rc.7 checks below proved that
the center was reachable, but the Beijing-hosted reverse tunnel was only a
transition mechanism. It is not the accepted terminal architecture. A remote
customer center owns its public DNS and TLS ingress on the customer's machine;
the official website remains only the acquisition, Account/pairing, release,
and registry plane. The direct-ingress cutover is tracked separately and must
pass before the old relay is retired.

Final supersession (2026-11-10): the Compose/OCI rc.7 exercise recorded below
is retained as historical migration evidence only. The accepted center is now
the native systemd installation:

| Property | Final observation |
| --- | --- |
| Source revision in the runtime | `a5a076c1e13fa635d837610cba0291e882e27be6` |
| Installed release | `0.4.1-private.18-a5a076c1e13f` |
| Rollback release | `0.4.1-private.17-b168917bcd7e` |
| Instance ID | `10b3cd0fee6d2c8ef45c7e80a72d1bd1` |
| Product origin | `https://carter-oc.enjoyapier.cloud` |
| Workbench origin | `https://carter-studio.enjoyapier.cloud` |
| Lifecycle | `contextoctopus.service` active and enabled; phase `ready` |
| Runtime services | OC App, Prefect, Omnigent, work automation, bundled Caddy; 5/5 healthy |
| Persistence | product-owned SQLite/files; no PostgreSQL, Kanboard, OpenViking, Docker, or system Nginx |
| Owner | formal center `ownerReady=false`; a fresh Windows mock claim proved the complete one-Account write path, while real Account sign-in remains a human credential boundary |

The real install, repeated update/rollback, backup, restore, restart,
direct-domain TLS and Windows-VPS access paths passed. The final data backup is
`/var/lib/contextoctopus/instance/backups/acceptance-private18.zip` (24,204,617
bytes, 3,064 ZIP entries, mode 0600, SHA-256
`b0a2003db90abed5d48c8450d550419c4179c483db4053616cbc8f75e8d5c1f4`).
The archive passed `unzip -t` and contains no candidate runtime or private
transfer path. After the private18 cutover, repeated observation recorded zero
service restarts and zero errors/tracebacks after the new-start boundary; 53
automation flows completed during the recorded sample. The former Docker
center was retained only until restore acceptance completed, then removed.

The final deployment exercise also corrected three defects that only appeared
on the real systemd host:

- `f61dc5cf7`: an explicit local update path is copied atomically into the
  root-owned `/opt/contextoctopus/runtime/<release>` boundary before activation,
  instead of linking systemd to a path hidden by `ProtectHome`;
- `64b4cbf50`: the nonessential Prefect Late-state dashboard writer is disabled
  for the embedded SQLite edition; and
- `69edf1d5d`: embedded Prefect write transactions start with `BEGIN IMMEDIATE`,
  so scheduler and runner writes queue instead of failing during a deferred
  read-to-write upgrade.

The final Windows handoff additionally corrected portable local storage and
maintenance locks (`5323f7502`, `4c09d8cee`), activation and runtime filesystem
gaps (`08e2063fa`, `2f93fd29c`), strict Windows NTFS durability in Contexture
(`2cccfc483`, pinned by `b168917bc`), and invocation of the protected Owner CLI
(`a5a076c1e`).

Only private18 and one rollback runtime, private17, remain under `/opt`. All
older installed runtimes and unpacked Linux/Windows candidate and transfer
directories were deleted. Disk use returned to 84% with about 16 GiB
available.

Production acquisition is fail-closed. Commit `76b91823c` makes unavailable
desktop descriptors generate no Nginx byte route and prevents `/v2/**` from
falling through to the website SPA. Public observations after deployment:

| Public surface | Result |
| --- | --- |
| Website Windows/macOS entries | `Not available yet`; no download link |
| Website Linux server entry | `The server version is not published yet`; no shell command |
| `/downloads/catalog.json` | 200 metadata only; all three artifacts `available=false`, `url=null` |
| `/install.sh`, `/server/catalog.json` | 404 |
| `/releases/**`, `/v2/**`, old package URLs | 404 |
| Public website source maps | none |

The same results were re-observed from the Windows VPS on 2026-11-10. That external machine also
received HTTP 200 from the center health/server-info and Workbench root, proving
that the private center is reachable independently of the official website.

> Every later rc.7 command, image digest, OCI/publication statement and
> nine-container topology in this document describes the superseded validation
> path. It must not be used to reopen acquisition or reconstruct the product.

Design authority:

- [Local-first Personal product](../design/50-delivery/local-first-personal-product.md)
- [Local-first Personal delivery execution plan](../briefs/contextoctopus-local-first-personal-delivery-execution-plan.md)
- [Linux center acquisition](../design/50-delivery/linux-center-acquisition.md)

## Historical Compose decision (superseded by the native decision above)

The current host is now a real customer-controlled ContextOctopus center, not a
source-checkout development deployment. It runs the signed, website-published
`0.2.2-rc.7` Personal release acquired from the official ContextOctopus origin.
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
| `3306a4a0` | Kanboard created two Docker-managed anonymous volumes outside the product-owned backup and lifecycle boundary | the release gives the two transient paths bounded tmpfs mounts, rejects anonymous-volume regressions in release tests, and leaves only explicitly owned persistent data |

The release source is the clean pushed revision
`3306a4a0e66068c41725841f53461d85bf7157fd`, retained in `origin/master`
history and embedded in every rc.7 product image. The immutable rc.5 candidate
was not mutated after its failure: its evidence was retained, the defects were
fixed on `master`, and distinct rc.6 and rc.7 releases were built and accepted.

## Official rc.7 publication evidence

| Item | Evidence |
| --- | --- |
| Version | `0.2.2-rc.7` |
| Release ID | `0.2.2-rc.7-a1ab80b08dd6` |
| Release manifest | `sha256:a1ab80b08dd6054e80af26ba958b1fdaab0c1381c6f8760e20d67b1b6025ee28` |
| Manifest signature | `sha256:ce2e584b2c81824209662f618cb588b20076494eecdf6e731b0dab7f903bbc5d` |
| Installer OCI digest | `sha256:42e2c2576dae0c76b0624146068be618048ed4bb5e10da29459645bffc22a8f9` |
| Installer launcher SHA-256 | `68f10f37e48df6119e0560903b60fb840d48eba8c1981379ec6e2a5c70f2c906` |
| Release archive SHA-256 | `dea1209eee6a7115842f25bc6451d250380a5fb4e700d0cc0e12c8b8fddcd305` |
| Publication package SHA-256 | `c8c79367ab667e7e607dcf29f7df11c21ed455d9f112f0e161b4f637e016ce78` |
| Public bootstrap SHA-256 | `3328b08ae0e40a28053da6f956d9ae9cd184fe555545f457cd1455a22b283ea2` |

All eight OCI images referenced by the release were anonymously pulled and
verified by exact digest after publication. The active product image digests
are:

| Image | Digest |
| --- | --- |
| Edge | `sha256:6c444b5606ac32762053a83bfcd3d53497729985c73e421467353e3393b33578` |
| Panel | `sha256:b8ce8acc852c2121576e80bfdfd588e68e8ea4562176e005d3052e6b6d8b203f` |
| OC App | `sha256:51430f1e819c78ac619dadf4dfc497578203d08519aafb204d30d00aa1a2c28f` |
| Kanboard | `sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29` |
| Omnigent | `sha256:2c0fe236057660f6c756c65eb5aa4f9fc88a9582f8aa4a14e0733f08060b2aa3` |
| PostgreSQL | `sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139` |
| Prefect/automation | `sha256:36b9322b7290021683f7aa1084625e40c4b790212137c3e485282e6e8294d12e` |

The historical Linux catalog reported `status=available`, the same version and
the same installer/release hashes. ADR 0152 supersedes that publication: the
catalog and installer now return 404 and this historical command must not be
used:

```sh
# unavailable until the protected, signed release gate is explicitly approved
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
| Current release | `0.2.2-rc.7-a1ab80b08dd6` |
| Previous rollback release | `0.2.2-rc.6-83010ff4f000` |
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

The subsequent rc.6 to rc.7 update was acquired from the public official
website rather than from the source tree. It verified the signed archive,
consumed snapshot `3b84632307e110c43e11c20b0a594aa0`, started the exact
digest-pinned rc.7 release, passed all nine health checks and the product probe,
and atomically retained rc.6 as the rollback release. Update receipt:

```text
state/receipts/update-020da9b6bcbea388de24024f2f324f92.json
operation_id = 020da9b6bcbea388de24024f2f324f92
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

Immediately before rc.6, a further all-nine-services snapshot passed:

| Property | Evidence |
| --- | --- |
| Operation | `2a987f4849858fdbb6601e55f6e28d41` |
| Receipt | `state/receipts/snapshot-2a987f4849858fdbb6601e55f6e28d41.json` |
| Archive SHA-256 | `066e4d80ab2df997aa251c0c79b5265fb2e5b243352e38e6647669efe336f24b` |
| Payload | 181,184,197 bytes, 4,048 files |
| Coverage | OC App, Kanboard, Omnigent artifacts/database, Prefect server/database/worker, private config, instance identity |
| Result | `verified=true`, `services_resumed=true` |

Immediately before rc.7, the production-path updater required and consumed a
new all-nine-services snapshot:

| Property | Evidence |
| --- | --- |
| Operation | `3b84632307e110c43e11c20b0a594aa0` |
| Receipt | `state/receipts/snapshot-3b84632307e110c43e11c20b0a594aa0.json` |
| Archive SHA-256 | `aaedaf270b3d2938da2f23b7ac11ca8edb2048b4f02c559d4027a1812b8cd8ef` |
| Payload | 198,668,676 bytes, 4,480 files |
| Coverage | OC App, Kanboard, Omnigent artifacts/database, Prefect server/database/worker, private config, instance identity |
| Result | `verified=true`, `services_resumed=true` |

## Public ingress and domain evidence

Observed after rc.7 cutover:

| Request | Result | Meaning |
| --- | --- | --- |
| `https://oc.enjoyapier.cloud/api/health` | HTTP 200, `home=ready` | official website/Account plane is live |
| `https://mcp.enjoyapier.cloud/api/health` | HTTP 200, `home=disabled` | private center is live and does not embed Official Home |
| `https://studio.enjoyapier.cloud/health` | HTTP 200, `status=ok` | private Workbench runtime is live |

These observations proved rc.7 reachability, not the final ownership boundary.
The retained managed reverse ingress traversed the official Beijing host and is
therefore a temporary relay to be removed after the customer machine's own
domain, trusted TLS, and direct 80/443 ingress pass. Public port 22 remains
unnecessary: the website publisher uses its pre-existing restricted private
publication bridge, while customer browsers reach the center only over HTTPS.
An external probe found port 22 on the Beijing release host unreachable. The
private-center host still has its separate administrator SSH channel, but that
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

That unconfirmed claim later expired, and rc.7 now reports that state honestly.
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

After the rc.7 website publication and center update, a fresh real Firefox
session repeated the public journey. `https://mcp.enjoyapier.cloud` reached the
hosted one-Account `Sign in` page and rendered the email, Google, Microsoft,
GitHub, and Apple choices. The browser emitted third-party AuthKit CSP
report-only diagnostics, but they did not block rendering or navigation. The
session was closed without entering a credential.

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

On 2026-11-10 a protected `windows-x86_64` private18 runtime was transferred to
the Windows VPS through the private Tailscale bridge and accepted on the native
machine. The 332,210,065-byte archive matched SHA-256
`23bfcf84ae3548f3d6e1465dc75dafa297fd55f02af9943089f9e163b72a718f`;
the extracted product contained zero `.py` files and zero source maps, and its
native library matched SHA-256
`1564b8d44cb25fbcf266ba3c17128ebc3a7593f27bfa2ab2d0e286e3cc4cfe6c`.
A fresh local Instance reached 4/4 healthy services, completed an automation
flow, recorded zero tracebacks, and stopped cleanly. The same fresh Instance
then passed the mock onboarding sequence `waiting_for_owner -> claimed -> free
activation -> ready_for_login`; the real protected Owner writer persisted
`ownerReady=true`, kept WorkOS as the authentication authority, and created no
local password. This proves the product path without pretending that a mock
identity is the founder's real Account confirmation.

The Windows VPS has Defender antivirus and real-time protection disabled, no
Authenticode identity is installed, and no eligible macOS x64/arm64 lab was
available. Therefore the Windows result is a protected-runtime engineering
acceptance, not approval to publish an unsigned package. The public catalog
correctly remains unavailable.

The earlier 2026-11-09 recheck established why GitHub-hosted release jobs could
not substitute for the operator-owned native path:

- the latest Windows, macOS, Linux, and Web GitHub-hosted jobs were rejected
  before a runner was allocated (`runner_id=0`, no executed steps); the GitHub
  check annotation reports failed account payments or an insufficient Actions
  spending limit;
- repository Actions secrets contain only the restricted website publication
  bridge credentials. The required Windows signing certificate/password, macOS
  signing certificate/password, Apple ID app-specific password, and Apple Team
  ID are not configured; and
- the Windows real-machine control endpoint was unreachable during that earlier
  recheck; it was restored and used for the private18 evidence above, while no
  eligible macOS x64/arm64 lab became available.

Therefore no unsigned package, source build, browser-only check, or Linux-side
simulation is being promoted as native acceptance. The already-passed local
desktop contract tests remain useful engineering evidence, but the public
catalog correctly keeps Windows and macOS unavailable until the signed bytes
and real native journeys pass the existing release gates.

The most recent full code-side desktop download/verification suite was proved
independently of those native gates. From a clean source snapshot, desktop
`0.4.1` accepted the immutable rc.6 release URL and installer digest, verified
the downloaded Personal archive with its embedded ContextOctopus Ed25519 public key, and
matched release ID `0.2.2-rc.6-83010ff4f000` and manifest
`sha256:83010ff4f0007ad3392493bad460023079445ca91bd35ce030e64efc2363fc05`.
The desktop security/release suite passed 43/43, the independent Desktop
frontend built and passed lint/architecture boundaries, and all ten viewer and
private-browser transport tests passed.

After the rc.7 cutover, the Linux publisher refreshed the shared native-build
preflight from its stale local rc.4 input to the exact public rc.7 URL and
installer digest. The desktop verifier independently downloaded the website
archive, verified its embedded Ed25519 signature, and matched release ID
`0.2.2-rc.7-a1ab80b08dd6` and manifest
`sha256:a1ab80b08dd6054e80af26ba958b1fdaab0c1381c6f8760e20d67b1b6025ee28`.
The current desktop security/release contract suite passed 45/45 and the
release-candidate Python checks passed 2/2. This prepares the common input but
does not substitute for a signed native build or real-machine acceptance.

Against the live rc.7 installation, the stable `connection --json` contract
returned release ID `0.2.2-rc.7-a1ab80b08dd6`,
`https://mcp.enjoyapier.cloud`, the `/cockpit` Workspace URL, no credential,
and `agent_authorized=false`. It correctly reports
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

After native backup/restore acceptance, the nine stopped legacy Personal
containers, their 61 exact ContextOctopus image IDs, and the old
`official-0.2.2-rc.1` instance root were removed. No global image or volume
prune was used. A recovery archive was first copied to
`/var/lib/contextoctopus/instance/backups/legacy-docker-0.2.2-rc.1.tar.gz`,
mode 0600, with SHA-256
`31e3e93fcf1cc3313787b85b4a07b1d6bbcbad07b2ee9cbf9def483bc63c8227`.

Final exact searches found no ContextOctopus, Hermes or Notebook container or
image, and no Hermes/Notebook process, systemd unit or Nginx configuration. The
disabled `oc-notebook-autocommit.service`, Notebook virtual host/allow file and
the historical Hermes Nginx backup were removed. System Nginx remains disabled
and inactive; the product edge is its bundled Caddy.

Unrelated `oc-derper`, four restricted bridge containers, `shadowbox`, and
`lisa-cn-upstream-relay` were preserved and remained running. Tailscale Serve
was not changed. Obsolete native build duplicates and unprotected local
candidate bundles were also deleted; the installed current release and exactly
one rollback release remain. After the private18 cleanup, root filesystem use
is 84%, leaving approximately 16 GiB free.

## Acceptance ledger

| Gate | Result |
| --- | --- |
| Terminal local-first design and execution plan | accepted and committed |
| Base runtime without OpenViking | passed |
| Native five-process release contract | passed |
| Real CPython/Caddy x86_64 bundle; no source maps | passed |
| systemd install and automatic start | passed |
| Native update and exact previous pointer | passed; one rollback retained |
| Consistent backup and isolated restore | passed |
| Direct customer-domain center and Workbench TLS | passed |
| Windows-VPS external access | passed |
| Unauthenticated center/Workbench -> one-Account sign-in | passed in Firefox; no raw OIDC 401 |
| Official website public acquisition security hold | passed; UI unavailable and package namespaces 404 |
| First Owner browser confirmation | owner action required; never replaced with a mock identity on the formal instance |
| Windows protected runtime create/start/flow/stop | passed on native Windows x64; 4/4 healthy, one completed flow, zero tracebacks |
| Windows mock one-Account onboarding | passed; `ownerReady=true`, WorkOS authority, no local password |
| One-login Owner -> Workspace -> Workbench journey | waiting on the human confirmation boundary |
| Legacy Docker, Hermes and Notebook retirement | passed |
| Windows x64 signed package acquisition/connect journey | not accepted; intentionally unpublished pending protection/signing |
| macOS x64/arm64 notarized package journeys | not accepted; intentionally unpublished pending protection/signing |

## Next authorized actions

1. Start a fresh time-bounded claim; the Owner opens its URL, signs in with the
   one OC Account, and confirms this Instance.
2. Run `claim-status` and the normal first-Owner completion path with the real
   founder Account, then verify Workspace and Omnigent admission without a
   second credential form. The equivalent mock path has already passed on
   native Windows and must not be mistaken for this human credential step.
3. Keep all acquisition routes closed. Local files and mock origins are the
   accepted test mechanism until the security gate below is complete.
4. Before any candidate is exposed, complete security scanning, hardening,
   owner-approved source protection/package encryption, platform signing and
   provenance verification required by ADR 0152. Then obtain explicit owner
   approval for that immutable candidate and run the real-machine suites.

No architecture or deployment change is required merely to assign a different
domain later. That can be handled as a controlled ingress/identity-origin
migration after the current one-Account acceptance is complete.
