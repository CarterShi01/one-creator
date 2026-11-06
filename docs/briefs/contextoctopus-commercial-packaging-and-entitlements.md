# ContextOctopus commercial packaging and private-instance activation

Status: proposed product and implementation baseline

Date: 2026-10-30

Language: English is authoritative

Related baselines:

- [Unified entry and identity experience](contextoctopus-unified-entry-auth-experience.md)
- [Private deployment execution plan](contextoctopus-private-deployment-execution-plan.md)
- [Instance deployment](../design/50-delivery/instance-deployment.md)
- [Unified web entry research archive](../research/contextoctopus-unified-web-design.md)

## 1. Decision in one page

ContextOctopus should present only four durable product nouns:

1. **Account** — the person who signs in with Google or verified email;
2. **Instance** — one privately deployed ContextOctopus installation;
3. **Plan** — Free, Personal Pro, or Enterprise;
4. **Component** — Projects, Work, or Expert Teams. Core is always present.

Everything else is implementation language. In particular, customers should
not have to understand licenses, claims, scopes, providers, control planes, or
deployment profiles to begin using the product.

The two commercial axes are deliberately independent:

```text
Plan       = how deeply and at what scale the product can be used
Component  = which parts the user chooses to see and use on an instance
Placement  = where the same private instance runs
```

Placement is not a pricing tier. A Free user may run locally, on a recommended
cloud server they pay for, or on a server they already own. Installation,
updates, backup, restore, health checks, diagnostics, and export are product
basics in every plan.

The first-run experience does not ask the user to configure components. It
installs the recommended starter set—Projects, Work, and Expert Teams—and lets
the user hide an unneeded component later. The user reaches useful work before
being shown customization or an upgrade decision.

There is one release, one data model, and one update channel. A signed
activation lease enables paid depth on a private instance. Free operation is
the safe default when no lease exists. Expiration never blocks a person's
private data, backup, restore, export, or access to Free capabilities.

The public website, official signed-in Home, and private Cockpit form one
journey but have different authority:

```text
Website -> sign in / choose placement / compare plans
Home    -> account / instances / plan / billing / installation
Cockpit -> Projects / Work / Expert Teams / private operational data
```

The official service stores identity, instance registration, plan, and billing
metadata. The private instance stores the actual work. Managed hosting can be
added later by changing who operates an Instance, not by creating another
product or data model.

## 2. Non-negotiable product boundaries

### 2.1 Removing passwords must not remove account capabilities

The legacy local password mechanism is retired. The following capabilities are
not legacy authentication and must remain:

- email preauthorization and invitations;
- member status, suspension, and reactivation;
- local roles and Project access;
- browser-session listing and revocation;
- device authorization and machine/program credentials;
- one perceived sign-in across Cockpit and Omnigent;
- first-Owner claim and a separately protected emergency recovery path;
- audit evidence for identity, membership, and authorization changes.

An invitation contains no password or login session. It preauthorizes an email
or immutable identity and asks the recipient to complete the same universal
WorkOS login. WorkOS proves identity; the private Account authority decides
membership and permissions.

Cockpit and Omnigent do not share a password or cookie. They establish their
own host-only sessions from the same admitted principal. The existing
Cockpit-to-Omnigent OIDC handoff remains part of the product contract. A user
experiences one login, while each system continues to authorize its own data.

### 2.2 Operations are not a paywall

These capabilities are included in every plan and placement:

- install and claim;
- update and safe rollback;
- backup, restore, and export;
- health checks and guided diagnostics;
- release signature and provenance verification;
- an understandable recovery procedure;
- local-only use after an already issued session has been established.

Charging for safe operation would punish self-hosting and weaken the main
privacy promise. Paid value must come from product depth, scale, coordination,
governance, and support.

### 2.3 No private work in the official service

The official service may store:

- WorkOS user, organization, and membership identifiers;
- Account profile and verified contact metadata;
- Instance identifier, public key, placement, version, and coarse health;
- plan, billing customer/subscription, and activation state;
- invitation and pairing metadata;
- support consent and deliberately submitted diagnostics.

It must not store:

- Projects, Work, Expert Teams, prompts, source material, or conversations;
- model/provider credentials or agent credentials;
- private files, execution output, backups, or recovery keys;
- detailed telemetry from private work.

