# ContextOctopus public-entry revalidation

Date: 2026-11-04

Language: English is authoritative

Reviewed and deployed source: `52c587e36eac106f70e5737b0ecd66efe7176c85`

Scope: production cleanup, public health-response hardening, and a read-only
desktop/mobile browser revalidation. This receipt does not claim that the
unpublished Personal release or canonical domain is available.

## Outcome

The fallback product entrance remains operational after the password-recovery
cleanup and Panel deployment.

- `https://oc.enjoyapier.cloud/` serves the English ContextOctopus website at
  build revision `20261104T041319Z`.
- Desktop and 390 x 844 mobile Chromium sessions rendered the same primary
  `Start free` action without ContextOctopus console errors.
- `Start free`, direct `/app`, and the historical `/login` path all converged
  on the one hosted WorkOS AuthKit sign-in page.
- The hosted page offered verified email plus Google, Microsoft, GitHub, and
  Apple. No registration, provider authorization, or email submission was
  performed.
- Anonymous `/api/me` reported `login_required=true`, `authed=false`, and
  `bypass=false`. The public MCP endpoint continued to reject an anonymous
  POST with HTTP 401.
- Panel and Gateway were rebuilt on the production edge and both reported
  healthy after the cutover.

AuthKit emitted its existing report-only CSP notices and a hosted favicon 404.
Those provider-originated diagnostics did not block rendering or introduce a
second login path.

## Retired password-recovery residue

The production edge still contained an unmanaged container named
`oc-account-breakglass-proxy`. Its explicit label was
`oc.breakglass=carter-password-recovery`.

Before removal, the following bounded checks proved that it was obsolete:

- it was not a service in the active `oc-cockpit` Compose configuration;
- Nginx and the active deployment tree did not reference its port, name, or
  recovery label;
- it had no host port or persistent mount;
- Panel and Gateway shared the live Tailscale network namespace directly and
  did not depend on the proxy;
- it had been unhealthy for seven weeks while the WorkOS, invitation, Account
  session, and Omnigent OIDC paths remained served by the current stack.

Only that container was removed. It had no data volume to recover. The
invitation mechanism, Account authority, session revocation, private
permissions, and Cockpit-to-Omnigent SSO were not removed or bypassed. Public
identity and health probes passed immediately after removal.

## Public health hardening

The anonymous `/api/health` response formerly included the deployment-local OC
App URL, which exposed a Tailnet or private-network address without adding a
useful public readiness guarantee. Commit `52c587e3` changes the field to the
bounded state `configured` or `missing` and adds integration evidence that the
configured URL is absent from the serialized response.

The following focused gates passed before deployment:

- Panel Node test suite: 72/72;
- Panel single-facade Python integration check;
- TypeScript compilation as part of the Panel test and production image
  builds;
- production release smoke for website, compressed assets, Handbook, Panel,
  Gateway, anonymous admission, and MCP denial.

The deployed public response was:

```json
{"ok":true,"facade":"configured","home":"disabled"}
```

`home=disabled` remains intentional. The official Home must not advertise an
installer or checkout until the signed Personal release is published.

## External gates unchanged

1. `contextoctopus.com` and `www.contextoctopus.com` still resolve to
   `211.159.154.240`, but public HTTP reaches the Tencent DNSPod ICP filing
   block page and canonical HTTPS cannot complete. A real Chromium navigation
   reproduced the page titled `备案`; no certificate or Nginx mutation was
   attempted while the challenge path is intercepted.
2. GitHub SSH push access is available, but this host has no authenticated
   GitHub CLI/API session. The private repository is not queryable through the
   anonymous GitHub API, so the first signed multi-architecture Personal
   release cannot be dispatched or honestly accepted from this host.

Until those external gates clear, `oc.enjoyapier.cloud` remains the operational
entry and official Home remains fail closed.
