# WorkOS AuthKit cutover

Status: Staging integration. This runbook defines the terminal human login
path; there is no Cockpit password fallback.

> Update 2026-11-08: the Panel is removed. WorkOS now terminates in the official
> identity service (`official/identity`, `127.0.0.1:18787`, deployed by
> `deployment/release-host/official-home.compose.yaml`). It establishes only the
> official `oc_home_session`; it never calls an Instance's OC App. An Instance
> signs a human in through `/v1/auth/start` → official Ed25519 identity handoff
> (`ih1.`) → `/v1/auth/callback`, verified inside OC App
> (`oc_app/http_api/session/`), which sets the `oc_session` cookie.

## Boundary

- WorkOS AuthKit proves the external human identity (Google or email code).
- OC App Account owns the deployment-local user id, status, roles,
  permissions, projects and session revocation.
- The official identity service owns the WorkOS OAuth redirect loop and the
  official `oc_home_session` cookie. WorkOS access and refresh tokens are not
  persisted.
- An Instance never receives WorkOS tokens. OC App verifies a 90-second,
  single-use Ed25519 identity handoff bound to the instance id, key thumbprint,
  callback origin and nonce, then issues the local `oc1.` Account session as
  the HttpOnly `oc_session` cookie.
- Omnigent's downstream OIDC provider remains separate. It consumes the local
  Account session after this login has completed.

## Staging application

The current WorkOS project is `ContextOctopus`; the environment is `Staging`.
Production must remain inactive until staging acceptance is complete.

Configured public values:

```text
client id:     client_01M66D2AK01TBF5GRET7Z8PZQN
AuthKit host:  talented-key-42-staging.authkit.app
callback:      https://oc.enjoyapier.cloud/api/auth/callback
logout return: https://oc.enjoyapier.cloud/
```

The API key is a secret and must never be committed, printed in receipts, or
placed in a frontend build.

## Required configuration

Official identity service (`official/identity`, see its README for the full
list):

```dotenv
OC_IDENTITY_PROVIDER=workos
WORKOS_CLIENT_ID=client_01M66D2AK01TBF5GRET7Z8PZQN
WORKOS_API_KEY=<Staging secret key>
WORKOS_REDIRECT_URI=https://oc.enjoyapier.cloud/api/auth/callback
WORKOS_LOGOUT_RETURN_URI=https://oc.enjoyapier.cloud/
```

Private OC App (Instance; set by the Personal installer in
`deployment/personal/compose.yaml`):

```dotenv
OC_IDENTITY_PROVIDER=home_handoff
OC_OFFICIAL_HOME_ORIGIN=https://oc.enjoyapier.cloud
OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64=<official handoff public key>
OC_IDENTITY_ASSERTION_SECRET=<per-Instance secret; only for /v1/account/identity-session tooling>
```

`OC_IDENTITY_ASSERTION_SECRET`, `OC_ACCOUNT_SESSION_SECRET` and the official
handoff signing key are different secrets with different authority. Do not
reuse any of them as the WorkOS key.

## First Owner and existing deployments

Fresh install:

```bash
uv run python -m oc_app.modules.account.adapters.users \
  --database /absolute/path/to/object.db \
  bootstrap-identity owner --email owner@example.com --name "Owner"
```

Existing install (the local Owner already exists):

```bash
uv run python -m oc_app.modules.account.adapters.users \
  --database /absolute/path/to/object.db \
  identity-authorize existing-owner-id --email owner@example.com
```

The command stores a normalized email claim, not a WorkOS subject. The first
successful AuthKit login consumes that bounded claim and durably binds the
WorkOS subject to the local Account. Arbitrary matching emails are never
auto-provisioned.

Additional members are invited from **System → Members & permissions** by
local account id and email. Their first successful AuthKit login activates the
pending local member.

## Dashboard acceptance

In WorkOS Dashboard, Staging only:

1. Enable Magic Auth / email code under Authentication.
2. Enable Google OAuth. Staging may use WorkOS demo credentials; use owned
   Google credentials before Production.
3. Confirm the callback and logout URI above remain exact.
4. Do not activate Production and do not add a payment method for this gate.

## Acceptance sequence

1. An anonymous Instance request to `/v1/auth/start` redirects to the official
   identity handoff and, without an official session, on to AuthKit with state
   and S256 PKCE.
2. Google and email-code login both return through the configured callback.
3. An unclaimed email is denied without creating a local user.
4. A claimed Owner lands on the original deep route with an `oc1.*` HttpOnly,
   Secure, SameSite=Lax local session (unsafe methods also require a same-origin Origin).
5. Refresh restores the session; suspending the Account denies the next
   request; logout clears the local cookie and terminates the WorkOS session.
6. Password login, password activation and password recovery are absent from
   the product surface; the session probe is `GET /v1/me`.

## Rollout rule

Do not switch the public deployment until the existing Owner email claim is in
place and both Staging login methods pass. The cutover is atomic: deploy the official
identity service and the Instance (OC App + web build) in the same batch,
because the handoff callback path is `/v1/auth/callback`, then test login in a
private browser window. Roll back the release as a unit; do not re-enable the
password UI as a hidden fallback.
