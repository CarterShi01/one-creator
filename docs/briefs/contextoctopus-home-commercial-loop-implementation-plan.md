# ContextOctopus Home and commercial loop — implementation plan

Status: active

Date: 2026-10-31

Language: English is authoritative

Target design:
[ContextOctopus Home and commercial loop](contextoctopus-home-commercial-loop-detailed-design.md)

Terminal experience amendment:
[Website, Console, and Cockpit](contextoctopus-website-console-cockpit-design.md)

## 0. 2026-11-04 resumed slice

The Goal resumed after product review established that every Free, local or
user-cloud Cockpit still requires the official Account and Console. The current
slice makes `/console` the authenticated management entry, keeps `/cockpit` as
the private work surface, moves all three placement choices behind the official
Account, and retires `/start` and `/app` as user-facing destinations. The
internal `/api/home` protocol and durable schema remain stable in this slice.

## 1. Delivery rule

The work is delivered as reviewable vertical slices. A green unit test or a
static mock is not a stopping condition. Each slice must preserve the current
invitation, private authorization, program/device credentials, session
revocation, and Cockpit-to-Omnigent OIDC behavior.

No slice may label the Personal installer public while
`deployment/personal-runtime.json` remains blocked. The Home may expose an
honest preview or the existing paired Instance, but it must not render an
unavailable installation as Ready.

## 1.1 Implemented evidence

The following boundaries are implemented. Official Home is enabled in
production at `https://oc.enjoyapier.cloud`; this is not yet a claim that a new
user can install the Personal runtime while its four OCI packages remain
private:

- Slice A: separate official/private sessions, durable schema-migrated Home
  state, Account/Instance catalog projection, and preserved private SSO;
- Slice B: `/app` Home, `/cockpit` private shell, existing Instance bridge,
  custody boundary, responsive and accessibility evidence;
- Slice C protocol: local Ed25519 key, proof-of-possession challenge, digest-only
  short claim, Account acceptance, replay-resistant exchange, Deployment
  `pair`/`claim-status`, and fragment-based Home review. A successful applied
  install invokes pairing automatically. Interactive install now opens the
  review, waits with Home's bounded retry interval, refreshes activation,
  provisions the verified private Owner and opens the one WorkOS login. The
  restart-safe `finish-setup` command provides the same flow after a detached
  install or on a headless server without creating a local password;
- Slice C identity handoff: WorkOS now terminates only at official Home for a
  distributed Personal topology. Home issues a 90-second Ed25519 assertion
  bound to Account, Instance key thumbprint, registered callback origin and
  nonce; the private Cockpit keeps only the public verification key and a
  per-Instance local Account assertion secret. The claim signature covers the
  Cockpit URL, and cross-Account, cross-Instance, wrong-origin, tampered-key and
  replay tests fail closed. Invitation, private Account authority and the
  Cockpit-to-Omnigent OIDC bridge remain unchanged;
- Slice D official half: versioned catalog, preview checkout, provider-neutral
  event, Instance-bound signed lease, failure/delay/cancel simulation, and Home
  Purchased → Activating → Ready feedback. The private half now includes proof-of-possession
  lease refresh, a mode-0600 verified cache, active/offline-grace/Free fallback,
  a local Plan projection, and a real `work.scheduling` Application-service
  gate. Installer-owned automatic background refresh and post-checkout readiness
  polling are implemented. A signed five-minute machine heartbeat now drives
  honest Ready/Offline state and reuses leases until their renewal window;
  release publication remains governed by Slice F;
- Slice D production configuration: the explicit no-charge Preview Billing
  adapter is enabled at official Home with an independent Ed25519 activation
  key, guarded rollback and an unchanged Home-state checksum. No payment
  provider or payment method is configured. A live checkout/lease still waits
  for the first production WorkOS Account and claimed Instance;
