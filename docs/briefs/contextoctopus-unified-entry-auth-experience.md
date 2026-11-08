# ContextOctopus unified entry and identity experience

Status: terminal design approved; provider integration is verified and the private-instance data cutover is pending

> **2026-11-08 amendment:** the route contract is superseded by §8 of [frontend surface consolidation](contextoctopus-frontend-surface-consolidation.md). Identity principles here remain valid.

Date: 2026-10-29

## The one rule

> **2026-11-04 route amendment:** registration now transitions directly from
> the Website into the authenticated official Console. `/console` is the
> management entry, `/cockpit` is private work, and the three placement choices
> appear only after the official Account exists. See the accepted
> [Website, Console, and Cockpit design](contextoctopus-website-console-cockpit-design.md).
> Older `/start`, `/instances`, `/claim`, and `/app` route descriptions below
> are retained as design history, not the terminal route contract.

ContextOctopus has one account system. There is no website account plus an
instance account, and there is no legacy password fallback.

```text
Google or verified email code
              |
              v
ContextOctopus Identity ---- account, paired instances, license relationship
              |
              | authorization code + PKCE
              v
Private instance ----------- issuer/subject mapping, local roles, private work
```

The official Identity service knows who the person is and which instances that
person has paired. A private instance decides what that person may do there.
Project, Work, Experts, agent credentials, model keys, conversations, and
recovery material never move to the official service.

## One conventional journey

### Public entry

The homepage exposes two stable actions:

- **Sign in** for a returning user.
- **Get started** for a new user deciding where the private instance will run.

The placement choice may be viewed before authentication. Starting an install,
opening a paired instance, accepting an invite, or claiming an installation
requires the same ContextOctopus Identity session.

### Returning user

1. Select **Sign in**.
2. Continue with Google or a verified email code.
3. With one paired instance, continue directly to it. With several, choose from
   a small instance switcher. With none, continue to **Get started**.
4. The instance receives an authorization code, validates PKCE and the issuer,
   maps the stable subject to a local member, and creates a local browser
   session.
5. Restore the requested safe route. Without one, land on **Today**.

### New personal user

1. Select **Get started** and choose **This computer**, **New cloud server**, or
   **Existing server**.
2. Authenticate once when starting the chosen setup.
3. Install the same signed Personal release. Placement changes only the host
   checks and instructions.
4. The installer opens a short, one-time claim URL. The signed-in person
   confirms **Claim as Owner**.
5. The instance stores the official issuer/subject mapping with its local Owner
   role. It never asks for an instance password.
6. Continue to **Today**, then optionally connect an agent.

### Invited organization member

The invite identifies the organization, instance, and intended membership but
contains no login session. The recipient authenticates with the same universal
login, reviews the access request, accepts once, and enters the intended route.
Enterprise SSO changes the upstream authentication method, not the instance
account model.

### Offline operation and recovery

An already issued local session remains usable for its bounded lifetime if the
official Identity service is temporarily unavailable. Long outages can be
recovered with a separately protected Owner recovery key. That key is never a
normal login method, never appears in the account UI, and is never uploaded to
the official service.

## Hard cutover, not compatibility

The current account-ID/password system is removed in one controlled release:

1. Export an encrypted rollback snapshot and inventory every active account.
2. Create explicit, operator-reviewed mappings from each retained local account
   to a verified ContextOctopus Identity subject. Never link by an unverified
   email string.
3. Suspend accounts that have no approved mapping before cutover; do not leave
   a password bypass for them.
4. Deploy the Identity callback, subject mapping, and local-session path as one
   version. Disable password login, password activation, password reset, and
   password-based Owner bootstrap in the same release.
5. Revoke all pre-cutover browser sessions and verify Owner recovery before
   opening traffic.
6. After the rollback window closes, destroy legacy password hashes and the
   encrypted snapshot according to the recorded retention policy.

There is no user-facing migration ceremony that asks for an old password, no
second login page, and no hidden compatibility endpoint.

## Route contract

| Route | Job |
| --- | --- |
| `/` | Explain the product; expose Sign in and Get started |
| `/login` | Universal Google/email-code login owned by official Identity |
| `/start` | Choose placement; authentication is required when setup begins |
| `/instances` | Choose a paired instance; skipped when exactly one exists |
| `/claim` | Confirm the one-time post-install Owner claim |
| `/app` | Private application; an anonymous request starts Identity authorization |
| `/logout` | End the instance session, then the official session when requested |

Website and Cockpit may remain separately built. The product is unified by
these routes, one vocabulary, signed return state, and identity continuity—not
by putting marketing and private application code in one bundle.

## Identity implementation decision

Use a hosted identity layer for the first production release instead of
building email delivery, social account linking, bot protection, passkeys, and
enterprise SSO ourselves. Expose it to users only as **ContextOctopus Identity**.
The instance integration remains standard OIDC authorization code with PKCE so
the provider can be replaced without changing Project, Work, Experts, or local
authorization.

The first release enables only:

- Google;
- passwordless email code;
- verified identity linking handled by the provider;
- short official sessions and bounded local instance sessions.

Phone/SMS is deliberately not in the first release: it adds cost, abuse risk,
regional delivery variance, and account-recovery complexity without improving
the initial self-hosted workflow.

The production provider must supply branded hosted login, Google, passwordless
email, safe linking, MFA/passkeys, enterprise SSO growth, audit evidence, and a
documented export path. WorkOS AuthKit is the current recommended first
implementation; ZITADEL remains the self-hosted replacement candidate if
identity hosting later becomes a product requirement.

## Release gate

Do not publish the cutover until all of the following are executable:

- production Identity project, client ID, secret, and branded login domain;
- Google and passwordless email enabled and tested with two independent users;
- exact callback and logout allowlists;
- signed state, nonce, PKCE, JWKS rotation, and return-route validation tests;
- explicit subject mappings for every retained production account;
- first-Owner claim, invite acceptance, logout, offline-session, and recovery
  tests;
- rollback snapshot, recovery drill, monitoring, and incident runbook;
- browser review on desktop and mobile through the public domain.

The current public staging environment has the provider integration and callback
path. The private-instance database still must pass the backup, identity-mapping,
session-revocation, migration, and browser gates before the atomic cutover is
declared complete. A password fallback is not an acceptable rollback.

## Reference patterns

- [WorkOS AuthKit](https://workos.com/docs/authkit/overview): hosted login,
  social authentication, Magic Auth, MFA, and enterprise SSO behind one flow.
- [WorkOS Magic Auth](https://workos.com/docs/authkit/magic-auth): one-time
  email codes without an application password store.
- [WorkOS identity linking](https://workos.com/docs/authkit/identity-linking):
  provider-managed verified linking rather than raw email matching.
- [ZITADEL Google provider](https://zitadel.com/docs/guides/integrate/identity-providers/google):
  a replaceable self-hosted identity broker with explicit account-linking
  policy.
- [Notion login](https://www.notion.com/help/notion-for-web): explicit login
  from the public site and a dedicated authentication surface.
- [Tailscale downloads](https://tailscale.com/download/windows): install and
  then sign in without creating a second machine-local identity.
- [GitLab self-managed identity](https://docs.gitlab.com/administration/auth/):
  external authentication and local authorization remain separate.
