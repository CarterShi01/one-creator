# ContextOctopus local-first Personal product

Status: terminal product and delivery decision

> **2026-11-08 frontend amendment (implemented):** the Panel BFF is removed; OC App `/v1` is the one human API. The client's interface is bundled in the installer and reads only data from the server `/v1`; the server no longer serves Desktop Workspace artifacts. §4–§5 below describe this state. Directory and packaging terminal state: [frontend surface consolidation](../../briefs/contextoctopus-frontend-surface-consolidation.md).

> **2026-11-09 native runtime amendment (implemented on `feat/local-native-runtime`):**
> on a person's own computer the center no longer runs as containers. The desktop
> application ships a bundled runtime (`deployment/native`): one relocatable
> CPython and four supervised loopback processes — OC App (which now also carries
> the Edge responsibility, `oc_app/hosts/service/web.py`), Omnigent Server, Prefect
> Server and the automation worker — persisting to SQLite in one owner-private
> Instance directory. PostgreSQL, Nginx, Kanboard (replaced by the Object DB
> `WorkStore`), Docker and WSL are absent from that placement. Agents connect
> directly to the private `/mcp` over HTTP + OAuth. The containerized release in
> §4 remains the frozen server placement. Plan and handoff:
> [plan](../../briefs/local-native-runtime-plan.md),
> [handoff](../../briefs/local-native-runtime-handoff.md).

Date: 2026-11-08

Authority: this document supersedes the Personal runtime selections in
`contextoctopus-personal-runtime-selection.md` and
`contextoctopus-private-deployment-execution-plan.md` wherever they defer
Omnigent, Prefect, or the automation worker, or make OpenViking part of the
base Personal runtime. It does not weaken the identity, authorization, storage,
backup, or immutable-release contracts in the existing design set.

Related contracts:

- [Instance deployment](instance-deployment.md)
- [Linux center acquisition](linux-center-acquisition.md)
- [Unified desktop design](../../briefs/oc-unified-desktop-design.md)
- [Unified entry and identity](../../briefs/contextoctopus-unified-entry-auth-experience.md)
- [Cockpit to Omnigent seamless identity](../../briefs/cockpit-omnigent-seamless-auth-terminal-design.md)
- [Commercial packaging and activation](../../briefs/contextoctopus-commercial-packaging-and-entitlements.md)

## 1. One product rule

ContextOctopus is a local-first, privately deployed product. A person obtains
one signed OC product from the official website and makes one first-run choice:

1. **Start this OC** — establish the one writable center on this machine; or
2. **Connect to an existing OC** — join the selected center without creating a
   second brain.

The center may run on the person's computer or on a cloud/server machine they
control. Placement changes prerequisites and the network address, not the
product, data model, account, release, or user vocabulary.

The website does not host a customer's Workspace. The complete product
frontend, backend, private data, and runtime engines execute on the selected
private Instance. A cloud placement is still a customer-controlled private
Instance, not a ContextOctopus SaaS data plane.

## 2. Durable user model

The normal user understands only:

- **OC application** — the installed product;
- **OC Account** — the one human identity used throughout the product;
- **this OC** — the center established on this machine; and
- **existing OC** — a center selected by its private HTTPS address.

Edge, OC App, Omnigent, Prefect, Kanboard, PostgreSQL, containers,
service credentials, OIDC clients, image registries, and release manifests are
implementation details. They do not appear as installation choices, separate
products, or additional accounts.

```text
Official website -> download OC -> open OC
                                     |-- Start this OC
                                     `-- Connect to existing OC
```

## 3. Authority planes

### 3.1 Official plane

The operator-maintained official plane may provide only:

- the public product website and handbook;
- immutable Windows, macOS, and Linux acquisition bytes;
- signed release metadata, provenance, and update information;
- the official OCI registry for digest-pinned product images and mirrors;
- universal identity, minimal Account profile, Instance pairing, coarse
  version/health metadata, Plan, billing, and activation state; and
- deliberately submitted, previewed, redacted support diagnostics.

It must not store or proxy Projects, Work, Expert Teams, Memory, prompts,
private files, execution output, Omnigent sessions, Prefect runs, backups,
model/provider credentials, Agent credentials, or recovery material.

The official website and one private Instance may be colocated on the same
physical Linux host for acceptance or owner operation. Colocation does not
merge the planes. They require separate Compose projects, networks, storage
roots, secrets, lifecycle commands, backup sets, and ingress routes. Removing
or restoring one plane must not mutate the other.

### 3.2 Private Instance plane

The private Instance owns:

- the complete Web and Desktop Workspace frontend;
- browser sessions admitted from the one OC Account;
- local roles, Project access, device and Agent authorization;
- all domain data and local content;
- execution sessions, automation state, task state, databases, backups, and
  recovery; and
- the product's start, stop, update, rollback, backup, restore, export, doctor,
  and uninstall behavior.

Once a bounded local browser session is established, a temporary official-plane
outage must not erase private operation. First admission, new pairing, billing
changes, or expired universal identity may still require the official plane.

## 4. Installed product topology

The initial commercial-quality Personal release retains the current open-source
engines while presenting one product lifecycle.

```text
OC Desktop (bundled UI, data via main process) or browser
        |
        | one private HTTPS origin
        v
