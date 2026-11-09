# ContextOctopus local-first Personal delivery execution plan

> **2026-11-09（ADR 0150）：本文描述的 Docker Compose 交付已退役。** 现在只有一个原生运行时和两种部署形态
> （本地 / 私有云），见 [部署总览](../../deployment/README.md) 与 [终态设计](oc-commercial-end-state-design.md)。以下内容仅作历史记录。

Status: active execution contract

Date: 2026-11-08

Design authority: [Local-first Personal product](../design/50-delivery/local-first-personal-product.md)

## 1. Objective

Deliver and prove the complete natural-user journey:

```text
official website
  -> download one OC product
  -> Start this OC on Linux
  -> claim the first Owner with the one OC Account
  -> use the locally deployed frontend, backend, content, Workbench and automation
  -> join that center from Windows and macOS
```

The result must use the official website and registry, contain no base
OpenViking or Hermes runtime, keep Edge/Panel/OC App separated, and retain the
initial Omnigent, Prefect, Kanboard, and database services behind one product
lifecycle.

Work proceeds autonomously through safe in-scope diagnosis and repair. Missing
external signing identities or human-only provider approval may prevent a
stable public label, but do not justify replacing real gates with fake evidence.

## 2. Starting state

Recorded at the beginning of this execution:

- repository: `master@d860a6ba`, aligned with `origin/master`;
- the worktree contains an unfinished base local-content implementation and
  removal of OpenViking from the old five-service Personal release;
- that unfinished work incorrectly leaves only Edge, Panel, OC App, and
  Kanboard and must be extended to the terminal nine-service runtime;
- deployment host `VM-0-13-ubuntu` has approximately 27 GiB free and currently
  runs only unrelated `oc-beijing-ssh-bridge`, `lisa-cn-upstream-relay`, and
  `shadowbox` containers;
- Beijing host `VM-0-15-ubuntu` is reachable through the existing private host
  alias/bridge; Nginx, Docker, and the official OCI registry are active;
- the public website, Account/Console, download catalog, Linux catalog, and
  registry endpoints respond;
- public desktop artifacts are intentionally unavailable and the Linux
  bootstrap safely exits without mutation;
- Beijing still runs historical OC public-path containers that require a
  dependency audit before removal; and
- unrelated Lisa, StockWise, Dify, and other host workloads are out of scope.

## 3. Non-negotiable constraints

1. Preserve unrelated worktree edits, host services, containers, data, and
   publication bytes.
2. Use `apply_patch` for source/document edits and exact owned paths for cleanup.
3. Do not expose Beijing port 22 as a customer or publication requirement.
4. Do not publish customer dependencies through GitHub Releases or GHCR.
5. Do not call an unsigned native package stable.
6. Do not represent a dry run, mocked engine, healthy proxy, or available
   catalog as a completed user journey.
7. Do not merge Edge or Panel into OC App in this delivery.
8. Do not expose independent Omnigent, Prefect, Kanboard, or database login to
   a normal user.
9. Keep the approved five-GiB release-host free-space requirement.
10. Treat the official and private planes as separate deployments even when
    both run on the Beijing Linux host during acceptance.

## 4. Work breakdown and gates

### Phase A — baseline and authority

- A1. Commit the terminal design and this execution plan.
- A2. Mark old Personal runtime documents as superseded where they contradict
  the terminal runtime.
- A3. Reconcile the unfinished local-content changes with current master.
- A4. Remove generated RC bytes from source-control scope and retain them only
  as disposable evidence when useful.

Gate A: repository checks pass, canonical documents do not describe
OpenViking as base or Omnigent/Prefect as deferred, and the working diff has a
single explainable direction.

### Phase B — official-plane dependency audit

- B1. Record Beijing Nginx routes, active services, Compose projects, storage
  roots, and the owning deployment scripts without reading secret values.
- B2. Classify each OC-named unit as official official/site/download/registry/account,
  historical private Cockpit/Agent/Workbench, or unrelated.
- B3. Prove which current routes depend on `oc-panel`, `oc-gateway`, Tailscale,
  and `oc-omnigent-edge`.
- B4. Produce an exact removal/cutover set; perform no broad cleanup.

Gate B: the official website, download, registry, and Account services have an
independent retained path and every planned removal has an owner and rollback.

### Phase C — nine-service Personal runtime

- C1. Keep the owned local filesystem content provider as the base provider.
- C2. Add digest-pinned Omnigent Server and PostgreSQL to Personal Compose and
  official image/release contracts.
- C3. Add digest-pinned Prefect Server, PostgreSQL, and product automation
  worker.
- C4. Wire OC App and worker adapters to Kanboard, Omnigent, Prefect, and local
  content using private service names.
- C5. Add persistent owned directories, database initialization/migration,
  health checks, ordered startup, bounded shutdown, resource checks, and
  backup/restore membership.
- C6. Update the deployment schema, release manifest, source manifest,
  maintenance, doctor, image policy, and deployed-unit declaration.
- C7. Reject Hermes and base OpenViking in source payload, image list, Compose,
  recovery, and publication contracts.

Gate C: all eight services render as one valid digest-pinned Compose project,
only Edge has ingress, and offline deployment self-tests pass.

### Phase D — one Account and Workbench admission

- D1. Enable Panel's existing minimal Omnigent OIDC issuer in the private
  Personal deployment.
- D2. Generate the OIDC client secret, signing key, cookie secret, and internal
  database/service credentials during first run without exposing them as user
  accounts.
- D3. Configure Omnigent to trust only the exact issuer, client, redirect URI,
  stable OC subject, and allowed private origin.
- D4. Add Edge routing/CSP for the authenticated Workbench origin and preserve
  top-level OIDC handoff/deep links.
