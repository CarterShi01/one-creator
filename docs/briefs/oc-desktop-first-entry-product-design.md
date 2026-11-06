# OC desktop-first entry: product and UI design

Date: 2026-11-06
Status: implementation baseline for phase 2
Precondition: unified desktop delivery merged into remote master at `ee6f790e`.

## 1. Product decision

Retire **Console as a required product destination**, not its authorities.

The durable user journey is:

```text
Website -> download OC -> open the application
                         -> establish here / join existing OC
                         -> browser sign-in when required -> return to OC
                         -> continue work

Browser Workspace remains an alternative way to use an existing OC.
```

The public website must not ask a person to understand placement, instances,
Console and Workspace before downloading. Signing in must never replace the
download CTA with "Open Console."

### Surface responsibilities

| Surface | User-facing responsibility | Excluded |
| --- | --- | --- |
| Website | Explain OC, direct Windows/Mac downloads, pricing, support, optional browser access | Mandatory account/placement wizard |
| OC application | Install/connect, local execution consent, account, linked OC installations, plan/components, maintenance | Holding Agent model credentials or replacing the Brain authority |
| Web Workspace | Existing private work interface; direct access, approvals and recovery | Marketing homepage or official billing authority |
| Account web fallback | Browser sign-in/approval, claim, subscription/account recovery when the app is unavailable | Another required Console dashboard |

`/account` is an account-settings surface reusable inside the application.
It is not the former create-a-Workspace funnel with a renamed header. Keep the
browser fallback so losing/uninstalling the app cannot trap a person's account
or billing access.

## 2. Learning from Codex without copying its product

Official references retrieved 2026-11-06:

- [Authentication](https://developers.openai.com/codex/auth/): local clients
  initiate browser sign-in; completion returns credentials to the client;
  account state is visible and supports logout.
- [Desktop app entry](https://developers.openai.com/codex/app/): a public product
  surface and installed work surface have different responsibilities.

These URLs currently redirect into OpenAI's current desktop documentation.
Only documented principles are adopted: website acquisition, an installed
primary entry, browser-owned authentication, and a clear return to the app.
No exact UI, proprietary copy, or undocumented implementation is copied.

OC is not a model-running coding Agent. Do not copy Codex's model API-key login:
OC account identity, Agent credentials and local execution consent stay distinct.

## 3. User journeys

### New user

1. Homepage shows the product promise and **Download OC** above the fold.
2. Windows gets an explicit x64 link; Mac gets clearly named Apple Silicon and
   Intel links. Never infer Apple architecture from a Safari "Intel" UA.
3. Download needs no OC login or credit card.
4. Opening the application reaches its existing establish/join entry.
5. Account-dependent operations use **Sign in to OC**. The system browser opens
   the configured official identity flow, not an embedded password collector.
6. Browser approval returns to the waiting application. No manual copying of a
   long-lived token. Cancel/timeout keeps the prior application state intact.
7. Agent enrollment and permission to execute are separately confirmed.

Download-before-sign-in does not remove current first-Owner authorization.
Do not advertise account-free private-work access until that separate authority
contract actually exists.

### Returning user

- Launching OC restores its current installation and work surface.
- Its account area shows identity, linked OC installations, plan and components.
- The homepage still offers downloads, regardless of website session state.
- "Open in browser" lets the user enter an existing OC endpoint directly;
  an account-settings visit is not a prerequisite.

### Server-first / many-machine user

- Establish OC on a server with the existing headless path.
- Install the same OC application on daily computers and join the existing
  endpoint; use the existing Agent-guided path for execution-only computers.
- Account linkage lists owned installations without downloading their projects,
  files, transcripts or credentials into the official service.
- Local facts come from the local controller; plan/activation/claim facts come
  from the existing official authority. Neither is guessed from the other.

### Account, purchase and claim

- Account header and subscription/component actions are available from the
  application, not only from a web Console.
- Reuse existing ownership checks, checkout semantics, signed activation,
  component CAS and logout/revocation.
- Preview billing remains explicitly preview: no real payment claim.
- Existing one-time claim links continue to work. A claim fragment must not
  become a query parameter or an unauthenticated ownership bypass.

## 4. UI design

### Website

- Small header: product, how it works, pricing; secondary "Browser access" and
  "Account"; one dominant download action.
- Hero: durable work across replaceable Agents, a recognizable installed OC
  window illustration, and a visible platform download group.
- Download details: platform/architecture, version, channel, size, checksum,
  signing status. Developer previews are clearly labeled.
- Three-step explanation: download -> connect your environment -> continue work.
- Advanced server setup is secondary, not a first-run placement decision.
- No invented online machines, fake review badges, fake availability or prices.
- A failed/missing download publication has an explicit unavailable state,
  never `href="#"`, silent redirection to sign-in, or a broken GitHub-private URL.

### Application

- Preserve one OC window identity and the existing remote-work trust boundary.
- Native navigation distinguishes "Connection & runtime", "Account & plan",
  and "Open Workspace" without introducing another product.
- Account sign-in opens the system browser; a waiting/cancel/retry state is
  visible in the app.
- Account settings are calm, low-density product settings: identity, linked OC,
  plan/activation and component selection. No marketing-scale ready hero and no
  web placement wizard.
- Native privileges remain only in the trusted local shell. Account and
  Workspace documents do not receive Node, a privileged preload or native IPC.

### Web Workspace

- Retain the current internal information architecture.
- Change only entry chrome/links needed for the new model: account settings
  rather than Console, and an explicit open/download-client affordance.
- Keep web navigation and direct deep links fully usable without an app.
- Opening an app link must not silently switch the user's Brain endpoint or
  authorize machine execution.

## 5. Migration map

| Existing concept/action | New home | Compatibility |
| --- | --- | --- |
| Console-first placement choice | Native establish/join; server instructions | Old create intent routes to download/setup guidance |
| Official account / logout | App account area + `/account` fallback | Same authority and sessions |
| Claim preview/accept | Account claim review | Preserve legacy `/console#claim=...` |
| Linked installations / opening Workspace | App account settings | Same owner-scoped launch APIs |
| Plan/preview checkout/activation | App plan settings | No billing state copied into a local store |
| Components | App settings, existing CAS API | No data deletion |
| `/console`, `/app` | Routing-only aliases | Preserve safe query/hash and identity return targets |
| Website sign-in replacing primary CTA | Removed | Downloads stay stable after sign-in |

## 6. Acceptance

- Primary download links reach the exact verified native bytes without login.
- Platform ambiguity is explicit, especially Mac architecture.
- All former Console capabilities have a named reachable replacement.
- Login uses the system browser and returns to the waiting app.
- Wrong callback state, redirect, expiry, replay and PKCE verifier fail closed.
- A local-only/working private session is not broken by official account outage.
- Account access alone does not grant machine execution or private membership.
- Legacy claim/deep links and web Workspace remain usable.
- Validate desktop and browser layouts, keyboard/focus behavior and narrow widths.
