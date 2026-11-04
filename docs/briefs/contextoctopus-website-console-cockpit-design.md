# ContextOctopus website, Console, and Cockpit — terminal experience design

Status: accepted implementation target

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
| Website | Explain the product and start or resume an account journey | No |
| Official Console | Manage the Account, Cockpits, Plan, Components, deployment, update and support relationship | No |
| Private Cockpit | Perform Projects, Work, Expert Team and Agent work | Yes, on the user's chosen machine |

The surfaces are separate responsibilities, not separate products. Registration
is not a fourth destination. `Start free` and `Sign in` both use the same hosted
identity flow; the first creates an Account when needed and preserves the exact
Console intent. A returning user sees their Account identity on the Website. A
ready Account can continue directly to Cockpit; Console remains the named place
for Account, Plan, deployment and Cockpit management. No user creates a
machine-local password.

Every Personal Free user has an official Account and a Free entitlement before
installing. “Self-hosted” describes where the Cockpit runs and where working
data stays; it never means unregistered or detached from the official service.

## 2. Minimal vocabulary

The interface uses only these durable nouns:

- **Account** — the person or organization recognized by ContextOctopus;
- **Cockpit** — one private working system, wherever it runs;
- **Plan** — Free, Personal Pro, or Enterprise;
- **Component** — Projects, Work, or Expert Teams, with Core always present.

`Instance` remains an internal protocol and storage term. The browser may show
an Instance ID as diagnostic evidence, but actions and headings say Cockpit.
`Home` remains the internal name of the current official service and `/api/home`
contract during migration. It is not a user-facing product noun.

## 3. Route contract

| Route | Owner | Behavior |
| --- | --- | --- |
| `/` | Website | Public product explanation; `Start free`, `Sign in`, Account, Console, or state-aware Cockpit continuation |
| `/console` | Official Console | Universal authenticated entry and Cockpit management |
| `/console?intent=create-cockpit` | Official Console | Resume identity, then show the three placement choices |
| `/console#claim=…` | Official Console | Consume a one-time Cockpit ownership review without putting the code in an HTTP request |
| `/cockpit` | Private Cockpit | Daily private work surface on the selected installation |
| `/app` | Edge migration redirect | Preserve query and fragment, then resolve to `/console`; never render a second product |
| `/start` | Edge migration redirect | Resolve to `/console?intent=create-cockpit`; never render a pre-account deployment chooser |

The first release can serve Website and Console on one origin. The terminal DNS
shape may move the Console to `app.contextoctopus.com` without changing this
journey. Identity cookies remain host-only. A user-operated Cockpit never
receives the official session cookie; it receives a short, audience-bound
identity handoff through the existing claim and local-admission contract.

### 3.1 Surface navigation contract

The normal navigation is a small named map, not an implicit logo-based chain:

```text
public Website ───────> official Console <──────> private Cockpit
       └───────────────────────────────────────> private Cockpit (ready only)
```

- Website always exposes identity in the same header position. Signed out means
  `Sign in` plus `Start free`; signed in means Account identity plus `Console`.
  Its primary action is `Open Cockpit`, `Finish setup`, or `Set up Cockpit`
  according to official state.
- Console's ContextOctopus mark returns to Console home. `Website` and
  `Cockpit` are explicit named links. Its dominant contextual action opens or
  resumes the selected private Cockpit in the same tab.
- Cockpit's ContextOctopus mark returns to Cockpit home. An explicit `Console`
  link opens Account, Plan and Cockpit settings. The dense work shell does not
  use its brand mark as a hidden cross-surface back button.
- Website does not redirect an authenticated visitor away from public content.
  Console does not auto-open a ready Cockpit. Each data-boundary crossing is an
  explicit user action.

The action label communicates the Cockpit condition:

| Account/Cockpit condition | Website action | Console action | Result |
| --- | --- | --- | --- |
| signed out | `Sign in` / `Start free` | hosted identity | return to the exact Console intent |
| signed in, no Cockpit | Account + `Set up Cockpit` | choose location | verified installation journey |
| preparing or waiting for claim | Account + `Finish setup` | `Continue setup` | resume that Cockpit's current step |
| ready | Account + `Open Cockpit` | `Open Cockpit` | enter the private work surface |
| official health signal offline | Account + `Finish setup` | `Try Cockpit` | attempt the private origin; data-loss is not implied |
| needs attention | Account + `Finish setup` | `Review Cockpit` | open the private recovery surface |
| invited member | Cockpit-specific invitation | official identity if needed | return to that Cockpit for membership authorization |

Direct Cockpit bookmarks remain valid. With a valid local session they restore
the requested safe route. With an expired session they perform official
identity renewal and return to that route. A missing local membership remains a
Cockpit denial or invitation flow; Console does not invent project permission.

## 4. User journeys

### 4.1 First personal user

```text
Website -> Start free -> hosted Account flow -> Console -> choose Cockpit location
        -> verified install -> claim as Owner -> open private Cockpit
```

The Console offers exactly three locations after authentication:

1. **This computer** — local Docker Desktop or Docker Engine;
2. **New cloud server** — one-click provider setup; the user owns and pays the provider;
3. **Existing server** — a user-owned Linux server with Docker.