- D5. Disable normal Omnigent password/admin entry; retain only a protected,
  audited break-glass/recovery mechanism if the engine requires it.
- D6. Verify logout, suspend, role, Session TTL, and workload/human separation
  to the supported release gate; record any upstream revocation limitation
  honestly.

Gate D: a claimed Owner signs in once and reaches Workbench without a second
credential form; internal consoles and credentials remain unreachable.

### Phase E — one-product onboarding and lifecycle

- E1. Make native Desktop `Start this OC` acquire the approved Personal release
  and install complete frontend/backend state.
- E2. Make `Connect to existing OC` validate exact HTTPS/loopback endpoints and
  never create another brain on failure.
- E3. Keep the trusted local onboarding/lifecycle window independent from the
  unprivileged private Workspace window.
- E4. Make Linux `install.sh` and the packaged controller share the same
  release, first-run, resumability, doctor, start, stop, backup, restore,
  update, rollback, and uninstall contracts.
- E5. Remove model/vector configuration from the base first-run journey.

Gate E: a novice can reach first Workspace value without source code, JSON,
Docker Compose, model credentials, internal service names, or a second login.

### Phase F — official build and publication

- F1. Build heavy artifacts on the deployment/build machine, not Beijing.
- F2. Mirror all third-party runtime images into
  `oc.enjoyapier.cloud/contextoctopus/mirror` and publish owned images under
  `.../personal`, all referenced by digest.
- F3. Build an immutable Personal archive, installer, source/provenance
  manifests, checksums, and signatures.
- F4. Transfer the closed publication package through the existing private
  bridge/forced-command path.
- F5. Keep production catalogs fail-closed until staged bytes pass acceptance.

Gate F: a staged official-origin candidate installs without GitHub, GHCR, a
source checkout, mutable tags, or public SSH.

### Phase G — isolated live acceptance

- G1. Install from the staged official-origin candidate into an isolated owned
  root and Compose project.
- G2. Exercise first Owner claim, Account admission, Workspace, Project, Work,
  local content, Omnigent Workbench, and one real Prefect-backed automation.
- G3. Exercise reboot/restart, update no-op, failed update rollback, backup,
  restore candidate validation, export, doctor, and safe uninstall.
- G4. Simulate official-plane outage after local Session establishment.
- G5. Scan filesystem, image list, environment keys, logs, and public routes for
  forbidden Hermes/OpenViking base dependencies and secret leakage.
- G6. Measure disk/memory and clear only disposable build/cache evidence if
  capacity approaches the safe floor.

Gate G: real engines and real release bytes pass; no mock result is accepted.

### Phase H — RC publication and Linux center cutover

- H1. Publish an explicitly labeled RC in the public official/site/catalog.
- H2. Inventory and back up old owned OC/Hermes state on the selected Linux
  center host.
- H3. Stop/remove exact old OC/Hermes units, containers, images, and owned
  runtime data while preserving unrelated services.
- H4. Install the RC through the public website path, not the repository.
- H5. Complete Owner claim, health, reboot/autostart, and private HTTPS ingress.
- H6. If Beijing is used for the private center acceptance, deploy it as a
  distinct Compose project/network/storage root beside the official plane.

Gate H: the selected Linux machine runs only the new official OC deployment for
the OC role and survives a host reboot.

### Phase I — official-plane retirement of historical private paths

- I1. Cut public Account/Instance routes to the retained official-only service.
- I2. Remove the audited historical private Gateway, tunnel, Workbench edge,
  and old OC runtime only after replacement smoke passes.
- I3. Prove no private Project/Work/Memory/execution data is served or stored by
  the official plane.
- I4. Re-run website, Account, download, registry, TLS, fail-closed path, and
  unrelated-service health checks.

Gate I: official and private planes can be independently stopped and restored
on the same host without route, secret, storage, or lifecycle coupling.

### Phase J — joined-client E2E and stable release

- J1. Acquire the real Windows and macOS native packages from the website.
- J2. Join the Linux center with the one OC Account and open the private
  Workspace and Workbench without another login.
- J3. Verify reconnect, center restart, client disconnect, remote-stop refusal,
  and no accidental center creation.
- J4. Obtain and verify real Windows signing and macOS signing/notarization
  evidence before changing the label from RC/preview to stable.
- J5. Publish stable immutable bytes and retain the accepted RC/rollback
  evidence according to release policy.

Gate J: the natural cross-platform journey passes and the public label matches
the actual signing and acceptance evidence.

## 5. Destructive-operation order

Cleanup follows this order and never precedes a valid candidate:

1. inventory exact targets and owners;
2. capture version, route, storage, and backup evidence;
3. validate replacement in isolation;
4. stop the old target;
5. smoke the replacement;
6. remove old containers/units/images;
7. retain or explicitly migrate owned private data;
8. verify unrelated workloads; and
9. document recovery or irreversible deletion.

Disk pressure is handled first by inspecting `df`, Docker usage, build caches,
staging directories, and immutable release retention. Safe candidates are
failed build layers, disposable staging, obsolete package caches, and exact
unreferenced images. Active containers, current/rollback releases, volumes,
unknown directories, and user data are never broadly pruned.

## 6. Evidence ledger

Each completed gate records:

- source revision and dirty-state disposition;
- exact commands or automated checks executed;
- artifact version, hashes, image digests, and publication receipt;
- host/Compose project and owned storage root;
- observed user journey and HTTP/health outcomes;
- backup/rollback evidence before destructive changes;
- remaining external gates without euphemism; and
- confirmation that unrelated workloads remain healthy.

The final report distinguishes implemented, tested in isolation, deployed as
RC, accepted on Linux, accepted on Windows/macOS, and stable-public states.