Diagnostics are opt-in, visibly previewed, redacted on the instance, and bound
to a support case. “Coarse health” means version, last contact, and named
subsystem status—not business content, titles, paths, or prompt text.

## 3. Packaging

### 3.1 Plans describe depth and scale

| Capability | Free | Personal Pro | Enterprise |
| --- | --- | --- | --- |
| Intended customer | One person learning or doing private work | One power user with deeper automation and more resources | A company coordinating people, agents, and infrastructure |
| Private deployment | Local, recommended cloud, or existing server | Same three placements | Same release on customer infrastructure; managed option may follow |
| Human members | One Owner | One Owner; collaboration is not the reason to upgrade | Organization members and guests |
| Instances/resources | One primary Instance and single-agent baseline | Multiple personal Instances, machines, and agents within published limits | Fleet, capacity, and environments by contract |
| Projects | Personal project context | Advanced history, templates, cross-instance movement, and higher limits | Shared ownership, policy, retention, and organization controls |
| Work | Manual and single-agent execution | Advanced automation, scheduling, evaluation, and orchestration | Approvals, policy, managed orchestration, audit, and scale |
| Expert Teams | Use, create, import, and edit baseline Expert Teams | Automated generation, evaluation, refinement, and richer libraries | Shared catalog, review, provenance policy, publishing, and governance |
| Identity | Google/email; one local Owner | Same | Invitations, organization membership, SSO/SCIM, MFA policy, and RBAC |
| Operations | Full lifecycle basics | Same basics plus priority assistance if offered | Same basics plus support SLA, HA, fleet operations, and compliance options |

Exact numerical limits and prices are commercial configuration, not hard-coded
domain facts. They must be published in one server-side plan catalog and copied
nowhere else by hand.

Free must be genuinely useful. It includes the complete personal loop:
capture a Project, turn it into Work, use an Expert Team, connect one agent, and
retain the resulting context. Personal Pro sells leverage, not the ability to
recover one's own data. Enterprise sells collaboration and governance, not a
different product fork.

### 3.2 Components describe what is visible

The initial public component catalog is intentionally closed:

| Component | User promise | Default |
| --- | --- | --- |
| Core | Identity, private storage, agent connection, lifecycle, and product shell | Required |
| Projects | Durable intent, context, decisions, and resources | On |
| Work | Action, execution, review, and delivery | On |
| Expert Teams | Reusable roles and skills grounded in source material and experience | On |

Do not introduce Automation, Runtime, Fleet, Knowledge, or Connectors as new
top-level commercial components in the first release. They are capabilities
inside the four components above. A new component is justified only when a
customer can independently understand, enable, disable, buy, and operate it.

The UI uses **Expert Teams**. Existing internal Team and ExpertCompose module
names may remain implementation details. Plan gates may vary the depth of a
component, but the component does not disappear merely because a subscription
changes.

### 3.3 Avoid a SKU explosion

The first commercial release sells plans, not each component separately.
Components are selectable for product focus, not three separate purchases.
This yields one simple decision:

> Start Free. Upgrade when you need deeper personal automation or
> organization-wide coordination.

Add-on pricing is deferred until usage evidence proves that a separately
operated resource has independent value and cost. If add-ons are introduced,
they extend an existing Plan; they do not create a second component catalog.

## 4. The complete user journey

### 4.1 Visitor and first value

1. The homepage explains that work stays in the user's private Instance.
2. **Get started** shows three placements: This computer, New cloud server, or
   Existing server. It does not ask the user to choose a Plan or components.
3. When the user starts an installation, the same WorkOS Google/email flow
   creates or restores the Account.
4. The official Home shows one installation task with one primary action.
5. The installer creates an Instance key, then opens a short one-time claim.
6. The signed-in person confirms **Claim as Owner**. No local password is
   created.
7. Health checks finish and the single action changes to **Open Cockpit**.
8. Cockpit opens on Today with the starter components enabled and one guided
   task: create a Project, connect an agent, or build an Expert Team.

The placement page can be read anonymously. Authentication occurs only when an
installation, claim, invite acceptance, purchase, or paired Instance requires
an Account.

