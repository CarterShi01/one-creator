---
doc: research
title: "ContextOctopus Unified Web Entry"
last_reconciled: "2026-11-06"
---

# ContextOctopus Unified Web Entry

> ⚠️ **历史调研档**：本文冻结统一 Web 入口的实施基线；现行产品与部署合同以 design、runbook 和代码为准。

Status: approved implementation baseline
Language: English is authoritative
Product: ContextOctopus
Code owner: one-creator
Temporary public origin: `https://oc.enjoyapier.cloud`
Canonical public origin: `https://contextoctopus.com` after its filing gate clears

## 1. Decision in one page

ContextOctopus has one product entrance and two deliberately different web
surfaces:

- the **public website** explains the product, earns trust, and lets a visitor
  choose whether to start;
- the **Cockpit** identifies the user, restores durable work, and remains the
  control room for Projects, Work, and Expert Teams.

They share a product name, origin, navigation contract, and transition into the
application. They do not need to share a JavaScript bundle, release cadence, or
runtime process.

The first unified route contract is:

| Route | Owner | Purpose |
| --- | --- | --- |
| `/` | Website | Public English homepage |
| `/privacy.html` | Website | Public privacy notice |
| `/app` | Cockpit | Stable desktop application and sign-in entry |
| `/?v=...` | Cockpit | Existing desktop deep links; preserved unchanged |
| `/m` and `/m/...` | Cockpit | Existing installable mobile application |
| `/setup` | Cockpit/MCP edge | Existing agent and machine connection flow |
| `/handbook/...` | Cockpit | Existing signed-in product handbook |
| `/api/...` | Cockpit Panel | Existing same-origin application API |
| `/contextoctopus/...` | Website | Temporary static asset namespace and transition alias |

The public root is always the website. The Cockpit default surface is always
`/app`, never `/`. Existing non-default Cockpit surfaces keep their query-based
deep links so the migration does not invalidate bookmarks, notifications, or
provider returns.

This is a product integration, not a repository merger. The website remains in
`website/`; Cockpit remains in `cockpit/web-next/`; Nginx composes them at the
public boundary. The thin route contract is the only new coupling.

## 2. Why this is the right product shape

"One entrance" means that a person needs to remember one brand and one domain.
It does not mean that an anonymous marketing page and an authenticated control
room should become one large frontend application.

The two surfaces have incompatible operating needs:

| Concern | Website | Cockpit |
| --- | --- | --- |
| Audience | Anonymous prospects, evaluators, returning users | Identified operators |
| Primary question | "Is this for me?" | "What needs me now?" |
| Content lifetime | Stable, indexable, shareable | Live, private, principal-scoped |
| Caching | Immutable assets and no-cache HTML | No-store shell, live API state |
| Failure mode | Product explanation remains available | Preserve location and show recovery |
| Release risk | Low, static | High, authenticated operational surface |

Keeping those boundaries explicit makes the combined product simpler. A
marketing change cannot silently break authentication, and a Cockpit release
does not invalidate the public page.

## 3. Comparable-product research

The reference products converge on one user-facing entry while retaining a
clear application boundary.

### Linear

