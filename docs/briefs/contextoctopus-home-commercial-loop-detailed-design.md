# ContextOctopus Home and commercial loop — detailed design

Status: accepted implementation target; current-state facts remain in `docs/design/`

Date: 2026-10-30

Language: English is authoritative

Related baselines:

- [Website, Console, and Cockpit terminal experience](contextoctopus-website-console-cockpit-design.md)
- [Commercial packaging and private-instance activation](contextoctopus-commercial-packaging-and-entitlements.md)
- [Unified entry and identity experience](contextoctopus-unified-entry-auth-experience.md)
- [Private deployment execution plan](contextoctopus-private-deployment-execution-plan.md)
- [Current instance deployment](../design/50-delivery/instance-deployment.md)

## 1. Product decision

> **2026-11-04 terminology amendment:** the accepted user-facing name for the
> official `Home` surface is **Console**, and the accepted user-facing name for
> an `Instance` is **Cockpit**. `Home` and `Instance` remain internal service and
> protocol terms while their stable APIs migrate. Registration is a transition
> from Website to Console, not a separate surface. The linked terminal design
> is authoritative where older wording below conflicts.

ContextOctopus exposes only four durable product nouns:

1. **Account** — the human identity restored through WorkOS;
2. **Instance** — one privately operated ContextOctopus installation;
3. **Plan** — Free, Personal Pro, or Enterprise;
4. **Component** — Core, Projects, Work, or Expert Teams.

Placement is not a fifth commercial noun. “This computer”, “New cloud server”,
and “Existing server” are three ways to place the same Instance release. The
user never chooses a special local, cloud, Free, or Enterprise binary.

The first public SKU decision is deliberately small:

```text
Start Free
   |
   +-- need deeper personal automation or more personal Instances -> Personal Pro
   |
   +-- need people, policy, fleet, or governance -----------------> Enterprise
```

Components are selectable areas, not separate purchases in the first
commercial release. Core is always present; Projects, Work, and Expert Teams
start enabled and may be hidden later. Plan capabilities change the depth of a
component without making the user's existing data disappear.

## 2. One journey, two authorities

The website, Home, and Cockpit are one perceived product journey but not one
data authority:

```text
Public website
      |
      | one WorkOS sign-in
      v
Official Home ---------------- Account / Instance registry / Plan / billing
      |
      | short, audience-bound handoff
      v
Private Cockpit -------------- members / permissions / Projects / Work / Experts
      |
      | existing local OIDC bridge
      v
Omnigent --------------------- sessions / terminals / files / runtime ACL
```

The official service stores verified identity, Instance registration, coarse
health, selected placement, Plan projection, and billing references. It must
not store Project content, Work items, Expert definitions, Agent conversations,
model keys, local roles, Project grants, device credentials, backups, or
recovery material.

The private Instance remains authoritative for member status, local role,
Project access, browser-session revocation, device authorization, program
credentials, and all work data. WorkOS proves identity; the Instance decides
private access. WorkOS organization roles may administer an Enterprise Account
later, but never replace local Project authorization.

The two deployments never share a production database. The initial official
Home may live in the existing public Panel process, behind an explicit
repository interface and a dedicated persistent store. That is a deployment
choice, not permission to read the private OC database.

## 3. Identity and session model

### 3.1 Current defect

The current callback exchanges a WorkOS authorization code and immediately
asks the one configured private OC App to issue an Account session. An identity
that is not already admitted to that Instance is therefore rejected before it
can have an official Account or install its own Instance. `/app` is consequently
an admission gate for one deployment rather than a multi-user product Home.

### 3.2 Target session chain

One authentication event creates two independently bounded sessions when both
are applicable:

- an **official session**, available to every verified ContextOctopus Account;
- a **private Instance session**, issued only after that Instance admits the
  immutable WorkOS issuer/subject.

They are not two account systems. The official Account is the stable product
identity. A private account row is the local membership and authorization
projection for that Account on one Instance.

The WorkOS callback must:

1. validate state, PKCE, redirect URI, verified email, and provider response;
2. upsert the official Account by `(issuer, subject)` and normalized email;
3. issue a random opaque official session; store only its digest server-side;
4. optionally exchange the verified identity for a private session when a
   target Instance was requested and admitted;
