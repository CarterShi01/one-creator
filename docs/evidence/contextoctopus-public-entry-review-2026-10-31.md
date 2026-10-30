# ContextOctopus public-entry review

Date: 2026-10-31

Language: English is authoritative

Reviewed source: `a4959213fa21bfdedf7b5f6f5ed7ea536d5ad89d`

Scope: read-only production and public-network inspection. This receipt does
not claim that the unpublished Personal release or official Home is live.

## Outcome

The existing fallback origin remains a safe unified product entrance:

- `https://oc.enjoyapier.cloud/` serves the English ContextOctopus website;
- every visible `Start free`, `Open app`, and invitation-preview action reaches
  `/app` on the same origin;
- anonymous `/app`, the historical `/login` route, and direct `/cockpit`
  access all converge on the same hosted WorkOS AuthKit authorization flow;
- the authorization page offers verified email plus Google, Microsoft, GitHub,
  and Apple. No local username/password form is reachable;
- its `Sign up` path presents first name, last name and verified email plus the
  same four identity providers, and retains the single official callback. The
  review did not submit a registration;
- the private invitation capability remains email preauthorization followed by
  this same identity flow. It is not a second authentication system;
- desktop and a 390 x 844 mobile viewport both expose the same primary action.
  The mobile navigation opens with an expanded accessible state and the
  identity page remains usable at that viewport.

The AuthKit console emitted report-only CSP notices and one hosted favicon 404.
They originate on the hosted AuthKit domain and did not prevent the page from
rendering or expose a second login path. They are not recorded as a
ContextOctopus application failure.

## Public route observations

| Journey | Observation |
| --- | --- |
| website `/` | HTTP 200; title `ContextOctopus — Keep the work. Change the agent.` |
| website `Start free` | same-tab navigation through `/app` to hosted AuthKit |
| historical `/login` | frontend admission redirects to the same hosted AuthKit flow |
| direct `/cockpit` | frontend admission redirects to the same hosted AuthKit flow |
| `/api/auth/start?return_to=%2Fapp` | HTTP 302 to the WorkOS authorization endpoint |
| fallback application document | HTTP 200 with the immutable Cockpit build marker |

No identity, checkout, claim, or private-data mutation was submitted during
this review.

## Canonical-domain blocker

`contextoctopus.com` and `www.contextoctopus.com` resolve to the intended
public edge at `211.159.154.240`. The origin itself is healthy: a loopback HTTP
request with `Host: contextoctopus.com` returned the website with HTTP 200.
The public path does not currently reach that origin consistently:

- public HTTP for `www.contextoctopus.com` redirects to Tencent DNSPod's filing
  block page;
- public HTTP for the apex and public HTTPS connections can be reset before
  reaching Nginx;
- a real Chromium navigation to `http://contextoctopus.com` landed on the
  Tencent page titled `备案`;
- the host still has only the reviewed HTTP ACME bootstrap site active and no
  `/etc/letsencrypt/live/contextoctopus.com/fullchain.pem`.

This is an external ICP/certificate cutover gate, not a website route or DNS
origin defect. Running Certbot while the ACME path is intercepted would create
noise without producing a valid certificate, so no certificate issuance or
Nginx mutation was attempted.

After filing is cleared, the existing `website/operations/bootstrap-edge.sh`
is the bounded cutover operation: it proves the static and Cockpit releases,
installs the HTTP challenge site, obtains the root plus `www` certificate,
installs the reviewed unified TLS configuration, validates Nginx, and runs the
public route smoke checks.

## Runtime observation

Production Nginx was active. `oc-panel` and `oc-gateway` were both running and
healthy. The fallback website, application document, and identity redirect
were therefore left unchanged.

A final response-header audit found that Cockpit locations with their own
`add_header` directives did not inherit the parent HSTS policy. Commit
`a4959213` makes HSTS explicit for the application document, immutable assets,
service worker, manifest, offline document, handbook, and fallback location,
and adds a release-gate assertion for all seven policies. The reviewed snippet
was deployed independently after a successful `nginx -t` and reload. The prior
snippet is recoverable at
`/home/deploy/oc-cockpit-backups/hsts-a4959213/oc-cockpit-next-app.conf`.

Public probes then returned `Strict-Transport-Security: max-age=31536000` with
HTTP 200 for `/app`, an immutable JavaScript asset, `/sw.js`,
`/manifest.webmanifest`, `/offline.html`, and `/handbook/`. `/api/health`
remained healthy, `/api/auth/start` remained an HTTP 302 to WorkOS, and a new
Chromium session through `/app` reached the same hosted sign-in page. Both
application containers remained healthy after reload.

The commercial Home implementation is on `master`, but it is intentionally
not advertised as production-ready yet:

- the signed multi-architecture Personal release workflow has not produced its
  first candidate artifact;
- no immutable installer is published at the official release host;
- the existing legacy Instance has no reviewed Instance-key activation
  refresher, so enabling preview checkout alone would stop at `Activating`
  rather than prove a signed Instance-bound entitlement;
- the Home install-offer contract correctly returns no command while those
  publication gates are incomplete.

The release workflow could not be dispatched from this machine because GitHub
CLI has no authenticated API session. Repository SSH push access is working
and `origin/master` contains the reviewed source, but SSH push credentials do
not authorize a workflow dispatch.

## Required external actions

1. Complete the ICP filing and confirm public HTTP reaches the checked-in ACME
   challenge site instead of the DNSPod block page.
2. Run the canonical edge bootstrap with the deployment operator after that
   probe succeeds.
3. Authenticate GitHub CLI or dispatch the manual Personal release workflow in
   GitHub, review its SBOM, provenance, Sigstore bundle, and archive, then
   publish immutable release and installer URLs.
4. Keep `oc.enjoyapier.cloud` as the operational fallback until the canonical
   TLS and full route/browser checks pass.

