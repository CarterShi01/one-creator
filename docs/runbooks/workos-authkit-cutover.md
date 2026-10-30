# WorkOS AuthKit cutover

Status: Staging integration. This runbook defines the terminal human login
path; there is no Cockpit password fallback.

## Boundary

- WorkOS AuthKit proves the external human identity (Google or email code).
- OC App Account owns the deployment-local user id, status, roles,
  permissions, projects and session revocation.
- Panel owns only the OAuth redirect loop and the browser cookie transport.
- The private Panel-to-Account handoff is a 90-second HMAC assertion with a
  single-use nonce. WorkOS access and refresh tokens are not persisted.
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

Panel:

```dotenv
OC_IDENTITY_PROVIDER=workos
OC_IDENTITY_ISSUER=https://api.workos.com/
OC_IDENTITY_ASSERTION_SECRET=<independent 32+ byte random secret>
WORKOS_CLIENT_ID=client_01M66D2AK01TBF5GRET7Z8PZQN
WORKOS_API_KEY=<Staging secret key>
WORKOS_REDIRECT_URI=https://oc.enjoyapier.cloud/api/auth/callback
WORKOS_LOGOUT_RETURN_URI=https://oc.enjoyapier.cloud/
```

Private OC App:

```dotenv
OC_IDENTITY_ISSUER=https://api.workos.com/
OC_IDENTITY_ASSERTION_SECRET=<the same assertion secret used by Panel>
```

`OC_IDENTITY_ASSERTION_SECRET` and `OC_ACCOUNT_SESSION_SECRET` are different
secrets with different authority. Do not reuse either one as the WorkOS key.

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

1. An anonymous `/app` request redirects to AuthKit with state and S256 PKCE.
2. Google and email-code login both return through the configured callback.
3. An unclaimed email is denied without creating a local user.
4. A claimed Owner lands on the original deep route with an `oc1.*` HttpOnly,
   Secure, SameSite=Strict local session.
5. Refresh restores the session; suspending the Account denies the next
   request; logout clears the local cookie and terminates the WorkOS session.
6. `/api/login`, password activation and password recovery are absent from the
   Cockpit product surface.

## Rollout rule

Do not switch the public deployment until the existing Owner email claim is in
place and both Staging login methods pass. The cutover is atomic: deploy OC App
schema and assertion verification, then Panel and frontend, then test login in
a private browser window. Roll back the release as a unit; do not re-enable the
password UI as a hidden fallback.