5. return to a validated same-origin route;
6. never turn `identity_not_linked` on one Instance into failure to sign in to
   Home.

WorkOS terminates only at official Home. A Personal Instance never receives a
WorkOS client secret or API key. When the user opens a remote Cockpit, that
Cockpit creates a random state and nonce, then sends the browser to official
Home for the selected Instance. Home verifies the official session and Account
ownership, then signs a 90-second Ed25519 handoff bound to the Account identity,
Instance ID, Instance public-key thumbprint, registered callback origin and
nonce. The private Cockpit holds only the official public key, verifies and
consumes the flow once, and exchanges the identity through its own per-Instance
Panel-to-Account HMAC secret for a local session.

The Cockpit URL is registered through the Instance proof-of-possession claim
and is itself covered by the registration signature. Remote origins require
credential-free HTTPS; loopback may use HTTP. This prevents a valid claim or
handoff from being redirected to a substituted host. Key discovery publishes
public verification material only. Logout clears the private session and
continues through official Home to revoke the official and WorkOS sessions.

Logout revokes the official session, clears every product cookie owned by the
public edge, and redirects through the WorkOS session logout endpoint. Local
Instance session revocation remains available to the Instance Owner.

### 3.3 Invitations and Omnigent

Invitation is retained as identity preauthorization, not as a local password
or reusable invite-code login. An invite records the intended Enterprise
Account, Instance, and local membership. The recipient authenticates through
the same universal entry, reviews the destination, and accepts once.

After private admission, the existing Cockpit OIDC provider continues to derive
an Omnigent session from the local Account principal. Home must never mint an
Omnigent identity directly and must not introduce a second Omnigent login.

## 4. Official Home

### 4.1 Route behavior

`/app` becomes the official Home resolver:

| Account state | Primary result |
| --- | --- |
| anonymous | redirect to universal sign-in, preserving the safe return route |
| no Instance | one setup task with **Choose where to install** |
| one Ready Instance | one dominant **Open Cockpit** action |
| one incomplete Instance | resume the exact installation or claim step |
| several Instances | compact recent-first switcher; no workspace ceremony |
| outstanding invitation | review destination and accept or decline |

The public homepage remains public after sign-in. It uses explicit **Sign in**
or **Open app** actions and never surprises a returning user with an automatic
redirect.

`/cockpit` is the private operational shell for the currently selected
Instance. In the present single-tunnel deployment it resolves to the one
configured Instance; the API contract must already carry `instance_id` so
another tunnel adapter can be added without changing Home.

### 4.2 Home information hierarchy

The default Home shows, in order:

1. the single action that moves the Account forward;
2. the primary Instance and its honest state;
3. the current Plan and only the next relevant paid capability;
4. secondary links for installation, components, billing, and account.

Home does not show Project counts, task data, Agent transcripts, deployment
logs, raw claims, license strings, scopes, or provider internals.

### 4.3 Frontend design direction

**Subject:** the private address book and launch surface for a durable work
brain. **Audience:** an individual Agent user first; an enterprise operator
later. **Single job:** continue to a healthy private Instance or finish the one
step preventing that.

Token direction:

| Role | Token |
| --- | --- |
| canvas | `#f4f7fa` — quiet operational daylight |
| ink | `#0b1117` — primary copy and action |
| graphite | `#5c6974` — explanatory text |
| rule | `#d7dee5` — structural separation |
| signal | `#007b83` — ready, linked, private custody |
| depth | `#4f46a5` — paid depth, used only in Plan context |

Use Red Hat Display for the restrained page thesis, Red Hat Text for product
copy, and Red Hat Mono for version, placement, and status evidence. These are
already shipped by Cockpit and avoid a second font payload.

The layout is an asymmetric custody sheet rather than a generic dashboard card
grid:

```text
+------------------------------------------------------------------+
| ContextOctopus                         Account                 (?) |
+----------------------+-------------------------------------------+
| HOME                 | Continue your private work                 |
|                      |                                             |
| Instance switcher    | +-----------------------------------------+ |
| Plan & billing       | | PRIMARY INSTANCE                        | |
| Account              | | name / placement / status               | |
|                      | | [ Open Cockpit ]                        | |
|                      | +-----------------------------------------+ |
|                      | Official account  ·  Private work stays ↗  |
|                      | Plan / one contextual next capability      |
+----------------------+-------------------------------------------+
```