### 4.2 Returning user

1. **Sign in** restores the official session.
2. With one healthy Instance, the user continues directly to Cockpit.
3. With no Instance, Home resumes the unfinished installation.
4. With several Instances, Home shows a compact switcher ordered by recent use.
5. Cockpit restores the requested safe route; otherwise it opens Today.

The public homepage remains public even for a signed-in user. It never performs
a surprising automatic redirect. **Sign in** and **Open Cockpit** are explicit.

### 4.3 Contextual upgrade

The product does not interrupt first value with a pricing modal. An upgrade is
offered at the moment the user asks for a paid capability:

1. The user selects a visible advanced action, such as evaluating a generated
   Expert Team or adding a second personal Instance.
2. The action explains the result in one sentence, labels the required Plan,
   and offers **Upgrade** plus **Not now**.
3. Upgrade opens hosted checkout with Account and target Instance already
   bound. The user does not copy a license key.
4. The billing webhook updates the official Plan and issues a signed activation
   lease to the Instance.
5. Home and Cockpit show a single progress sequence:
   **Purchased → Activating → Ready**.
6. Cockpit retries the original action or returns to its exact screen.

The pricing page remains available for deliberate comparison. Contextual
upgrade is a shortcut, not the only way to buy.

### 4.4 Enterprise journey

Enterprise does not start with a giant configuration form:

1. An evaluator sees the same private-data boundary and requests a technical
   review or trial.
2. ContextOctopus creates an Organization around the evaluator's existing
   Account; it does not create another login.
3. The organization binds one or more customer-operated Instances.
4. An administrator configures SSO/SCIM if needed, then sends invitations.
5. Invitees authenticate through the universal entry, review the Organization
   and Instance they are joining, and accept once.
6. The private Instance maps the immutable WorkOS subject to a local member;
   local roles and Project policies remain authoritative for private data.
7. The administrator progressively enables fleet, policy, approvals, audit,
   HA, or support integrations instead of facing them before first use.

Organization is an Enterprise-only concept. Personal users should not see an
empty “workspace” or “organization” selector.

### 4.5 Billing and cancellation

Home exposes **Plan & billing**. Stripe's hosted customer portal handles payment
methods, invoices, plan changes, and cancellation. ContextOctopus consumes
signed webhooks and owns the resulting product access state; the browser never
declares a purchase successful by itself.

When paid access ends:

- Free capabilities continue;
- private data remains readable and exportable;
- backup, restore, diagnostics, and updates continue;
- new paid-only operations are blocked with a precise explanation;
- existing paid-only configuration remains visible and can be simplified;
- no data is deleted automatically.

For actions whose output cannot be represented safely in Free, the feature
becomes read-only. There is a visible grace period for temporary billing or
network failures.

## 5. Official service and private Instance

### 5.1 Authority split

| Decision or fact | Authority |
| --- | --- |
| Human authentication, verified contacts, social/enterprise identity | WorkOS |
| Account-to-Instance pairing and commercial Plan | Official service |
| Checkout, invoices, and payment state | Stripe, projected into official service |
| Signed activation lease | Official service |
| Member status, local role, Project access, sessions, and device credentials | Private Instance Account module |
| Projects, Work, Expert Teams, and agent execution | Private Instance owner modules |
| Omnigent sessions, terminals, files, and its resource ACL | Omnigent |

WorkOS roles are useful for Enterprise Organization administration, but they do
not replace private-domain authorization. Start with a single organization
role model; add multiple additive roles only after real overlapping permission
sets appear.

### 5.2 One repository, two deployment responsibilities

Keep implementation in one-creator while product behavior is still changing.
The repository produces two separately deployed responsibilities:

- the official service: public website, signed-in Home, identity callback,
  Instance registry, Plan/billing projection, and activation signing;
- the private Instance: Cockpit, OC App, private stores, and optional external
  runtimes.

They never share a production database. A future service extraction is an
operational decision behind stable HTTP and signing contracts; it is not a
prerequisite for closing the user loop. ExpertCompose remains independently
deployable and may be consumed by the Expert Teams component without becoming
the product shell or official Account authority.

### 5.3 Activation lease