- Slice E: per-Instance Component projection with optimistic revision, Core
  immutable-on, Home management sheet, filtered desktop/mobile Cockpit
  navigation, and recoverable deep-link explanation. Component visibility is
  independent from Plan and never mutates private data.
- Slice G recovery: official Home now has a checksum-bound,
  mode-0600 backup format, offline verification, session-revoking export, and
  restore only into a new empty state directory. A production backup/verify/
  isolated-restore drill reproduced the exact durable records, left the live
  state checksum unchanged, removed the temporary restore, and retained the
  protected backup plus receipts for audit.
- Slice F entry contract: the empty Home now keeps all three placements in one
  selectable flow and reads one authenticated install-offer API. Unpublished
  state emits neither a command nor an outbound URL. Published state requires
  a server-owned immutable installer URL plus SHA-256, one release
  URL/version and official origin. Local and existing-server share the verified
  apply command and may become Ready independently; recommended cloud remains
  unavailable until its provider Marketplace URL is published. Every path ends
  at the existing proof-of-possession claim. Desktop, mobile, and accessibility
  journeys cover the interaction. The offer remains unavailable until the four
  Personal OCI packages are public and anonymously retrievable by exact digest.
- Slice F OC App artifact: `OC_RUNTIME_PROFILE=personal` now
  selects provider-neutral unavailable adapters before optional modules are
  imported. The resulting OC App object graph contains no resident Agent,
  Omnigent Hands provider, Prefect control/probe, Schedule provider, or Team
  collaborator; public GitHub/MCP/npm Expert discovery remains. A fresh-process
  test proves neither `hermes` nor `prefect` enters `sys.modules`. The Personal
  image is now repo-bind-free, non-root, based on a digest-pinned Python image,
  uses a fully hashed wheel-only dependency lock, and consumes Contexture only
  from the tracked source lock's content-addressed materialization. Its
  product-neutral Operations declaration contains one user-controlled machine
  and only edge, OC App, Kanboard and OpenViking. A clean remote Docker build
  and runtime import probe verified a 60.6 MB image with no Hermes, Prefect,
  Omnigent, SkillOpt or Web Push package; the existing operator profile and
  focused domain regressions remain the compatibility gate.
- Slice F same-instance Cockpit artifact: separate digest-based Panel and edge
  Dockerfiles now build the private API and canonical web release from reviewed
  source. A five-service Personal Compose contains only edge, Panel, OC App,
  Kanboard and OpenViking, exposes one loopback product port, redirects `/app`
  to official Home, and routes `/cockpit`, `/api` and the Distribution-owned
  `/mcp` surface through one non-root edge. Clean remote builds produced a
  62.8 MB Panel and 24.9 MB edge; static UI, custody redirect, CSP and edge
  health passed a real container smoke. The edge now renders its runtime
  redirect into a bounded tmpfs while the rest of the filesystem remains
  read-only. Remote HTTPS remains an independent blocker.
- Slice F first-run authority: the installer now derives verified image
  references and Instance identity before Compose, creates the closed data
  layout, generates local-only runtime and OpenViking bootstrap credentials,
  validates one provider setup and renders a private OpenViking config. It
  executes explicit SQL init/activation, starts OpenViking, provisions one
  Instance account, atomically switches OC App to its least-privilege user key,
  and establishes the content binding before the five-service start. Failure
  preserves data and tears down containers; retry retains identity and rotates
  the Instance user key deterministically. Offline tests cover malformed
  provider input, secret non-disclosure, create/rotate behavior, command order
  and a failed-binding retry. An isolated real Docker acceptance then brought
  all five services healthy, returned 200 from health and Cockpit, returned 303
  from the official-Home redirect, used an offline model fixture with zero paid
  tokens, and cleaned its owned project. The remaining onboarding gap is the
  local browser model-provider form and public first-boot artifact, not the
  backend first-run algorithm. The local onboarding slice reads a mode-0600 model
  file, discovers and fingerprints only Home's public Ed25519 handoff key,
  derives origins/hosts/cookie policy locally, and creates the full ephemeral
  install config without putting a model key on argv or returning it in review
  evidence. `install --model-config --official-home` consumes that path. Local
  interactive setup now adds the thin browser UI over the same validator: a
  random loopback path, same-origin cookie and CSRF, strict CSP, bounded body,
  no request logging/cache/secret echo, and terminal fallback. A real HTTP test
  proves invalid-input redaction, valid one-shot completion and missing-browser
  fallback.
  The install command also accepts the Home offer's trusted `--release-url`,
  acquires and verifies it in an owner-private ephemeral directory, installs
  from that immutable result, and removes the acquisition copy afterward. The
  reviewed `--release-dir` path remains mutually exclusive and intact. Once
  the runtime is healthy, the same command registers its proof-of-possession
  identity with Home and returns the claim URL. A Home outage leaves the
  private installation intact and returns one structured, secret-free retry
  action instead of rolling the Instance back.