The signature element is the **custody strip** below the primary Instance. It
states which facts stay official and which work remains private, and points to
the actual Instance address. It is structural information, not an octopus
illustration or decorative telemetry.

Motion is limited to one state transition: Installing → Claim → Ready. Reduced
motion removes it. Keyboard focus, screen-reader status, 320 px width, error
recovery, and high-contrast states are release requirements.

Self-critique: a tile dashboard, dark developer console, gradient pricing
hero, or octopus-arm visualization would be visually familiar but wrong. They
would make the Home feel like infrastructure software and force equal visual
weight onto actions that are not equally important. The custody sheet keeps
the product's distinctive private-data promise while preserving one primary
action.

## 5. Placement and installation

The anonymous placement page may explain all three choices. Authentication is
required only when installation, claim, purchase, invite acceptance, or a
paired Instance is involved.

### 5.1 This computer

Home produces one signed installer action appropriate for the detected OS. The
installer runs doctor first, installs the immutable Personal release into an
owned private root, generates the Instance key locally, and opens the claim URL.
Windows uses the supported WSL2 route until a native lifecycle implementation
meets the same ownership and recovery contract.

### 5.2 New cloud server

The first public path uses provider-hosted checkout. The user signs in to the
provider, chooses region and the recommended size, and pays the provider
directly. ContextOctopus receives no reusable cloud API token. The Marketplace
image or cloud-init bridge prepares the same signed release and ends at the same
claim protocol as the other placements.

### 5.3 Existing server

Home gives a copyable command and a review of required ports and storage. The
doctor detects Docker/Compose versions, CPU, memory, disk, root ownership,
Compose project collisions, ports, and existing workloads without mutation.
ContextOctopus never prunes or restarts unrelated containers and does not take
over an existing reverse proxy without an explicit reviewed step.

### 5.4 One trusted installation offer

Home exposes the three choices through one authenticated, read-only offer
contract. Local and existing-server actions are generated only from
server-owned publication metadata: an immutable installer URL, its lowercase
SHA-256 digest, one Personal release URL/version, and the canonical official
Home origin. The browser never supplies or rewrites these values. New-cloud
uses a configured provider Marketplace URL and never asks for a provider token.

Publication is all-or-nothing. If any trust field is absent or unsafe, every
route remains selectable for explanation but returns `unavailable`, no command
and no outbound URL. This keeps the single user flow visible without turning a
placeholder into an installation claim. All three routes end at the same
Instance-key claim review; placement neither selects a Plan nor changes
Components.

The installer accepts exactly one reviewed local release directory or the
offer's trusted release URL. URL acquisition is size-bounded, verified against
the fixed release workflow identity inside an owner-private ephemeral root,
and removed after the release is staged into the Instance. A release URL is
never treated as authority merely because it came from an authenticated page.

### 5.5 Deployment versus Distribution

Deployment owns the ContextOctopus Instance: release acquisition, install,
first Owner, status, update, rollback, backup, restore, and diagnostics.

Distribution starts only after `Instance Ready`. It connects an external Agent
or MCP host to the already running Instance, manages only its owned bootstrap
files and device credential, and cannot deploy OC App, Cockpit, Storage,
Prefect, Omnigent Server, or a resident Agent.

### 5.6 Personal OC App artifact

The Personal OC App is a separate release artifact rather than the operator
checkout in a container. It runs non-root, has no repository bind mount, and
installs a wheel-only, fully hash-locked dependency closure. Contexture enters
the image only through the canonical source lock and its content-addressed
patched materialization; an arbitrary local `vendor/contexture` tree is never
an image input.

The Personal dependency and source boundary excludes resident Agent,
orchestrator and optional provider SDKs. Web Push remains an operator feature
behind a lazy adapter boundary and reports unavailable when its package is not
installed. The Personal Operations projection describes the user's single
Instance and only the selected product services; it never exposes the
founder's machines or operator topology. These are build-time and runtime
contracts, not merely Compose omissions.

### 5.7 First-run authority and model setup