“Entitlement” is an internal term. The UI says Plan, included capability, or
activation. A private Instance periodically obtains a short-lived, signed
lease containing only:

```text
schema_version
issuer
account_or_organization_id
instance_id
instance_public_key_thumbprint
plan_id
capability_grants[]
issued_at / not_before / expires_at / offline_grace_until
key_id / lease_id
```

Rules:

- bind a lease to the Instance public key; copying a file does not activate a
  different Instance;
- verify signature, issuer, schema, audience, time window, and key binding
  locally;
- cache the last valid lease for a documented offline grace period;
- make Core/Free behavior an embedded baseline, never a remote kill switch;
- gate paid operations in Application services as well as UI presentation;
- keep the plan catalog and capability-to-plan mapping versioned and tested;
- record activation decisions without business payloads;
- support a signed offline lease for contracted air-gapped Enterprise use.

Do not expose a reusable activation key in normal onboarding. The official
Home pairs an Account and Instance, and the Instance exchanges its signed claim
for a lease. Manual files are reserved for air-gapped administration.

### 5.4 Instance states

Home needs only these visible states:

```text
Not installed -> Installing -> Ready
                         |-> Needs attention
Ready -> Updating -> Ready
Ready -> Offline
```

Plan activation has a separate, temporary progress label:

```text
Free -> Purchased -> Activating -> Ready (Pro/Enterprise)
                              |-> Needs attention
```

Do not combine health, billing, and component selection into one ambiguous
badge. A healthy Free Instance is **Ready**, not “limited” or “unlicensed.”

## 6. Industry evidence and adopted lessons

These comparisons are implementation evidence, not templates to copy.

### n8n

