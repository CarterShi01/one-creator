# M13 independent-origin closeout

Founder decision (2026-09-04): keep `oc-next.enjoyapier.cloud` as the Cockpit Next product entry and leave
`oc.enjoyapier.cloud` unchanged. ADR-0132 cancels the current canonical cutover, `oc-legacy` deployment and Legacy
retirement scope. The readiness work below is retained as dormant safety evidence, not as an unfinished production
change.

- Checked: 2026-09-04 (Asia/Shanghai).
- `oc.enjoyapier.cloud`: HTTPS 200 at the Beijing public host; currently serves Legacy from `/var/www/oc-cockpit`.
- `oc-next.enjoyapier.cloud`: closing release `m13-20260904b` is HTTPS 200 at the same host; public desktop/mobile
  Firefox, API, deep link, PWA delivery, security headers and the corrected top-level Provider OIDC chain passed.
  `m12-20260904a` and M8 remain retained for rollback.
- Formal-origin candidate `m13-20260904a` is staged at
  `/var/www/oc-cockpit-next/releases/m13-20260904a` with `index.html` SHA-256
  `fed84315b79c1a88b994c35b424bdcea2d77ad4f81584b36d3f38233143ff821`. It is compiled with
  `VITE_APP_ORIGIN=https://oc.enjoyapier.cloud` and
  `VITE_LEGACY_ORIGIN=https://oc-legacy.enjoyapier.cloud`. The public `current` pointer intentionally selects the
  independent-origin `releases/m13-20260904b`; it does not select this formal-origin rehearsal artifact.
- `oc-legacy.enjoyapier.cloud`: intentionally not created under ADR-0132.
- DNS authority is DNSPod (`crawfish.dnspod.net`, `jean.dnspod.net`). No DNSPod API credential or authenticated
  Tencent Cloud browser session is available on this machine, so no DNS mutation was attempted.
- Founder canonical approval: deliberately not granted; the independent-origin decision replaces the cutover request.

Prepared artifacts:

- transactional immutable Legacy publish and TLS installer (`prepare-cockpit-legacy.sh`) with exact-ingress DNS,
  retained-source identity and automatic prior-state restoration gates;
- canonical Nginx configuration retaining the independent MCP server;
- revision-locked, explicit-approval cutover with exact live-config backup and automatic smoke rollback;
- a two-phase deployment guard: formal-origin artifacts can only be staged; the gated cutover atomically changes the
  Next pointer, and any failed smoke restores both the prior Nginx config and prior pointer;
- exact-path rollback command and current runbook;
- M12 static artifact rollback receipt proving no database rollback is required.

No continuation action is scheduled. Keep `m13-20260904b` selected at `oc-next`; keep the existing Cockpit selected at
`oc`; do not create the fallback DNS or execute the dormant canonical scripts. A future change requires a new Founder
decision and fresh production preflight.