The installer, not Compose startup and not a release-provided shell hook, owns
first-run. Before any container starts it creates the exact private bind
directories, the Instance identity, three stable long-running service
credentials for Account sessions, identity assertions and Kanboard, plus a
private OpenViking root credential and deterministic account seed. These
values are mode `0600`, absent from user input, receipts, diagnostics and Home.
Verified release image references, runtime UID/GID, Instance ID and key
thumbprint are also installer-owned interpolation values.

The only variable product setup is one **Connect model provider** step. Home
explains that step, but the local installer alone obtains and stores endpoint,
model, key and dimension. The official service never receives the model key.
Placement derives official/private origins, public allowed hosts, cookie
policy and the official handoff public key; container-internal hosts remain
release-owned. The resulting private file configures an OpenAI-compatible
embedding endpoint. Public HTTP, credential-bearing URLs, placeholders and
control characters fail before Compose; local HTTP is allowed only for an
explicit loopback/private endpoint. This is setup, not a new Component or Plan.

The headless equivalent is one owner-only `model-provider.json`, not API-key
flags in shell history. It contains only provider type, endpoint, API key,
embedding model and dimension. Local onboarding fetches the active public
identity-handoff key from the exact official Home HTTPS origin with redirects
and ambient proxies disabled, verifies its Ed25519 fingerprint, and derives
the other configuration fields from placement. For a remote machine, the same
local interaction asks for its public Cockpit HTTPS origin; unattended runs
must supply that value explicitly. Its review result includes the
model endpoint/name/dimension but never either key. The browser form and CLI
must call this same algorithm rather than reimplement origin or key policy.

After image pull, the installer runs five fixed argv operations from reviewed
images: initialize SQL, record the explicit fresh SQL activation, start the
content provider, provision one account bound to the Instance, and establish
its fresh content binding. The OpenViking root credential remains bootstrap
authority; OC App receives only the resulting Instance user key. A retry
rotates that user key from the stable private seed and atomically replaces the
runtime environment, so an unknown create result cannot strand the install.
Only then does the installer start all five services and run release probes.
Once those probes pass, it registers the Instance identity with Home and
returns the one-time claim review URL. A registration outage does not undo a
healthy private install: the result distinguishes `installed` from `paired`
and supplies one structured retry action without a reusable secret. No shell
or release hook executes. A runtime failure brings the Compose project down
without deleting owned data. Update and rollback re-derive signed image inputs
while retaining the provisioned Instance state.

### 5.8 Personal backup maintenance boundary

Backup is a Deployment lifecycle operation, not a Home capability and not a
Distribution concern. For the closed Personal runtime, Deployment verifies the
effective Compose service set is exactly edge, Panel, OC App, Kanboard and
OpenViking. It then stops all five under the Instance maintenance lock and
requires one `exited`/ExitCode-0 observation per service before any recovery
recipe runs. This is the pause-and-drain proof; a UI flag is not evidence.

Capture and decrypted verification continue while the services are stopped.
Every completion path attempts the exact-stack resume through `up --wait`; the
operation is green only after all five are running and healthy. Unknown,
additional or duplicate services, a forced/non-zero exit, malformed Compose
output and an unhealthy resume all fail closed. A failed backup can retain a
redacted attempt receipt, but can never unlock update. Restored bytes remain in
an isolated target until separate business probes and explicit cutover are
implemented.

## 6. Instance claim protocol

Every Instance generates an Ed25519 key pair locally. The private key is mode
`0600`, never leaves the Instance, and is not part of backups unless the owner
recovery contract explicitly includes it. The public key fingerprint is the
stable installation identity.

The protocol is:

1. the installer submits Instance ID, public key, placement, product version,
   and a proof-of-possession signature over a server nonce;
2. Home creates a short-lived, single-use claim and returns a human code plus
   same-origin claim URL;
3. the signed-in user reviews Instance name, placement, version, and key
   fingerprint, then selects **Claim as Owner**;
4. Home binds the Account and Instance atomically and consumes the claim;
5. the Instance exchanges its claim secret and a fresh signature for the
   binding result and its Free activation lease;
6. the private Account module authorizes that WorkOS issuer/subject as the
   first Owner only while the private account authority is empty;
