# M13 canonical cutover readiness

- Checked: 2026-09-04 (Asia/Shanghai).
- `oc.enjoyapier.cloud`: HTTPS 200 at the Beijing public host; currently serves Legacy from `/var/www/oc-cockpit`.
- `oc-next.enjoyapier.cloud`: unified candidate `m12-20260904a` is HTTPS 200 at the same host; public desktop/mobile
  Firefox, API, deep link, PWA delivery and security headers passed. M8 remains retained for rollback.
- Formal-origin candidate `m13-20260904a` is staged at
  `/var/www/oc-cockpit-next/releases/m13-20260904a` with `index.html` SHA-256
  `fed84315b79c1a88b994c35b424bdcea2d77ad4f81584b36d3f38233143ff821`. It is compiled with
  `VITE_APP_ORIGIN=https://oc.enjoyapier.cloud` and
  `VITE_LEGACY_ORIGIN=https://oc-legacy.enjoyapier.cloud`. The public `current` pointer intentionally remains
  `releases/m12-20260904a` until the gated cutover.
- `oc-legacy.enjoyapier.cloud`: not resolvable in public DNS. This is a hard blocker for fallback HTTPS/smoke and
  therefore for the canonical switch.
- DNS authority is DNSPod (`crawfish.dnspod.net`, `jean.dnspod.net`). No DNSPod API credential or authenticated
  Tencent Cloud browser session is available on this machine, so no DNS mutation was attempted.
- Founder canonical approval: not yet granted.

Prepared artifacts:

- transactional immutable Legacy publish and TLS installer (`prepare-cockpit-legacy.sh`) with exact-ingress DNS,
  retained-source identity and automatic prior-state restoration gates;
- canonical Nginx configuration retaining the independent MCP server;
- revision-locked, explicit-approval cutover with exact live-config backup and automatic smoke rollback;
- a two-phase deployment guard: formal-origin artifacts can only be staged; the gated cutover atomically changes the
  Next pointer, and any failed smoke restores both the prior Nginx config and prior pointer;
- exact-path rollback command and current runbook;
- M12 static artifact rollback receipt proving no database rollback is required.

Safe continuation is to add the one DNSPod A record, run the prepared Legacy TLS installer, and verify the rollback
origin. Do not execute the canonical script until that DNS/HTTPS fallback passes and the Founder explicitly approves
the switch.