[n8n's deployment guide](https://docs.n8n.io/choose-how-to-use-n8n/) separates
where software runs from which plan it uses. Its self-hosted installations run
the same underlying product and a license enables paid features. The
[edition comparison](https://docs.n8n.io/deploy/host-n8n/community-edition-features/)
shows a useful free self-hosted edition and paid security, scale, and
governance. Its
[cloud-provider guides](https://docs.n8n.io/deploy/host-n8n/install-options/use-a-cloud-provider/)
validate explicit self-hosting paths rather than pretending self-hosting has no
operational work.

Adopt: placement and plan are separate; one product is activated in place; a
useful self-hosted Free tier is credible. Improve: ContextOctopus provides the
same lifecycle basics in Free and avoids email/license-key copy-paste during
ordinary activation.

### GitLab Self-Managed

[GitLab Self-Managed starts with Free features](https://docs.gitlab.com/administration/license/)
and activates paid features on an installed instance. Its
[subscription flow](https://docs.gitlab.com/subscriptions/manage_subscription/)
separates the customer portal purchase from instance activation and accounts
for seats and dates.

Adopt: a customer-operated installation can have a cloud commercial
relationship without moving repository data to the vendor. Improve: bind the
activation automatically to a claimed Instance and fail back to useful Free
operation rather than making ordinary users handle codes.

### Tailscale

[Tailscale's control/data-plane model](https://tailscale.com/docs/concepts/control-data-planes)
keeps identity, policy, and coordination separate from device-to-device data.

Adopt: the official ContextOctopus service coordinates identity, Instance
registration, and Plan state, while private work remains on the Instance. An
official-service outage must not erase local operation or route private work
through the vendor.

### Portainer

[Portainer applies licenses to an installation](https://docs.portainer.io/admin/licenses)
and defines a managed
[node as a server, VM, device, or other container host](https://docs.portainer.io/faqs/licensing/what-is-a-node-for-licensing-purposes).

Adopt: Enterprise scale can be measured using understandable operated
resources. Avoid for Personal: node accounting is too infrastructure-centric
for an individual, so Personal Pro should be sold as a simple plan with clear
limits rather than a node calculator.

### WorkOS and Stripe

[WorkOS RBAC guidance](https://workos.com/docs/rbac/integration) associates
roles with organization memberships and recommends starting with one role for
simplicity. [Stripe Entitlements](https://docs.stripe.com/billing/entitlements)
separates billing events from feature access, while the
[Stripe customer portal](https://docs.stripe.com/customer-management) provides
a conventional self-service location for subscriptions, payment methods, and
invoices.

Adopt: one login grows into Organization membership; billing is projected into
a product-owned activation decision; payment administration uses a proven
hosted portal rather than a custom financial UI.

## 7. Current-state audit

As of this brief, the product has strong pieces but no complete natural-user
commercial loop.

### What exists

- `/` is a professional public website and `/app` is the Cockpit entry;
- WorkOS-backed Google/email admission is implemented for preauthorized users;
- the local password, password reset, activation-code, and password-bootstrap
  mechanisms are being removed;
- email invitation/preauthorization, Account status, roles, Project access,
  session revocation, device authorization, and machine credentials remain;
- Cockpit can derive an Omnigent OIDC session from the admitted principal;
- the placement page truthfully presents local, new-cloud, and existing-server
  paths;
- Deployment has plan/doctor/lifecycle contracts and Docker is the right base
  for repeatable installation;
- the homepage explains Personal versus Organization at a marketing level.

### What is missing

- the public Personal release is still marked private preview and cannot be
  installed end to end by an arbitrary new user;
- `/app` currently enters a deployed private Cockpit, not a multi-user official
  Home with an Instance registry;
- no self-service Account-to-Instance pairing and post-install claim loop is
  public;
- no Plan catalog, purchase flow, Stripe projection, activation signer, lease
  verifier, or server-side capability gates exist;
- no Organization provisioning, enterprise trial, SSO/SCIM lifecycle, or
  commercial seat/resource administration exists;
- pricing copy has no executable checkout or activation consequence;
- component selection exists in several internal technical meanings, but not
  as the small product catalog defined by this brief.

Therefore the honest answer is:

| Journey | Current result |
| --- | --- |
| Invited evaluator signs in and uses the existing deployed Cockpit | Mostly complete after the passwordless cutover |
| New person installs and uses Free without operator help | Not complete |
| Personal customer pays and sees a capability activate | Not implemented |
| Enterprise customer provisions an organization and invites a team | Not implemented end to end |

Do not relabel the current private-preview path as self-service Free until the
release, claim, and recovery gates pass.

## 8. Implementation plan

Each slice must be independently deployable, tested, and reversible. Do not
start by redesigning repositories or extracting microservices.

### Slice 0 — finish the identity cutover without capability loss

- migrate production away from all local password tables and routes;
- keep email invitation/preauthorization, member status, roles, Project access,
  session revocation, devices, program credentials, and first-Owner bootstrap;
- retain and regression-test the Cockpit-to-Omnigent identity handoff;
- back up before destructive migration; verify retained account/identity counts
  and revoked pre-cutover sessions;
- update handbook and deployment output so no flow mentions a generated
  password, reset secret, bootstrap link, or legacy login page.

Acceptance:

- Google/email admission succeeds for two independent identities;
- invited identity admission succeeds and an uninvited identity fails closed;
- suspended identity and revoked session fail closed;
- the same admitted principal enters Omnigent without another credential form;
- old login/reset/bootstrap endpoints are absent;
- retained permissions, device credentials, and Project filtering still pass.

### Slice 1 — close the self-service Free loop

- publish one signed Personal Docker release with the starter components;
- add official Home routes for Account, one installation task, and Instances;
- implement Instance key generation, short pairing code, signed claim, Owner
  mapping, coarse heartbeat, and **Open Cockpit**;
- connect all three placements to the same install/claim contract;
- make update, rollback, backup, restore, doctor, and export executable from
  both CLI and Cockpit;
- guide the first Project → Work → Expert Team → agent connection outcome.

Acceptance: a new user with no operator help can sign in, choose any supported
placement, install, claim, pass health checks, open Cockpit, perform the starter
loop, back up, restore, update, and remove the Instance.

### Slice 2 — add the internal Plan and component model

- create the versioned server-side Plan catalog: Free, Personal Pro,
  Enterprise;
- create the closed component catalog: Core, Projects, Work, Expert Teams;
- map concrete Application operations to required capability grants;
- implement local signed-lease verification, caching, offline grace, and audit;
- add contextual paid-feature previews and component visibility preferences;
- keep Free as the embedded no-lease baseline.

Acceptance: tests enumerate every protected operation; direct HTTP/MCP calls
cannot bypass a gate; disabling a component hides its navigation but does not
delete data; lease loss preserves Free, read, backup, restore, export, and
update behavior.

### Slice 3 — close Personal Pro purchase and activation

- create Stripe products/prices from the authoritative Plan catalog;
- add checkout sessions, signed webhook ingestion with idempotency, and the
  hosted customer portal;
- project subscription state into Plan state and issue a key-bound lease;
- surface Purchased → Activating → Ready and actionable recovery;
- implement cancellation, billing failure, grace, renewal, and refund policy;
- add minimal conversion events containing no private work data.

Acceptance: test-clock purchase, renewal, payment failure, cancellation,
webhook replay/out-of-order delivery, offline grace, and recovery all converge
to the expected local gate state without deleting or uploading private data.

### Slice 4 — Enterprise organization and governance

- add WorkOS Organization and membership projection;
- retain email invitations and add SSO/SCIM when contracted;
- bind organization Plan and Instance fleet without replacing local Account
  authorization;
- add single-role RBAC first, audit, policy, approvals, fleet health, HA, and
  support consent in evidence-led increments;
- add offline signed leases and administrative recovery for air-gapped use.

Acceptance: invitation, removal, suspension, role change, SSO/SCIM deprovision,
seat/resource limits, lease renewal, audit, and Omnigent session revocation are
tested across official and private boundaries.

### Slice 5 — managed placement only after customer-operated stability

- deploy the same signed Instance release into a vendor-operated account;
- set placement to managed and automate infrastructure lifecycle;
- keep the same export, backup, data model, lease, and Cockpit contracts;
- make migration from managed to customer-operated and back an explicit,
  tested operation.

Managed hosting is operational convenience, not a fourth Plan or a second
product.

## 9. UX rules and acceptance metrics

### Rules

- at most one primary action per setup screen;
- no Plan or component chooser before the user chooses a placement;
- no license-key copy/paste in ordinary online use;
- no “workspace” or Organization UI for a Personal Account;
- no second Omnigent login form;
- no upgrade modal during the first successful starter loop;
- every locked action says what it does, which Plan includes it, and how to
  leave without buying;
- after purchase, return to the exact original action;
- never call a healthy Free Instance unlicensed, limited, or unhealthy;
- never hide private data merely because billing or the official service is
  unavailable.

### Product measurements

Collect only official-service journey events:

- homepage → Get started;
- placement selected;
- sign-in completed;
- installer started / Instance claimed / Instance Ready;
- Open Cockpit handoff completed;
- first starter-loop completion reported as a coarse boolean with consent;
- paid preview shown / checkout started / activation Ready;
- installation or activation failure category.

Do not collect Project names, work text, Expert Team content, file paths,
prompts, model output, or credentials. The primary early metric is the share of
new Accounts that reach **Instance Ready** without operator help; paid
conversion is meaningless until that loop is reliable.

## 10. Explicitly rejected shapes

- Three separate Free/Pro/Enterprise codebases or data formats.
- A different installer for local, recommended cloud, and existing server.
- An official cloud copy of Projects, Work, or Expert Teams for licensing.
- A website account plus an unrelated private-instance password.
- Removing invitations, roles, session revocation, or Omnigent SSO merely
  because password login is removed.
- Charging for backups, updates, restore, diagnostics, export, or basic
  installation.
- Selling Projects, Work, and Expert Teams as three purchases in the first
  commercial release.
- Asking a new user to choose components, resource counts, and governance
  options before first value.
- Treating a payment webhook, front-end flag, hidden navigation item, or WorkOS
  role as sufficient authorization for a private paid operation.
- Extracting microservices before the official/private contracts and real load
  require it.

## 11. Product release gates

The Free label may become public only when Slice 1 is executable. Personal Pro
may be sold only when Slice 2 and Slice 3 failure paths pass. Enterprise may be
sold as a standard product only when Slice 4 identity removal and authorization
tests pass; before that it must be an accurately labeled design partnership.

Every release must prove all four statements:

1. the user's private work stayed on the private Instance;
2. the Account could still invite, revoke, authorize, and recover without a
   local password;
3. the Instance remained operable at its safe Free baseline during official
   service or billing failure;
4. Plan and component changes never deleted or silently reinterpreted data.