7. retries return the same binding result; another Account cannot steal or
   replace a consumed claim.

The claim URL contains no reusable product session. Codes are hashed at rest,
rate-limited, audience-bound, expire quickly, and are never logged. Unknown or
expired claims do not reveal whether an Instance ID exists.

## 7. Plan, Component, and activation

### 7.1 Versioned catalog

The server owns one versioned catalog. UI copy, API checks, tests, and future
Stripe mapping consume that catalog rather than copying plan facts.

Initial plans:

- `free`: complete personal loop, one primary Instance, single-Agent baseline;
- `personal_pro`: deeper automation, evaluation, scheduling, and published
  limits for personal Instances/machines/Agents;
- `enterprise`: members, fleet, policy, approvals, audit, SSO/SCIM, HA, and
  contracted capacity.

Initial components:

- `core` — required;
- `projects` — on;
- `work` — on;
- `expert_teams` — on.

### 7.2 Component preference

Component choice is a per-Instance interface preference, not an entitlement,
SKU, install/uninstall action, or data lifecycle operation. `core` is always
enabled. Every update carries the last observed `components_revision`; stale
updates fail with `409` and must be reviewed again.

The first Cockpit projection is deliberately small:

- `work` controls Today, Chat, Automation, and Workbench;
- `projects` controls Projects, Notebook, and Architecture;
- `expert_teams` controls Team;
- System and lifecycle surfaces remain in `core`.

Home and Cockpit read the same official projection. A hidden Component removes
navigation only. A direct link remains recoverable and explains that data is
still present, with one action back to Home. The official mutation cannot
delete or rewrite any private Project, Work, Expert Team, or history record.

### 7.3 Mock billing

Mock billing is a replaceable adapter, not a special product path. It is
enabled only by explicit server configuration and is visibly labelled
**Preview billing — no charge**.

The interaction deliberately mirrors hosted checkout:

1. the user requests a paid capability on a named Instance;
2. Home creates an idempotent pending checkout bound to Account, Instance,
   target Plan, catalog version, currency, and displayed amount;
3. a separate confirmation screen shows exactly what will change;
4. **Complete preview purchase** emits a provider-neutral `checkout.completed`
   event;
5. the billing projection consumes the event once, updates Plan state, and
   issues a new activation lease;
6. Home shows Purchased → Activating → Ready and returns to the original action.

The browser never declares payment successful. Duplicate completion, replay,
wrong Account, wrong Instance, stale catalog, and cancelled checkout all fail
closed. A failure simulator covers payment failure, delayed completion,
cancellation, renewal, expiration, and downgrade before Stripe is introduced.

The future Stripe adapter creates Checkout/Portal sessions and translates
verified webhook events into the same provider-neutral event contract. No
private Instance code imports a Stripe SDK.

### 7.4 Activation lease

The official service signs a short-lived lease bound to the Instance public key:

```text
schema_version / issuer / lease_id / key_id
account_or_organization_id / instance_id / public_key_thumbprint
plan_id / catalog_version / capability_grants
issued_at / not_before / expires_at / offline_grace_until
```

The Instance validates signature, issuer, audience, schema, time window, key
binding, and catalog compatibility locally. The last valid lease is cached in
private storage. Free is compiled into the product and requires no lease.

Lease delivery uses the same Instance Ed25519 identity as claim. A refresh
request signs a fresh nonce and timestamp; official Home rejects replay and
returns only the Instance-bound lease plus public verification keys. Deployment
verifies the response before atomically replacing the owner-only cache. OC App
re-verifies that cache independently and never calls official Home on a business
request. `work.scheduling` is the first server-side paid mutation gate; listing,
pausing, deleting, and reading existing schedules remain available for safe
recovery.

The private runtime invokes that Deployment operation from a bounded background
lease loop. It checks a Free Instance at most once per minute so a purchase
becomes usable without a manual command; after a paid lease arrives it renews
the signed heartbeat every five minutes, with bounded retry on network failure.
Home marks a paired Instance offline when no valid machine signal arrives for
five minutes. The official service reuses a valid lease during heartbeats and
issues a replacement only inside its final 24-hour renewal window or after a
signing-key/catalog/Plan change. The loop starts only in
an installer-owned runtime (`OC_PLAN_AUTO_REFRESH=1`) and never handles browser
traffic. Home polls only its own coarse Instance projection while the purchase
sheet is open and renders **Ready** only after the Instance has proved possession,
downloaded the lease, verified it, and caused official activation state to move
from `activating` to `ready`.

