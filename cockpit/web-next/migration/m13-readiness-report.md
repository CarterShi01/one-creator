# M13 canonical cutover readiness

- Checked: 2026-09-04 (Asia/Shanghai).
- `oc.enjoyapier.cloud`: HTTPS 200 at the Beijing public host; currently serves Legacy from `/var/www/oc-cockpit`.
- `oc-next.enjoyapier.cloud`: unified candidate `m12-20260904a` is HTTPS 200 at the same host; public desktop/mobile
  Firefox, API, deep link, PWA delivery and security headers passed. M8 remains retained for rollback.
- `oc-legacy.enjoyapier.cloud`: not resolvable in public DNS. This is a hard blocker for fallback HTTPS/smoke and
  therefore for the canonical switch.
- Founder canonical approval: not yet granted.

Prepared artifacts:

- isolated immutable Legacy publish and TLS installer (`prepare-cockpit-legacy.sh`);
- canonical Nginx configuration retaining the independent MCP server;
- revision-locked, explicit-approval cutover with exact live-config backup and automatic smoke rollback;
- exact-path rollback command and current runbook;
- M12 static artifact rollback receipt proving no database rollback is required.

Safe continuation is to publish the unified candidate to `oc-next`, verify it publicly and push its source/evidence.
Do not execute the canonical script until the DNS/HTTPS fallback passes and the Founder explicitly approves the switch.