- Slice F writer maintenance: Personal backup now validates the exact five
  Compose services, stops all processes, accepts only one exit-code-zero
  observation per service, holds the existing maintenance lock throughout
  capture and decrypted owner verification, and resumes with `up --wait` before
  returning. Failure evidence cannot unlock update. A real Docker 29.6.1 /
  Compose 5.2.0 isolated drill proved paused-and-drained → resumed and cleaned
  its fixed project afterward.
- Slice F release candidate contract: the expected fixed
  `.github/workflows/release.yml@refs/heads/master` Sigstore identity now exists.
  Its manual master-only job runs deployment gates, builds amd64/arm64 OC App,
  Panel, edge and installer images with SBOM and provenance, assembles the exact
  five-image manifest, validates it through the installer-side parser, signs
  `release.json` keylessly, attests the archive and checksum-bound launcher, and
  retains the candidate set for official-host publication. The launcher accepts
  only the workflow's digest-pinned installer package, ignores ambient remote
  Docker selection and gives its read-only container only the Docker socket and
  explicit paths. Real amd64 and emulated arm64 builds and CLI plans passed.
  Workflow run `41790926496` completed the build, image, SBOM, provenance,
  keyless-bundle and candidate assembly stages. Its exact retained publication
  package is served from the immutable official release-host URL and passed
  public byte-identity verification. A separate standard-library OCI guard now
  re-parses that closed package, exchanges only anonymous repository-scoped
  Bearer tokens, and requires all six manifest digests to match. Both release
  CI and the production Home offer publisher run it; a private image fails
  before SSH or Home configuration mutation. The four GHCR packages must still
  be made public before this guard can pass and Home can advertise the offer.
- Slice F official release-host contract: the workflow now also creates and
  attests one deterministic five-file publication package with portable
  checksum sidecars. A standard-library-only forced-command receiver validates
  the closed set, archive identity, byte digests and extraction budget,
  serializes concurrent writers, atomically creates one version directory,
  accepts an identical retry and refuses divergent overwrite. Its dedicated CI
  transport requires a pinned SSH host key and an explicit external-mutation
  input. The first exact Actions artifact was published through the trusted
  bounded transport at `0.1.0-rc.1`; real public HTTPS retrieval matched every
  retained byte, redirect and immutable-header rule. Direct public SSH remains
  intentionally closed and is not part of customer installation.
- Slice F recommended-cloud ingress contract: the provider adapter now reads
  only DigitalOcean's exact link-local public-IPv4 metadata endpoint with
  redirects and proxies disabled, rejects non-global addresses, renders one
  fixed Caddy IP-TLS proxy to the loopback product edge, validates a short-lived
  leaf certificate and active renewal state, and binds a system-CA-verified
  public `/healthz` observation to the same peer certificate fingerprint. This
  is executable preparation/ready evidence, not a Marketplace image or live
  Droplet claim. The portable Compose now remains loopback-only on every
  placement; cloud doctor requires a fresh owner-private prepared receipt and
  executor binds the exact receipt digest before installing. A Compose public
  443, missing/stale receipt, changed doctor observation or receipt on another
  placement fails closed. The dedicated-host first-login algorithm now reuses
  terminal onboarding, install, pairing and `finish-setup`, records private
  phase receipts, survives a pairing failure and makes completed replay a
  no-op; `finish-setup` persists the Instance-owned completion receipt. The
  pinned Marketplace image/systemd/cleanup contract is now an offline-verified
  build candidate. A real snapshot, fresh-Droplet issuance/renewal/reboot and
  Vendor Portal review remain before `personal-ingress` can be removed.