Edge ----------------------------------------------------- public boundary
  | serves the Web Workspace assets
  | /v1 -> OC App (human API, cookies forwarded)
  | /mcp, /api/setup -> OC App
  ` workbench discovery -> private Omnigent origin
        |
OC App --------------------------------------------------- domain authority
  | /v1 human API: browser session, official identity handoff,
  |   desktop device login, Omnigent OIDC provider, server info
  | Account, Project, Work, Memory, policy, MCP
  |-- local content store
  |-- Kanboard adapter
  |-- Omnigent adapter
  `-- Prefect/automation integration

Private engines:
  Kanboard
  Omnigent Server -> Omnigent PostgreSQL
  Prefect Server  -> Prefect PostgreSQL
  Automation Worker -> OC App / Kanboard / Omnigent / Prefect
```

The center therefore has eight persistent implementation services:

| Service | Product responsibility | Exposure |
| --- | --- | --- |
| Edge | Static product frontend, route allowlist, security headers, one ingress | private HTTPS ingress only |
| OC App | Account and domain authority, `/v1` human API (sessions, identity handoff, device login, Omnigent OIDC), MCP | through Edge only |
| Kanboard | Work persistence adapter | private network only |
| Omnigent Server | execution sessions, terminal, files, Workbench ACL | private routed origin only |
| Omnigent PostgreSQL | Omnigent persistence | private network only |
| Prefect Server | automation orchestration | private network only |
| Prefect PostgreSQL | Prefect persistence | private network only |
| Automation Worker | product-owned flow execution | private network only |

Eight containers do not mean eight products. The installer/controller treats
them as one transactional unit and reports one OC state: installing, ready,
degraded, stopping, stopped, updating, rolling back, or recovery required.

## 5. Edge, Desktop, frontend, and OC App boundaries

### 5.1 Native Desktop

The signed native application owns local first-run and lifecycle behavior:

- start here or connect to an existing OC;
- prerequisite checks and approved release acquisition;
- local start, stop, background, repair, and uninstall controls;
- a connection screen (`/connect`) and the whole Workspace interface, both
  bundled in the signed installer and served from `oc-app://workspace`; and
- a per-device human credential (`app_session`, obtained by loopback + PKCE
  sign-in, sealed in the OS keychain) that only the main process attaches to
  `/v1` data requests.

It loads no remote web content, never exposes the credential to the page, does
not contain a shadow business database, and does not silently establish a
center when a joined center is offline.

### 5.2 Edge

Edge remains independent from OC App. It packages and serves the private
Instance's Web Workspace artifact, proxies `/v1` to OC App with cookies, and
enforces the external route, cache, and browser-security contract (other
`/api/*` paths than `/api/setup` return 404). It contains no domain authority.

The Edge responsibility is durable; the separate Nginx container is not. A
future implementation may embed the responsibility in an owned product host,
but the current release keeps the isolated container.

### 5.3 Frontend views layer

The former Node Panel BFF is removed. UI-shaped projections and screen
compositions run in the frontend itself (`frontend/workspace/src/query/views/`)
and only read and write `/v1`. They may compose data for a screen but must not
invent or persist authoritative Project, Work, Account, or execution policy.
Those decisions remain in OC App or the engine that owns the protected resource.

### 5.4 OC App

OC App owns product domains, local Account adjudication, authorization, MCP,
and adapter contracts, and is the one human API under `/v1`: the `oc_session`
browser cookie, official identity handoff, desktop device login, the Omnigent
OIDC provider, and server info. Cookie-authenticated state changes must carry
an allowed same-host `Origin` or `Sec-Fetch-Site: same-origin`. It does not
serve frontend assets or absorb native-window, cache, or CSP concerns.

## 6. One Account, one perceived login

There is one human OC Account and one perceived login. The official identity
service proves the person; the private Instance maps the immutable issuer and
subject to its local Owner/member role and permissions.

