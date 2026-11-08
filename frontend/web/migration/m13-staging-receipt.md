# M13 formal-origin staging receipt

- Staged: 2026-09-04 17:06 CST on Beijing ingress `VM-0-15-ubuntu`.
- Revision: `m13-20260904a`.
- Artifact: `/var/www/oc-cockpit-next/releases/m13-20260904a`.
- `index.html` SHA-256: `fed84315b79c1a88b994c35b424bdcea2d77ad4f81584b36d3f38233143ff821`.
- Build origin: `https://oc.enjoyapier.cloud`.
- Legacy fallback origin: `https://oc-legacy.enjoyapier.cloud`.
- Activation mode: staged only (`OC_NEXT_ACTIVATE=0`).
- Before and after public pointer: `releases/m12-20260904a`.
- Public `oc-next` revision after staging: `m12-20260904a`.
- Public canonical title after staging: `<title>oc-cockpit</title>`.
- Public canonical API after staging: `ok=true` through the OC App facade.

Verification performed before staging:

- shell syntax and origin-pair guards passed;
- direct activation of a formal-origin artifact was rejected with exit status 2;
- a cutover invocation without the Founder gate was rejected with exit status 2;
- 11 core tests passed, including the staged-artifact and pointer rollback contract;
- 42 desktop/mobile product smoke tests passed;
- 43 desktop/mobile Axe checks passed with no critical or serious violations;
- 4 release-quality checks passed;
- the release audit reported 25 complete surfaces, 55 classified actions and 37 stable routes;
- the offline npm audit and the fresh remote `npm ci` audit both reported 0 vulnerabilities;
- the rollback rehearsal restored the known-good artifact after an injected failure.

After staging, the canonical cutover itself was exercised in an isolated Alpine container with the real M13 artifact
and real Nginx source files. The success path atomically selected `m13-20260904a`, retained one exact backup and
installed the expected canonical site. The first injected-smoke-failure exercise exposed an error-trap defect before
production use: disabling `errexit` inside the rollback function allowed execution to continue. The handler now
captures the original status, removes its own trap, restores the Nginx file and prior pointer exactly once, and exits
with the original non-zero status. Both isolated paths were rerun after the correction.

Remote artifact checks found the locked revision marker and `https://oc-legacy.enjoyapier.cloud` in the compiled
bundle. The M13 cutover script now validates both markers before it can change any live pointer or Nginx file.

The candidate is intentionally not public yet. `oc-legacy.enjoyapier.cloud` still has no A record and the Founder has
not granted canonical-switch approval; either missing gate prevents `cutover-cockpit-next.sh` from mutating production.

The retained-Legacy installer was subsequently fault-injected in the same isolated manner. Its original certificate
failure path left an enabled HTTP site and selected Legacy pointer behind. Before any production execution, the
installer was changed to require that the fallback A record equals the canonical ingress IPv4, reject non-Legacy
source HTML and immutable-release overwrites, delay pointer activation until after certificate issuance, and restore
the prior site/snippet/enabled-link/pointer state on every failure. The staged immutable artifact is retained for
forensics, but it is never made active by a failed preparation. Isolated checks passed for first-install success,
certificate failure with no previous state, certificate failure with an existing site and pointer, and a fallback A
record pointing at the wrong IPv4; the wrong-DNS case exited before creating any Legacy root.

After the hardened installer was synced to Beijing, a root-context preflight ran against the real host filesystem and
real DNS. It exited 2 because `oc-legacy.enjoyapier.cloud` did not resolve to the expected canonical ingress
`211.159.154.240`, verified that `/var/www/oc-cockpit-legacy` was still absent, and left the public Next pointer at
`releases/m12-20260904a`.

The remaining Legacy serving chain was then exercised on the Beijing host without touching host Nginx or any public
listener. A disposable `nginx:1.27-alpine` container (image digest
`sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10`) bound only
`127.0.0.1:18080`, mounted the real `/var/www/oc-cockpit` artifact as the Legacy root, loaded the production Legacy
snippet, and proxied `/api/` to the real Panel on `127.0.0.1:8787`. The Legacy title, Project query/deep link, hashed
asset, CSP, `nosniff`, immutable asset cache, API health through the OC App facade, and anonymous `login_required`
gate all passed. The container was removed, the loopback listener was confirmed closed, and the public pointer/title
remained M12/Legacy afterward.

The TLS template was also executed by real Nginx on the Beijing host with a disposable one-day rehearsal certificate;
no production private key was read or copied. The container bound only `127.0.0.1:18081` and
`127.0.0.1:18443`, while using the host's tracked Let's Encrypt options and DH parameters. HTTP-to-HTTPS redirect,
TLS Legacy title and Project deep link, live API health, CSP and `Permissions-Policy` all passed. The container,
temporary certificate directory and both loopback listeners were then removed, with the public M12 pointer unchanged.