- Slice G public-entry observation: a real Chromium review proved the fallback
  website, desktop/mobile `Start free`, historical `/login`, and direct
  `/cockpit` all converge on the sole hosted WorkOS identity flow without a
  local password surface. The canonical host resolves to the intended origin,
  while Tencent's ICP block intercepts its public path and the origin has no
  canonical certificate yet. Production remained untouched and healthy. The
  exact observations and operator actions are recorded in
  [`contextoctopus-public-entry-review-2026-10-31.md`](../evidence/contextoctopus-public-entry-review-2026-10-31.md).
- Final local acceptance: one uninterrupted 71-step offline gate, 13/13
  browser journeys, current Personal image builds, Deployment lifecycle and
  the complete Storage custody suite passed. The exact executable boundary and
  the two remaining external publication gates are recorded in
  [`contextoctopus-commercial-loop-final-gate-2026-10-31.md`](../evidence/contextoctopus-commercial-loop-final-gate-2026-10-31.md).

## 2. Current-state inventory

### Reusable

- professional public website and an explicit `/app` entry;
- WorkOS AuthKit authorization-code + PKCE integration;
- private Account identity assertion and passwordless local session;
- email invitation/preauthorization, member lifecycle, Project permissions,
  session revocation, device authorization, and program credentials;
- Cockpit OIDC provider for Omnigent;
- three placement plans, doctor, immutable release model, bounded acquisition,
  install/update/rollback, backup/restore contracts, diagnostics, and Agent
  handoff in `deployment/`;
- Distribution as a separate external-Agent connection lifecycle;
- React/PatternFly Cockpit shell and real Playwright release gates.

### Planning-baseline gaps (retained for traceability)

These were the gaps at approval time. The implemented-evidence list above is
the current status and supersedes resolved entries here.

- WorkOS sign-in is coupled to admission on the one configured private
  Instance; arbitrary verified users cannot obtain an official Account;
- `/app` is the private Cockpit, not Home or an Instance resolver;
- no official Account/Instance store, claim protocol, or Instance switcher;
- no versioned Plan/Component catalog or backend capability projection;
- no checkout, billing event, activation signer, lease verifier, or safe
  downgrade behavior;
- placement is a static explanatory page and the Personal release remains
  blocked by the machine-readable runtime gate;
- the public Panel has no dedicated persistent official state volume;
- component selection has several internal meanings and no small product API.

## 3. Slice plan

### Slice A — contracts, storage, and official session

Deliver:

- provider-neutral Account, Instance, Plan, Component, Installation, Claim,
  Checkout, and Activation TypeScript contracts;
- a dedicated official repository interface and durable adapter with atomic
  writes, restrictive permissions, schema validation, migration version, and
  deterministic backup/restore fixture;
- opaque official sessions stored as digests and a separate cookie audience;
- WorkOS callback that always creates/restores the official Account, while
  private Instance admission is optional and independently reported;
- `/api/home`, catalog, logout revocation, body/origin/return-route guards;
- no private business fields in the official schema.

Gates:

- new identity without local admission reaches Home;
- admitted identity still obtains a private session;
- invitation and Omnigent session tests remain green;
- duplicate email/subject, logout, expiry, restart, corrupt state, concurrent
  mutations, and fail-closed persistence tests pass.

### Slice B — Home experience and existing Instance bridge

Deliver:

