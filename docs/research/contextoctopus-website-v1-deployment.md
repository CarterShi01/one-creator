---
doc: research
title: "ContextOctopus Website V1 Deployment Receipt"
last_reconciled: "2026-11-06"
---

# ContextOctopus Website V1 Deployment Receipt

> ⚠️ **历史调研档**：本文是 Website V1 的一次性部署回执，不是现行生产状态声明。

> Superseded on 2026-10-28 UTC by
> `docs/research/contextoctopus-unified-web-deployment.md`. The isolated
> `/contextoctopus/` release remains available as a compatibility route, but
> the public root is now the website and Cockpit's stable entry is `/app`.

Date: 2026-10-28 UTC (2026-10-29 Asia/Shanghai)
Repository: `CarterShi01/one-creator`
Branch: `master`

## Outcome

The English ContextOctopus V1 website is built and publicly available at:

> https://oc.enjoyapier.cloud/contextoctopus/

This is a temporary route below the existing Cockpit origin. Cockpit remains at
`https://oc.enjoyapier.cloud/`; its root document, API, authentication, and
existing asset locations were not replaced.

The intended canonical origin remains `https://contextoctopus.com/`. Its root
and `www` A records resolve to `211.159.154.240`, but canonical TLS could not be
issued during this rollout because the Tencent/DNSPod filing gateway intercepted
the public ACME HTTP challenge path.

## Released code

The V1 sequence was kept in four reviewable commits:

- `ffffb8e1` — initial English website, design plan, and isolated deployment
  operations;
- `78ad207a` — Vite security update and audit-gated release build;
- `d5da1317` — removable Cockpit-origin fallback route;
- `93fc3629` — relocatable fallback assets.

The public edge currently points to immutable release:

```text
/var/www/contextoctopus/current
  -> releases/20261028T185519Z-93fc3629e473
```

Earlier releases remain present for explicit rollback. No automatic pruning was
performed.

## Edge changes

The rollout created only ContextOctopus-owned static and Nginx material plus one
temporary include in the existing Cockpit HTTPS server:

- `/var/www/contextoctopus/releases/`
- `/var/www/contextoctopus/current`
- `/etc/nginx/sites-available/contextoctopus`
- `/etc/nginx/sites-enabled/contextoctopus`
- `/etc/nginx/snippets/contextoctopus-fallback.conf`
- one include of that snippet in `/etc/nginx/sites-available/oc-cockpit`
- exact pre-change backup
  `/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-fallback`

The canonical ContextOctopus site currently serves HTTP and the ACME webroot.
No `contextoctopus.com` certificate exists, so its TLS configuration was not
activated.

## Verification evidence

The following passed against the public route after the final release:

- Nginx configuration test and reload;
- HTTP 200 for the homepage, Privacy page, JavaScript, CSS, fonts, favicon, and
  manifest;
- canonical trailing-slash redirect for the temporary path, no-cache HTML, and
  one-year caching plus gzip for hashed assets;
- real Chromium review at 1440px and 390px;
- no horizontal overflow;
- zero browser console errors or warnings;
- axe-core `4.14.0`: zero accessibility violations and 43 rule groups passed
  at both 1440px and 390px; remaining manual-review items are decorative
  glyphs or intentionally overlapped illustration labels;
- mobile navigation and Agent handoff controls remain keyboard/reader named;
- Cockpit root still returns its original Chinese Cockpit document and build
  revision;
- dependency audit: zero known vulnerabilities;
- production build: Vite `8.3.5`, successful.

A fresh headless Chromium navigation from the development host observed seven
subresources, approximately 100 KiB transferred / 124 KiB decoded, 160 ms TTFB,
and no runtime console errors. These are deployment observations, not a general
performance guarantee across user networks.

The reviewed screenshots are local artifacts under `output/playwright/` and are
intentionally not committed.

## Canonical-domain blocker

Public requests to the exact ACME path were redirected to:

```text
https://dnspod.qcloud.com/static/webblock.html?d=contextoctopus.com
```

The origin Nginx returned the expected challenge body when addressed locally,
and public resolvers returned the correct A record. The blocker is therefore the
cloud filing gate, not DNS record shape, Nginx routing, or Certbot webroot
placement. Repeated certificate requests should wait until the filing gate is
cleared.

## Cutover after filing

1. Confirm the public ACME probe path reaches the origin without a DNSPod
   redirect.
2. Publish a canonical release with `VITE_BASE_PATH=/`.
3. Run `website/operations/bootstrap-edge.sh` to issue the root + `www`
   certificate and install the checked-in TLS site.
4. Review the canonical HTTPS origin on desktop and mobile.
5. Restore the exact pre-fallback Cockpit Nginx file, run `nginx -t`, reload,
   and confirm the Cockpit root still works.
6. Keep this receipt and the last fallback release until canonical monitoring is
   clean.

The next product-level integration may deliberately replace this split with one
homepage and one signed-in application flow. That work should supersede the
temporary include through an explicit information-architecture and route
decision, not by silently reusing this fallback.
