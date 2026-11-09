# ContextOctopus product site, Console, and Workspace — terminal experience design

Status: accepted implementation target

> **2026-11-08 amendment:** surfaces, routes and code organization are superseded by [frontend surface consolidation](contextoctopus-frontend-surface-consolidation.md) (official site / client / web, user-deployed server).

Date: 2026-11-04

Language: English is authoritative

Related baselines:

- [Home and commercial loop](contextoctopus-home-commercial-loop-detailed-design.md)
- [Unified identity](contextoctopus-unified-entry-auth-experience.md)
- [Private instance deployment](../design/50-delivery/instance-deployment.md)

## 1. Decision

ContextOctopus is one product with three user-facing surfaces and one account:

| Surface | Single job | Stores working data |
| --- | --- | --- |
| Product site | Explain the product and start or resume an account journey | No |
| Official Console | Manage the Account, Workspaces, Plan, Components, placement, backup, version, migration, and support relationship | No working content by default |
| Private Workspace | Perform Projects, Work, Expert Team and Agent work | Yes, on the user's chosen machine |

The surfaces are separate responsibilities, not separate products. Registration
is not a fourth destination. `Get started` and `Sign in` both use the same hosted
identity flow; the first creates an Account when needed and preserves the exact
Console intent. A returning user sees their Account identity on the product site and
continues through Console. Console is the single safe launch point because it
can renew an expired private Workspace session without asking the user to
understand two login states. No user creates a machine-local password.

Every Personal Free user has an official Account and a Free entitlement before
installing. “Self-hosted” describes where the Workspace runs and where working
data stays; it never means unregistered or detached from the official service.

`Console` is the correct management name: it is the official control plane for
the lifecycle of every installation. `Workspace` is the correct daily-product
name: it is where private work happens. `Cockpit` remains an internal code,
route, and compatibility term during migration, never a second user-facing
surface name.

## 2. Minimal vocabulary

The interface uses only these durable nouns:

- **Account** — the person or organization recognized by ContextOctopus;
- **Workspace** — one private working system, wherever it runs;
- **Plan** — Free, Personal Pro, or Enterprise;
- **Component** — Projects, Work, or Expert Teams, with Core always present.

`Instance` and `Cockpit` remain internal protocol, route, and storage terms. The browser may show
an Instance ID as diagnostic evidence, but actions and headings say Workspace.
`Home` remains the internal name of the current official service and `/api/home`
contract during migration. It is not a user-facing product noun.

## 3. Route contract

| Route | Owner | Behavior |
| --- | --- | --- |
| `/` | Product site | Public product explanation; `Get started`, `Sign in`, Account, and Console continuation |
| `/console` | Official Console | Universal authenticated entry and Workspace management |
| `/api/home/cockpits/:id/open` | Official Console | Verify Workspace ownership, renew a same-origin private session when needed, then redirect to the registered Workspace |
| `/console?intent=create-cockpit` | Official Console | Resume identity, then show the three placement choices |
| `/console#claim=…` | Official Console | Consume a one-time Workspace ownership review without putting the code in an HTTP request |
| `/cockpit` | Private Workspace | Daily private work surface on the selected installation; path retained for compatibility |
| `/app` | Edge migration redirect | Preserve query and fragment, then resolve to `/console`; never render a second product |
| `/start` | Edge migration redirect | Resolve to `/console?intent=create-cockpit`; never render a pre-account deployment chooser |

The first release can serve the product site and Console on one origin. The terminal DNS
shape may move the Console to `app.contextoctopus.com` without changing this
journey. Identity cookies remain host-only. A user-operated Workspace never
receives the official session cookie; it receives a short, audience-bound
identity handoff through the existing claim and local-admission contract.

### 3.1 Surface navigation contract

The normal navigation is a small named map, not an implicit logo-based chain:

```text
public product site ──> official Console ───────> private Workspace
                              ^                         |
                              └─────────────────────────┘
```

- The product site always exposes identity in the same top-right header position. Signed out means
  `Sign in` plus `Get started`; signed in means Account identity plus `Console`.
  Its primary action is `Open Console` or `Set up Workspace`; the product site does not
  guess whether the user intends to work, install, recover, or manage billing.
- Console's ContextOctopus mark returns to Console home. `Open Workspace` is
  the dominant contextual action only when a Workspace is registered; it
  verifies the official Account-to-Workspace mapping and renews a
  missing private session before redirecting in the same tab.