- `/app` Home application and `/cockpit` private operational shell;
- no-Instance, one-Instance, multiple-Instance, offline, incomplete, and
  invitation states;
- custody strip, primary Instance action, compact switcher, Plan summary, and
  account menu;
- configured existing Instance can be claimed/bootstrap-bound without exposing
  its backend URL or token;
- safe return to the requested Cockpit route after private admission;
- responsive, keyboard, reduced-motion, loading, empty, and error states.

Gates:

- component, query, and route unit tests;
- Playwright desktop/mobile/a11y journeys;
- browser screenshots reviewed at anonymous, empty Home, Ready Home, offline,
  and Cockpit handoff states;
- direct private API remains inaccessible without the local session.

### Slice C — Instance key and claim

Deliver:

- local Ed25519 Instance key generation and restrictive storage;
- proof-of-possession registration, hashed short claim, expiry, rate limits,
  atomic Owner binding, idempotent Instance exchange, and audit receipt;
- Deployment CLI `pair`/`claim-status` primitives plus one restart-safe
  `finish-setup` flow that opens or prints the review URL, waits for acceptance,
  activates the Instance, provisions the private Owner and opens login;
- private Account first-Owner authorization only against an empty authority;
- Home claim review and completion screens.

Gates:

- happy path plus wrong key, wrong code, replay, expired, already claimed,
  second owner, interrupted exchange, rotated session, and concurrent accept;
- raw claim secret absent from state, diagnostics, receipts, and logs;
- local/existing/cloud fixture plans resolve to the same protocol.

### Slice D — catalog, mock checkout, and activation

Deliver:

- one versioned Plan/Component/capability catalog;
- visible preview-billing adapter, pending checkout, idempotent complete/cancel,
  provider-neutral billing events, and deterministic failure simulation;
- Ed25519 activation signing with key IDs and public-key rotation;
- Instance-bound lease verifier, private cache, offline grace, Free fallback,
  and redacted activation status;
- contextual upgrade dialog and Purchased → Activating → Ready feedback;
- at least one real paid Application-service operation is gated server-side and
  retried after preview activation.

Gates:

- success, failure, cancellation, duplicate event, stale catalog, wrong
  Account/Instance, lease tamper, key mismatch, clock boundaries, offline
  grace, expiry, and downgrade;
- browser cannot mutate Plan state directly;
- expiry never blocks Free/read/export/backup/restore/doctor/update;
- Stripe replacement contract documented and tested with recorded neutral
  fixtures, without importing Stripe into private code.

### Slice E — component preference without SKU explosion

Deliver:

- Core immutable-on and Projects/Work/Expert Teams visible-on defaults;
- Account-per-Instance component preferences in official metadata;
- Home and Cockpit navigation consume the same projection;
- disabled component is hidden, not deleted; deep links explain how to re-enable;
- plan capability depth is independent from component visibility.

Gates:

- unknown component, Core disable, stale revision, concurrent update, deep link,
  and downgrade retain data and fail honestly.

### Slice F — self-service Free placement closure

Deliver in the existing Deployment order, without weakening its current gates:

1. repo-less immutable OC App image and locked Contexture dependency;
2. optional unavailable adapters for Prefect/Omnigent/provider depth;
3. same-instance Cockpit edge with local loopback and remote HTTPS profiles;
4. empty owned-storage activation and first Owner claim integration;
5. digest-pinned Kanboard and private OpenViking configuration — runtime
   preparation, least-privilege account provisioning, fixed first-run
   operations, isolated live provider drill, and local onboarding/config
   derivation, loopback browser form, automatic claim registration and the
   restart-safe wrapper that opens and finishes the claim complete;
6. writer maintenance、非空隔离恢复业务探针、显式 cutover 和自动原栈回滚均已完成；
7. multi-architecture release workflow, manifest, installer runtime, bounded
   launcher, signing/attestation, first candidate run and immutable official-
   host publication complete; one-time public package visibility and anonymous
   exact-digest image verification remain;