[Linear's homepage](https://linear.app/) puts `Open app` beside the public
product narrative. Its [application guidance](https://linear.app/docs/get-the-app)
describes the web app as the place users enter after login and resume their
workspace. The transferable rule is: returning users get an explicit short
path into the product; the homepage is not forced to infer their intent.

### Notion

[Notion's product page](https://www.notion.com/product) exposes both `Log in`
and `Get Notion free`, while the actual login flow lives on
[`app.notion.com`](https://app.notion.com/login). The transferable rule is:
brand and conversion can feel unified even when the authenticated application
has an operationally separate boundary.

### Tailscale

[Tailscale's homepage](https://tailscale.com/) sends existing users to a
dedicated login surface. Its login route preserves the intended admin
destination through a bounded return parameter. The transferable rule is:
authentication must return a user to the exact safe destination rather than
always dropping them on a generic dashboard.

### Dust

[Dust's product page](https://dust.tt/home/product) presents `Sign in` and
`Try for free` as separate intents while describing one shared place for work.
The transferable rule is: do not make an existing customer repeat a marketing
journey, and do not make a new visitor confront an unexplained login form.

### Asana

[Asana AI Teammates](https://asana.com/product/ai/ai-teammates) explains agents
through shared context, workflows, checkpoints, and team controls rather than
as a detached chat experience. The transferable rule is: ContextOctopus should
sell continuity of work and controlled handoffs, not another agent persona.

### Letta

[Letta's Code app introduction](https://www.letta.com/blog/introducing-the-letta-code-app/)
emphasizes portable agent memory and identity across models. The transferable
rule is useful for positioning: continuity is the benefit, while ContextOctopus
differentiates itself by preserving structured Projects, Work, decisions, and
Expert Teams rather than only agent memory.

None of these examples implies that marketing and application code must be one
bundle. They support a shared product entrance with an explicit application
handoff.

## 4. User journeys

### 4.1 New personal user

1. The user lands on `/` from a search result, recommendation, or agent.
2. In one screen they understand: ContextOctopus preserves work across agents.
3. `Start free` opens `/app` in the same tab.
4. Cockpit shows the truthful admission state: sign in, invite activation, or
   first-owner bootstrap. The website does not imitate account creation.
5. After admission, Cockpit restores the current application route and shows
   the user's attention surface.
6. The user connects an agent through `/setup` when ready.

The first release must not promise a self-service signup mode the Account
service does not implement. `Start free` means entering the currently available
personal admission flow; copy can change to `Request access` if availability
changes.

### 4.2 Returning user

1. The user may open `/` from memory or a shared link.
2. `Open app` or `Sign in` opens `/app` in the same tab.
3. An existing host-scoped session is reused; there is no extra identity step.
4. Cockpit resumes the durable work surface.

The public root must not automatically redirect a recognized user. A public
homepage must remain predictable for sharing, product review, documentation,
and organization buyers. An explicit `Open app` is clearer than hidden
session-based routing at the CDN or Nginx layer.

### 4.3 Deep-link user

1. A user opens an existing `/?v=...`, `/m/...`, `/setup`, handbook, reset,
   invite, notification, or provider-return URL.
2. The request is routed directly to the current Cockpit owner.
3. If identity is missing, Cockpit authenticates without discarding the route.
4. The intended surface opens after authentication.

Existing query-route links are a compatibility contract, not a new preferred
public entry.

### 4.4 Organization evaluator

1. The evaluator lands on `/` and reads the Personal-to-Organization path.
2. They can inspect product boundaries without an account.
3. During private preview, organization admission remains invitation-based and
   enters through the real application flow. A commercial contact action is
   added only after its public destination has been verified.

### 4.5 Agent-led setup

1. An agent sends the user to the established `/setup` URL.
2. Setup retains its current identity and one-time authorization semantics.
3. Brand links return to `/app`, while a clearly named website link can return
   to `/` where appropriate.

## 5. Information architecture

### Public navigation

- Product
- Expert teams
- Pricing
- Open app
- Start free

`Start free` and `Open app` converge on `/app` in V1 because the current Account
boundary decides the real admission state. Their labels express different
visitor intent; they do not need separate technical endpoints yet. Public
navigation must not link to a private source repository or an unavailable
documentation surface; those destinations return only after anonymous access
is verified.

### Application navigation

The existing Cockpit information architecture remains authoritative:

- Today / attention
- Chat
- Automation
- Workbench
- Space: Projects, Team, Notebook, Architecture
- System: Connections, Integrations, Health, Infrastructure

The only route-level change is that the Today/default application surface uses
`/app`. Other surfaces retain their existing `/?v=...` routes.

### Brand behavior

- Website brand mark: returns to the public root or page top.
- Cockpit brand mark: returns to `/app`, the application home.
- Handbook `Back to Cockpit`: returns to `/app`.
- The signed-in product displays `ContextOctopus` as the product brand. Internal
  code names such as One Creator and Cockpit Next may remain in implementation
  identifiers and operational evidence, but they are not the primary user-facing
  brand.

## 6. Route and state contract

### 6.1 Public root selection

At `oc.enjoyapier.cloud`, the edge serves the website document for a plain `/`
request. Recognized historical Cockpit query routes continue to serve the
Cockpit shell. Marketing campaign parameters such as `utm_source` do not turn
the homepage into Cockpit.

The recognized compatibility set includes the Cockpit route vocabulary and the
fixed provider completion marker. The implementation must fail closed: it does
not send every arbitrary query string to the private application.

### 6.2 Application home

`/app` serves the current Cockpit shell through the existing SPA fallback. The
route parser already preserves arbitrary pathnames, so the default surface can
use `/app` without changing the domain model. Every internal link representing
the default Today surface must use `/app`.

### 6.3 Unified identity admission

Every human entry uses `/api/auth/start` with a validated same-origin
`return_to`. WorkOS owns Google/email authentication and recovery; Account owns
the admitted member, status, role and permissions. Invitations and first-owner
setup preauthorize an email and never place a password, invite code, reset code
or bootstrap secret in a URL fragment.

### 6.4 Provider return

The fixed Omnigent completion route returns to
`/cockpit?omnigent_auth=complete`. It remains a constant target; arbitrary return
URLs are still forbidden. The Cockpit client consumes the marker and resumes
the previously sealed, session-scoped handoff.

### 6.5 PWA boundary

Cockpit currently owns a root-scoped service worker because it covers desktop,
`/m`, notifications, and setup-adjacent navigation. The worker is network-first
for document navigation, so it does not replace the online website. It must
explicitly abstain from handling the public root and website namespace so an
offline marketing visit never receives the Cockpit offline document.

A later PWA redesign may narrow or split scopes, but that is not required for
this product-entry release.

## 7. Security and privacy rules

- The website never reads Account cookies, probes `/api/me`, or varies its
  document by identity.
- The website never receives invite, reset, bootstrap, or provider credentials.
- The Cockpit session cookie remains host-scoped, Secure, HttpOnly, and governed
  by the Account service.
- The website static namespace cannot shadow `/api`, `/setup`, `/m`, `/handbook`,
  `/assets`, `/sw.js`, the web manifest, or Cockpit callback routes.
- Root query compatibility uses an allowlist of known route keys.
- Website HTML is no-cache; hashed assets are immutable.
- Cockpit shell and API cache/security headers remain unchanged.
- No open redirect is introduced. `/app` is a constant same-origin destination.
- CSP remains separate: public pages deny framing; Cockpit retains the precise
  runtime frame allowlist it already needs.

## 8. Commercial-path behavior

The website continues to communicate a simple expansion model:

- **Personal**: free, one person, one primary deployment, Projects + Work +
  Expert Teams, direct MCP/agent connection.
- **Organization**: paid when work requires shared identity, permissions,
  multiple machines/resources, managed orchestration, audit, policy, and
  operational support.

The product entry does not add billing, entitlement, or fake plan selection.
Those capabilities belong behind the Account and organization boundaries when
they are real. Until then, `Start free` enters the existing personal admission
flow and organization entry is accurately labeled as a private preview.

## 9. Implementation slices

### Slice A — route contract and product copy

- Introduce shared `/app` constants at the Cockpit UI boundary.
- Change default-Today, reset, invite, bootstrap, probe, setup, and handbook
  links to `/app` where they mean application home.
- Change the provider fixed completion target to `/cockpit?omnigent_auth=complete`.
- Update focused route and UI-contract tests; do not weaken existing assertions.
- Align visible application brand and page metadata with ContextOctopus without
  renaming internal packages or APIs.

### Slice B — website transition behavior

- Make website application destinations default to `/app` on the current
  origin.
- Detect only legacy admission fragments at public root and replace the path
  with `/app` while preserving the fragment verbatim.
- Keep the website build base at `/contextoctopus/` while the old origin hosts
  both products, avoiding collision with Cockpit `/assets/`.

### Slice C — reversible edge composition

- Replace the temporary fallback-only include with a checked-in unified-entry
  include.
- Serve plain `/`, `/privacy.html`, and public metadata from the immutable
  website release.
- Keep `/contextoctopus/` as a transition alias.
- Route allowlisted historical root queries to Cockpit `/index.html`.
- Validate the Nginx configuration before reload and restore the exact previous
  file on failure.

### Slice D — production acceptance

- Build and run focused Cockpit tests.
- Build and audit the website.
- Deploy immutable releases; never edit a live release in place.
- Verify anonymous homepage, `/app` admission/session behavior, application
  navigation and reload, deep links, setup, handbook, API, provider marker,
  privacy page, mobile PWA route, and static asset caching.
- Review desktop and mobile in a real browser, including keyboard navigation,
  reduced motion, accessibility, console/network errors, and responsive
  overflow.
- Record release identifiers, exact edge changes, evidence, and rollback.

## 10. Rollout and rollback

### Rollout order

1. Land and publish the Cockpit route-compatible build first. `/app` already
   falls through to the existing SPA, so this is safe before root changes.
2. Publish the website with `/contextoctopus/` asset base and `/app` actions.
3. Install the unified edge include and validate Nginx.
4. Smoke every protected route before declaring the public root changed.
5. Run the real-browser review against the public origin.

### Rollback

1. Restore the exact pre-unification Nginx site/include and reload Nginx.
2. The Cockpit immediately resumes ownership of `/`; `/app` still works through
   its SPA fallback.
3. Repoint the website `current` symlink only if the website release itself is
   defective.
4. Repoint the Cockpit release only if its focused application checks fail.

Rollback never changes Account data, sessions, Project state, or Work state.

## 11. Canonical-domain transition

While the ICP filing gateway blocks `contextoctopus.com`, the complete unified
experience lives at `https://oc.enjoyapier.cloud`. After the gate clears:

1. obtain and validate the canonical certificate;
2. decide whether the application remains same-origin at `/app` or moves to a
   stable `app.contextoctopus.com` origin;
3. preserve `/app` as the public application link even if it later redirects to
   an application subdomain;
4. change canonical, Open Graph, sitemap, and contact metadata in one release;
5. redirect the old public website routes only after session and callback tests
   pass on the new origin.

The product contract survives either deployment. Users still see one brand,
one public root, and one explicit application entrance.

## 12. Acceptance criteria

The unified entry is complete only when all of the following are true:

- `/` is the reviewed ContextOctopus homepage on the temporary live origin;
- every website sign-in/start action reaches `/app` in the current tab;
- `/app` loads the correct Cockpit default surface or truthful admission gate;
- switching to Today uses `/app`, and a reload remains inside Cockpit;
- existing `/?v=...` deep links load and reload unchanged;
- invite, reset, bootstrap, setup, mobile, handbook, API, and provider-return
  flows keep their authority and destination;
- the marketing root does not read identity or private APIs;
- desktop and mobile real-browser checks have no console errors, unintended
  redirects, inaccessible navigation, or horizontal overflow;
- Nginx, website, Cockpit, and focused route/security tests pass;
- deployment and rollback evidence is recorded;
- unrelated working-tree changes are not committed;
- every stable slice is pushed to `origin/master`.
