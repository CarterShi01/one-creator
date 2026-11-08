# M12 security and supply-chain report

- Evaluated: 2026-09-04 (Asia/Shanghai).
- `npm audit --offline` reports 0 info/low/moderate/high/critical findings across 327 installed production/development
  packages; the production closure contains 25 package components in the generated CycloneDX SBOM.
- The tracked-file high-confidence scan reports no private-key, AWS, GitHub, Slack or Google credential signature.
- `migration/sbom.cdx.json` and `migration/third-party-notices.md` are generated from the lockfile; unknown production
  license metadata fails generation.
- The final Nginx policy pins same-origin scripts/workers/manifest/API, the exact Omnigent frame origin, no objects,
  same-origin framing, strict referrer, nosniff and denied camera/microphone/geolocation. Service Worker updates are
  no-store and its scope is explicit.
- Account sessions remain HttpOnly, Secure in production and SameSite=Strict. Browser fetches use same-origin
  credentials; Nginx opens no CORS origin, and the Gateway strips browser authorization/cookie headers before the
  private upstream. SameSite plus same-origin mutation endpoints provide the current CSRF boundary.
- The Service Worker never reads or caches `/api/*`. One-time admission material is rendered once and is not stored in
  Zustand/localStorage. Provider URLs reject credentials and same-origin confusion; iframe permissions and sandbox are
  explicit. Desk readers use bounded server paths/byte budgets and browser downloads use server-supplied bytes with a
  local suggested filename.

Native plugin/permission checks are not claimed: Capacitor/iOS and Tauri/Windows are deferred and absent under
ADR-0131. Registry-online audit was unavailable during this run; the locally cached npm advisory database was green,
so the public-host deployment gate must repeat the online audit when registry access is available.