Omnigent must receive the same admitted principal through Authorization Code +
PKCE OIDC. A normal user never sees an Omnigent password, separate login form,
admin account, Kanboard account, Prefect account, or database account.

One Account does not mean copying one raw password or bearer into every
container. Database passwords, OIDC client secrets, signing keys, Kanboard API
credentials, and workload credentials are product-owned machine secrets. The
installer generates, scopes, stores, rotates, and backs them up without asking
the user to understand or reuse them. Compromise or rotation of one service
credential must not become compromise or rotation of the human Account.

Human, device/Agent, and workload identities remain separately revocable while
all human surfaces present the same OC Account.

## 7. Base content and optional vector capability

The base Personal release uses an owned local filesystem content store and
bounded text search. It requires no model endpoint, embedding key, vector
dimension, OpenViking service, or indexing-provider onboarding before first
value.

OpenViking is a future optional paid vector-content capability. Its adapter may
remain behind an explicit provider selection, but base Compose, release images,
first-run configuration, backup, restore, health, and resource checks must not
depend on it.

## 8. Hermes retirement

Hermes is outside the product and release boundary. No Personal source payload,
image, Compose file, startup unit, recovery manifest, official registry path,
or website artifact may require Hermes. Historic Hermes containers, images,
units, and product-owned data are removed from deployment hosts only after an
owned-path inventory and any required rollback backup. Unrelated host services
and user files are never removed by name similarity or broad recursive cleanup.

## 9. Acquisition and update

The customer acquisition path is owned end to end by the official website:

```text
oc.enjoyapier.cloud
  /downloads/...                  native packages
  /install.sh                     Linux center bootstrap
  /server/catalog.json            current Linux acquisition contract
  /releases/personal/<version>/   immutable release bytes
  /v2/                            official OCI registry
```

Customer-facing acquisition never depends on GitHub Releases, GitHub Actions
artifacts, GHCR, a source checkout, a mutable `latest` tag, or a public SSH
port. The build/deployment machine may use the private source repository as a
developer input, but the finished user receives only official, verified bytes.

Heavy builds happen on an owned build/deployment machine. The Beijing release
host accepts a closed publication package through the existing private SSH
bridge/forced-command route. It serves immutable bytes and registry blobs; it
does not need an exposed public port 22 or enough workspace to compile the
product. Release-host preflight retains the approved five-GiB free-space floor.

## 10. Network and placement

- The private Instance exposes one customer-entered HTTPS origin on port 443.
- A technical Workbench origin may be derived and returned by authenticated
  Instance configuration; the user never configures or signs in to it
  separately.
- Internal containers do not publish database, OC App, Kanboard,
  Omnigent, or Prefect ports to the public interface.
- Linux loopback HTTP is allowed only for exact local operation.
- Port 22 is operator maintenance, not a product connection protocol.
- Joining clients communicate with the center; workers do not require a mesh
  or direct links to one another.

## 11. Storage and lifecycle

Official-plane and private-plane storage roots are disjoint even when
colocated. Private Instance backup includes domain data, content, Kanboard,
Omnigent, Prefect, configuration required to interpret them, identity mappings,
and encrypted/otherwise protected machine-secret recovery. It excludes image
layers, caches, official website state, and unrelated host data.

Uninstall removes only recorded product-owned runtime files. Private business
data requires a separate explicit delete decision. Update is an immutable
release transition with preflight, backup evidence, health gates, and safe
rollback. A partially completed install is resumable only when its recorded
inputs are byte-identical and its owned state passes validation.

## 12. Release acceptance

A release is not stable until all of the following pass with real bytes:

1. the official website exposes exact immutable native and Linux acquisition;
2. a clean Linux environment installs the complete center without source code;
3. first Owner claim and the one Account login succeed;
4. Project/Work/local content work without OpenViking or a model key;
5. the same principal enters Omnigent without another credential form;
6. a real Prefect-backed automation completes through the product worker;
7. only the intended private HTTPS surface is reachable;
8. restart, update, rollback, backup, restore, export, doctor, and safe
   uninstall behave as one product;
9. an existing local Session survives a bounded official-plane outage;
10. Windows and macOS join the same center without creating another brain;
11. Hermes and OpenViking base artifacts are absent from release and runtime;
12. a colocated official plane and private center can be stopped, backed up,
    restored, and removed independently; and
13. published native packages carry the required Windows signing and macOS
    signing/notarization evidence. Unsigned bytes remain explicitly labeled RC
    or developer preview.

Reducing the number of open-source services and adding the paid OpenViking
capability follow this baseline; neither may block the first complete journey.