8. provider Marketplace snapshot and interactive first-login service;
9. identical three-placement install/claim/connect/restart/backup/restore/update
   drills.

The first two deliverables are complete in the immutable OC App artifact. Until
all remaining gates pass, Home displays the exact blocker and a safe action; it
does not claim a new user can finish installation.

### Slice G — deployment and release acceptance

Deliver:

- migration and backup of official Home state before deployment;
- public edge state volume, health, diagnostics, and rollback runbook;
- staging WorkOS + preview billing E2E, then production WorkOS configuration;
- production deploy with database/official-state backups and container health;
- real browser review from website through Home, preview checkout, activation,
  Cockpit, and Omnigent SSO;
- remote `master` commits at every independently green boundary.

## 4. Proposed code ownership

```text
cockpit/contract/home.ts                 neutral browser/server contracts
cockpit/panel/src/home/catalog.ts        versioned Plan/Component facts
cockpit/panel/src/home/domain.ts         state transitions and invariants
cockpit/panel/src/home/repository.ts     official-state port
cockpit/panel/src/home/file-store.ts     first durable adapter
cockpit/panel/src/home/session.ts        official opaque sessions
cockpit/panel/src/home/http.ts           narrow Home routes
cockpit/panel/src/home/activation.ts     signing adapter boundary
cockpit/web-next/src/home/               Home route, state, and views
deployment/pairing.py                    Instance key and claim client
oc_app/modules/plan/                     private lease projection, refresh and gates
```

The first store adapter is acceptable only behind the repository port, with a
single-process writer lock, atomic replacement, fsync, mode checks, checksum,
schema migration, backup, and corruption tests. Before horizontally scaling
the official service, replace it with a transactional database adapter without
changing domain or HTTP contracts.

## 5. Verification matrix

| Layer | Required evidence |
| --- | --- |
| domain | pure transition tests and catalog golden fixture |
| store | migration, restart, corruption, atomic failure, mode, backup/restore |
| HTTP | authentication, authorization, CSRF/origin, body bounds, idempotency |
| identity | new Account, admitted Account, invite, logout, revocation |
| activation | signature, key binding, time, grace, downgrade, key rotation |
| frontend | unit, route, mobile, keyboard, axe, loading/error/empty |
| deployment | three target plans plus clean-host and coexistence drills |
| system | website → login → Home → claim → checkout → Cockpit → Omnigent |
| production | backup, migration, health, smoke, browser review, rollback proof |

No test may be weakened or a fixture rewritten merely to turn a gate green.
Failures from unrelated existing surfaces are recorded separately, while every
new contract must have a focused executable oracle.

## 6. Rollout and rollback

1. ship the official store and dual-session callback behind
   `OC_HOME_ENABLED=0`;
2. migrate the existing founder identity and configured Instance into a
   reviewed bootstrap binding;
3. enable Home for internal Accounts; keep `/cockpit` directly available;
4. enable preview billing only with `OC_BILLING_PROVIDER=preview` and a visible
   non-charge banner;
5. validate production state backup and restore;
6. make `/app` canonical after browser and invitation acceptance gates pass;
7. retain one release rollback while keeping additive official-state schema
   backward readable;
8. remove the feature flag only after the Free self-service release gate is
   executable.

Rollback restores the previous public application release and official state
backup. It never rolls back or deletes private Instance data. A Plan projection
failure falls back to the embedded Free baseline rather than denying private
work.

## 7. Completion definition

This Goal is complete only when:

- the natural-user Free loop is executable without operator intervention;
- preview payment visibly and securely activates one real paid capability;
- invitations, private authorization, device/program credentials, session
  revocation, and Omnigent SSO still pass;
- all three placements install the same signed Personal release or a single
  irreducible external publication blocker is proven after every independent
  software slice is complete;
- public production is deployed, inspected in a real browser, recoverable from
  backup, and the exact green commits are on remote `master`.