All three install the same signed release, register the same machine identity,
receive the same Free entitlement, and end in the same claim review. Placement
does not select a Plan or Component bundle.

### 4.2 Returning user

`Sign in` ends at `/console`. The Website also reflects the restored Account in
place without duplicating profile settings. With Cockpits, Console first shows `Your Cockpit`,
with one dominant `Open Cockpit` action for the most recent healthy Cockpit and
a compact list of the rest. `Add Cockpit` reuses the same three-way placement
decision. With no Cockpit, placement is the empty-state action.

### 4.3 Upgrade or Component change

The Console owns purchase, billing, entitlement and Component visibility.
Paid capabilities bind to a Cockpit through a signed activation. A private
Cockpit may link to the relevant Console action, but it never collects payment
or edits official entitlement records. Component visibility never deletes
private data.

### 4.4 Daily work

The user may bookmark and open a private Cockpit directly. If its local session
needs renewal, the Cockpit starts the official identity handoff and returns to
the requested safe local route. The Website and Console are not a proxy for
Project, Work, Expert or Agent traffic.

### 4.5 Invited organization member

An invitation belongs to one private Cockpit, not to the generic Console. The
existing organization flow therefore remains:

```text
Cockpit owner authorizes email -> member opens that Cockpit -> official sign-in
  -> Cockpit verifies the invited Account -> local membership becomes active
```

The transitional Website `Accept an invite` action enters the current private
`/cockpit`; a terminal invitation carries the registered Cockpit origin. The
official Account supplies identity, while the target Cockpit remains authority
for membership, roles and project permissions. No legacy password is retained.

## 5. Console information architecture

The initial Console is deliberately shallow:

```text
+----------------------------------------------------------------------------+
| ContextOctopus / Console · Keep the work. Change the agent.                |
| Website   Cockpit                         Account                  Sign out  |
+----------------------------------------------------------------------------+
| MY COCKPITS                                                       |
|                                                                   |
| Keep the work. Change the agent.          Cockpit evidence sheet   |
| [ Open Cockpit -> ] [ Add Cockpit ]      status / place / plan    |
|                                                                   |
+-------------------------------------------------------------------+
| OFFICIAL SERVICE  ->  PRIVATE COCKPIT  (custody strip)             |
+-------------------------------------------------------------------+
| Other Cockpits, when present                                      |
+-------------------------------------------------------------------+
```

No Project counts, task data, transcripts, deployment logs, raw claims, cloud
credentials or license strings appear here. The signature element remains the
custody strip: it makes the commercial relationship and data boundary visible
without adding a new concept or decorative dashboard.

### Empty Console

The only thesis is `Where should your Cockpit run?`. Each option states data
custody, infrastructure ownership and the next action. Unavailable publication
or provider routes remain visible but cannot emit placeholder commands.

### Recovery

Authentication cancellation, expiration and generic failure are distinct but
do not expose provider detail. Console connectivity failure offers one retry.
Installation resumes the exact current step. A failed Cockpit health signal
does not imply that working data has been lost.

## 6. Visual direction

**Subject:** a private address book and launch sheet for durable Agent work.
**Audience:** an individual first, then an organization operator. **Single
job:** open a healthy Cockpit or finish the one step preventing it.

The accepted product-wide foundation is defined in
[ContextOctopus Visual System](../design/30-interfaces/contextoctopus-visual-system.md).
Console uses its shared Canvas, Instrument, Abyss, Steel, Rule, Trace and Pulse
roles while retaining the asymmetric custody sheet rather than a conventional
card dashboard. Red Hat Display carries the thesis, Red Hat Text carries
product copy and Red Hat Mono carries status evidence. Motion is limited to
meaningful install and activation transitions. Keyboard focus, reduced motion,
forced colors and a 320 px viewport remain release gates.

Self-critique: a separate registration portal, pre-login placement wizard,
license-key ceremony, generic analytics dashboard, or octopus illustration all
add ceremony without helping the user open or create a Cockpit. They are
excluded.

## 7. Authority and privacy

The official service stores only:

- verified Account and organization identity;
- Plan, billing and Component entitlement;
- Cockpit identity, placement, registered origin, version and coarse health;
- installation, claim, update and diagnostic receipts;
- invitations and enterprise seat relationships.

It does not store Project, Work, Expert Team or conversation content, model and
connector secrets, local authorization, private backups, or recovery material.
Diagnostics upload is explicit and bounded. A cached signed entitlement keeps
an installed Cockpit useful through a temporary official-service outage.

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
2. point Website actions to Console and make `/start` and `/app` redirects;
3. keep `/api/home` and durable state schemas stable while copy changes to Console and Cockpit;
4. verify anonymous, new Account, returning Account, claim and private handoff flows;
5. publish product artifacts through a ContextOctopus-owned Registry, not a GitHub-branded user journey;
6. run local, new-cloud and existing-server acceptance against real claimed Cockpits;
7. inspect official storage to prove the privacy boundary after the journeys.

No route is declared migrated from static inspection alone. Browser evidence
must cover desktop, mobile, keyboard navigation, hosted identity callback,
claim-fragment removal, logout, return login and direct private-Cockpit renewal.