Paid checks exist in Application services as well as the UI. Loss or expiry of
a lease never removes data or disables read, export, backup, restore,
diagnostics, update, or Free operations. Paid-only mutations become unavailable
with a precise reason; existing results remain visible. Contracted air-gapped
Enterprise uses the same signed lease in an offline delivery form.

## 8. API surface

The first official surface is intentionally narrow:

```text
GET    /api/home
GET    /api/home/catalog
GET    /api/home/install-options
POST   /api/home/claims/preview
POST   /api/home/claims/accept
GET    /api/home/instances/:id
POST   /api/home/instances/:id/components
POST   /api/instances/registration-challenges # Instance proof, no browser cookie
POST   /api/instances/claims                   # Instance proof, no browser cookie
POST   /api/instances/claims/:id/exchange      # Instance proof, no browser cookie
POST   /api/instances/:id/activation       # Instance-key proof, no browser cookie
POST   /api/home/checkouts
GET    /api/home/checkouts/:id
POST   /api/home/checkouts/:id/complete-preview
POST   /api/home/checkouts/:id/cancel
GET    /api/home/instances/:id/activation
```

Installer and Instance exchange endpoints are separate from browser endpoints,
accept Instance proof rather than browser cookies, and use narrower rate and
body limits. Mutation responses carry stable idempotency receipts.

Home APIs never proxy arbitrary URLs from the registry. The initial adapter
supports the configured private Instance only; future adapters resolve a
reviewed connection descriptor and must prevent SSRF, credential-bearing URLs,
private-address confusion, and cross-tenant tunnel reuse.

## 9. State and failure semantics

Home exposes installation state independently from activation and health:

```text
installation: not_started -> preparing -> waiting_for_claim -> ready
                                      \-> needs_attention
health:       ready <-> offline; ready -> updating -> ready
activation:   free -> purchased -> activating -> ready
                                      \-> needs_attention
```

A healthy Free Instance is **Ready**, never “unlicensed”. Health cannot be
green because payment succeeded, and payment cannot be green because a
container started.

Every error gives one next action. A refresh resumes from persisted state.
Unknown completion never creates a second checkout or claim. Official-service
outage does not stop an already activated private Instance during its bounded
offline window.

## 10. Security and privacy invariants

- verified WorkOS issuer/subject is the Account identity key; email is a
  verified contact and matching aid, not a mutable authorization key;
- official and private session cookies have different names and audiences;
- all return URLs are same-origin allow-listed;
- session, claim, checkout, and pairing tokens are random and stored as digests;
- mutations are CSRF-resistant through SameSite cookies plus same-origin and
  explicit JSON request checks;
- Instance private keys and activation signing keys never share storage;
- activation signing supports key rotation through `key_id` and overlapping
  public verification keys;
- logs and diagnostics contain IDs and state, never raw tokens, private work,
  email message bodies, or model credentials;
- mock billing cannot be enabled accidentally and cannot call a live payment
  provider;
- Free behavior is embedded and cannot be remotely killed;
- the official store has backup, migration, integrity, and restore tests before
  it becomes the source of commercial truth.

## 11. Acceptance journeys

Release claims require executable evidence for all of the following:

1. a new verified Account signs in without prior admission to the founder's
   Instance and reaches Home;
2. the same Account resumes an interrupted placement flow;
3. a claim cannot be stolen, replayed, or accepted after expiry;
4. the claimed Owner enters Cockpit without creating another password;
5. an invited member enters the same Instance but retains local permissions;
6. Cockpit enters Omnigent without another login;
7. preview checkout success activates the selected Instance and retries the
   original paid action;
8. failed/cancelled/delayed/replayed checkout does not activate anything;
9. lease expiry retains Free, read, export, backup, restore, diagnostics, and
   update behavior;
10. all three placements produce the same release identity and claim contract;
11. Distribution connects one external Agent only after Instance Ready;
12. official storage inspection proves it contains no private work payload.