- Workspace's ContextOctopus mark returns to Workspace home. An explicit `Console`
  link opens Account, Plan and Workspace settings. The dense work shell does not
  use its brand mark as a hidden cross-surface back button.
- The product site does not redirect an authenticated visitor away from public content.
  Console does not auto-open a ready Workspace. Each data-boundary crossing is an
  explicit user action.

The action label communicates the Workspace condition:

| Account/Workspace condition | Product-site action | Console action | Result |
| --- | --- | --- | --- |
| signed out | `Sign in` / `Get started` | hosted identity | return to the exact Console intent |
| signed in, no Workspace | Account + `Set up Workspace` | choose location | verified installation journey |
| preparing or waiting for claim | Account + `Open Console` | `Continue setup` | resume that Workspace's current step |
| ready | Account + `Open Console` | `Open Workspace` | renew private session if needed, then enter work |
| official health signal offline | Account + `Open Console` | `Try Workspace` | attempt the private origin; data-loss is not implied |
| needs attention | Account + `Open Console` | `Review Workspace` | open the private recovery surface |
| invited member | Workspace-specific invitation | official identity if needed | return to that Workspace for membership authorization |

Direct Workspace bookmarks remain valid. With a valid local session they restore
the requested safe route. With an expired session they perform official
identity renewal and return to that route. A missing local membership remains a
Workspace denial or invitation flow; Console does not invent project permission.

## 4. User journeys

### 4.1 First personal user

```text
Product site -> Get started -> hosted Account flow -> Console -> choose Workspace location
             -> verified install -> claim as Owner -> open private Workspace
```

The Console offers exactly three locations after authentication:

1. **This computer** — local Docker Desktop or Docker Engine;
2. **New cloud server** — one-click provider setup; the user owns and pays the provider;
3. **Existing server** — a user-owned Linux server with Docker.

All three install the same signed release, register the same machine identity,
receive the same Free entitlement, and end in the same claim review. Placement
does not select a Plan or Component bundle.

### 4.2 Returning user

`Sign in` ends at `/console`. The product site also reflects the restored Account in
place without duplicating profile settings and always says `Open Console`.
With Workspaces, Console first shows the primary Workspace with one dominant
`Open Workspace` action. That action is a server-owned launch bridge, not a naked
link: it verifies ownership, renews a same-origin private session from the
verified official identity, and redirects to the registered Workspace. `Add
another` reuses the same three-way placement decision. With no Workspace,
placement is the empty-state action.

### 4.3 Upgrade or Component change

The Console owns purchase, billing, entitlement and Component visibility.
Paid capabilities bind to a Workspace through a signed activation. A private
Workspace may link to the relevant Console action, but it never collects payment
or edits official entitlement records. Component visibility never deletes
private data.

### 4.4 Daily work

The user may bookmark and open a private Workspace directly. If its local session
needs renewal, the Workspace starts the official identity handoff and returns to
the requested safe local route. The product site and Console are not a proxy for
Project, Work, Expert or Agent traffic.

### 4.5 Invited organization member

An invitation belongs to one private Workspace, not to the generic Console. The
existing organization flow therefore remains:

```text
Workspace owner authorizes email -> member opens that Workspace -> official sign-in
  -> Workspace verifies the invited Account -> local membership becomes active
```

The transitional product-site `Accept an invite` action enters the current private
`/cockpit`; a terminal invitation carries the registered Workspace origin. The
official Account supplies identity, while the target Workspace remains authority
for membership, roles and project permissions. No legacy password is retained.

## 5. Console information architecture

The initial Console is deliberately shallow:

```text
+----------------------------------------------------------------------------+
| ContextOctopus / Console   Keep the work. Change the agent.                |
|                                      Open Workspace  account@example.com  |
+----------------------------------------------------------------------------+
| YOUR PRIVATE WORKSPACE                     WORKSPACE STATUS                 |
| My private brain is ready.                 Ready · healthy                 |
| [ Open Workspace -> ] [ Add another ]      Version                         |
+------------------------+-----------------------+---------------------------+
| LOCATION               | PLAN                  | COMPONENTS                |
| Existing server        | Free                  | 4 enabled                 |
+----------------------------------------------------------------------------+
| PRIVATE BY DESIGN: Console manages lifecycle → Workspace keeps the work    |
+----------------------------------------------------------------------------+
```

No Project counts, task data, transcripts, deployment logs, raw claims, cloud
credentials or license strings appear here. The signature element remains the
custody strip: it makes the commercial relationship and data boundary visible
without adding a new concept or decorative dashboard.

### Empty Console

