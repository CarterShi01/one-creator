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

Remote artifact checks found the locked revision marker and `https://oc-legacy.enjoyapier.cloud` in the compiled
bundle. The M13 cutover script now validates both markers before it can change any live pointer or Nginx file.

The candidate is intentionally not public yet. `oc-legacy.enjoyapier.cloud` still has no A record and the Founder has
not granted canonical-switch approval; either missing gate prevents `cutover-cockpit-next.sh` from mutating production.