The only thesis is `Where should your Workspace run?`. Each option states data
custody, infrastructure ownership and the next action. Unavailable publication
or provider routes remain visible but cannot emit placeholder commands.

### Recovery

Authentication cancellation, expiration and generic failure are distinct but
do not expose provider detail. Console connectivity failure offers one retry.
Installation resumes the exact current step. A failed Workspace health signal
does not imply that working data has been lost.

## 6. Visual direction

**Subject:** a private address book and launch sheet for durable Agent work.
**Audience:** an individual first, then an organization operator. **Single
job:** open a healthy Workspace or finish the one step preventing it.

The accepted product-wide foundation is defined in
[ContextOctopus Visual System](../design/30-interfaces/contextoctopus-visual-system.md).
Console uses its shared Canvas, Instrument, Abyss, Steel, Rule, Trace and Pulse
roles. Its hierarchy is one launch decision, one status panel, then lifecycle
facts for placement, Plan, backups, version, migration, and Components. It is
not a generic metric-card dashboard. The exact public
promise `Keep the work. Change the agent.` remains in the Console header, while
the page heading is contextual (`My private brain is ready.`). Red Hat Display
carries the thesis, Red Hat Text carries product copy and Red Hat Mono carries
status evidence. Motion is limited to meaningful install and activation
transitions. Keyboard focus, reduced motion, forced colors and a 320 px
viewport remain release gates.

The three surfaces share a brand grammar, not one interchangeable page
template. Product site and Console use the spacious editorial header; Workspace keeps
the compact density required by daily operations. Its product shell must still
carry the same black brand tile, Trace accent, typography, exact product
promise, Account treatment and named Console return. A white instrument bar
and quiet canvas replace the legacy dark-admin chrome, while the navigation
and business surfaces keep their existing information density. This makes the
surface change legible without making it feel like a different product.

Every authenticated surface uses the same top-right Account control: verified
email as the visible identity, avatar, Help, and Sign out. Cross-surface
navigation is adjacent and text-labelled; identity is never replaced by a
local member ID such as `carter`.

Self-critique: a separate registration portal, pre-login placement wizard,
license-key ceremony, generic analytics dashboard, or octopus illustration all
add ceremony without helping the user open or create a Workspace. They are
excluded.

## 7. Authority and privacy

The official service stores only:

- verified Account and organization identity;
- Plan, billing and Component entitlement;
- Workspace identity, placement, registered origin, version and coarse health;
- installation, claim, update and diagnostic receipts;
- invitations and enterprise seat relationships.

It does not store Project, Work, Expert Team or conversation content, model and
connector secrets, local authorization, private backups, or recovery material
unless the user explicitly enables an official encrypted backup or hosted-data
product. Diagnostics upload is explicit and bounded. A cached signed entitlement keeps
an installed Workspace useful through a temporary official-service outage.

## 8. Industry pattern applied

The selected shape combines the strongest parts of established flows:

- [Tailscale](https://tailscale.com/docs/reference/glossary): Website, central
  Admin Console, and installed device clients have distinct jobs;
- Twingate: Console-generated deployment into user-controlled infrastructure;
- [Docker](https://docs.docker.com/accounts/): one official individual Account
  is recognized across Docker Home and locally running Docker Desktop;
- [Cloudflare](https://developers.cloudflare.com/fundamentals/concepts/accounts-and-zones/):
  identity is visible throughout Dashboard while profile and account settings
  remain in named management areas;
- [Vercel](https://vercel.com/docs/accounts): sign-up and sign-in lead into one
  Account and dashboard; profile settings remain behind the dashboard avatar.

The design explicitly avoids the split-account and manual-license ceremony
seen in older self-managed commercial products. Official Account and local
authorization remain distinct authorities, but the user signs in once.

## 9. Migration and release gates

The migration is vertical and reversible:

1. make `/console` canonical in UI, authentication return, checkout return and claim generation;
2. point product-site actions to Console and make `/start` and `/app` redirects;
3. keep `/api/home` and durable state schemas stable while user-facing copy changes to Console and Workspace;
4. verify anonymous, new Account, returning Account, claim and private handoff flows;
5. publish product artifacts through a ContextOctopus-owned Registry, not a GitHub-branded user journey;
6. run local, new-cloud and existing-server acceptance against real claimed Workspaces;
7. inspect official storage to prove the privacy boundary after the journeys.

No route is declared migrated from static inspection alone. Browser evidence
must cover desktop, mobile, keyboard navigation, hosted identity callback,
claim-fragment removal, logout, return login and direct private-Workspace renewal.
