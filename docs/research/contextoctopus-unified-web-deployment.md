---
doc: research
title: "ContextOctopus Unified Web Deployment Receipt"
last_reconciled: "2026-11-06"
---

# ContextOctopus Unified Web Deployment Receipt

> ⚠️ **历史调研档**：本文是一次性部署回执，不是现行 runbook 或持续生产状态声明。

Date: 2026-10-28 UTC (2026-10-29 Asia/Shanghai)  
Repository: `CarterShi01/one-creator`  
Branch: `master`  
Public origin: `https://oc.enjoyapier.cloud`  
Canonical origin after filing: `https://contextoctopus.com`

## Outcome

ContextOctopus now has one public product entrance and one explicit application
entry on the same origin:

- `https://oc.enjoyapier.cloud/` is the English public website;
- `https://oc.enjoyapier.cloud/app` is the Cockpit admission and application
  entry;
- existing Cockpit query deep links, mobile routes, setup, handbook, PWA, and
  API routes remain owned by Cockpit;
- `/contextoctopus/` remains a compatibility copy of the website rather than a
  second product entrance.

The website and Cockpit are still independently built and released. Nginx
composes them through the checked-in route contract. This delivers one product
experience without turning public marketing and private operational state into
one coupled frontend bundle.

## Released code and immutable artifacts

The unified-entry sequence is recorded in these reviewable commits:

- `4662930d` — product research, user journeys, information architecture, route
  ownership, migration, and rollback design;
- `b9636266` — stable Cockpit `/app` entry and ContextOctopus product identity;
- `df57b3b5` — website-to-Cockpit handoff and unified edge composition;
- `34d29b09` — release revision resolution fix;
- `4c722b12` — isolated Cockpit release builds;
- `1d56b190` — automatic edge rollback when a public smoke check fails;
- `7db6a47b` — audited web toolchain and ownership-safe artifact export;
- `f3a6b131` — initial unified public release receipt;
- `09baf975` — removal of unavailable private-repository, documentation,
  setup, and email destinations from the public experience;
- `6c4eb873` — inline critical website styles and remove the render-blocking
  stylesheet request;
- `aeb7e2dc` — serve the public Web Manifest with its standard media type and
  make the release gate self-contained;
- `d9c61070` — keep Manifest icon resolution valid on both the temporary and
  canonical asset namespaces;
- `a666c9a4` — make both skip links transfer keyboard focus to main content;
- `2f9209c1` — remove the redundant Vite module-preload shim and its request;
- `1a8d7c92` — stop unpausable motion, mark decorative graphics correctly,
  and meet the 24 px minimum touch-target size;
- `3f07c5c0` — give the public and compatibility documents identical security
  headers, establish HSTS, and remove duplicate cache directives;
- `fed20364` — make the future canonical TLS host compose the same website and
  Cockpit includes without reintroducing an `/assets` collision;
- `54394447` — align the Cockpit Service Worker application-query allowlist
  with the edge so every historical deep link has the same offline owner;
- `dc217144` — keep installable-PWA ownership with Cockpit, remove the
  marketing Manifest request, and exclude the noindex Privacy page from the
  sitemap;
- `94b69dea` — require public-release tests to name the immutable revision under
  test and give the multi-surface public integration check a realistic 90 s
  network budget without removing any assertion;
- `aeec33bd` — separate the stable canonical document identity from the
  currently fetchable social-card origin so fallback-domain shares render while
  canonical TLS remains blocked.

At deployment time, local `master` and `origin/master` both resolved to:

```text
aeec33bd741ee20d0d3a35f944644e860c4b9992
```

The public edge points to these immutable releases:

```text
/var/www/contextoctopus/current
  -> releases/20261028T210829Z-aeec33bd741e

/var/www/oc-cockpit-next/current
  -> releases/54394447-20261028T205112Z
```

Earlier releases remain available. The deployment did not prune or overwrite
them.

## Effective route contract

| Request | Owner | Verified behavior |
| --- | --- | --- |
| `/` | Website | Public English homepage |
| `/?utm_*=...` | Website | Campaign parameters do not enter Cockpit |
| `/privacy.html` | Website | Public privacy notice |
| `/contextoctopus/...` | Website | Compatibility document and isolated assets |
| `/app` | Cockpit | Admission or resumed application |
| `/?v=...` | Cockpit | Historical desktop deep links preserved |
| `/api/auth/start?return_to=...` | Panel / WorkOS | Validated same-origin deep link enters the sole human login flow |
| `/api/auth/callback` | Panel / WorkOS | Verified identity becomes an Account session; no local password route |
| `/m` and `/m/...` | Cockpit | Existing mobile/PWA surface |
| `/setup` | Cockpit edge | Existing connection setup |
| `/handbook/...` | Cockpit | Existing handbook |
| `/manifest.webmanifest`, `/sw.js` | Cockpit | Existing installable application |
| `/api/...` | Panel API | Existing same-origin application API |

The public root does not inspect identity and does not request `/api/me`. A
returning user explicitly chooses `Open app`; an existing host-scoped session
is then reused by Cockpit.

## Edge installation and recovery material

The active Cockpit HTTPS server includes:

```text
include /etc/nginx/snippets/oc-cockpit-next-app.conf;
include /etc/nginx/snippets/contextoctopus-unified.conf;
```

The installer captured the exact pre-unification server before changing the
include:

```text
/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-unified
```

Deployment-time SHA-256 evidence:

```text
59c69334ec96cfb368ae3ba3571faf1ede6972913ce6e7c000d7ba4613e56fbf  oc-cockpit
7b9aa22ddcbc09debc3abc4ece78062e9425ccfcf3b591850fe23d1cc473de6e  oc-cockpit.pre-contextoctopus-unified
36ce84df45965c1825ca65b8b44abb36f1302dda090cb8c457b1532e1d25d83b  contextoctopus-unified.conf
```

`website/operations/install-unified-entry.sh` performs an Nginx syntax check
before reload. If syntax validation fails, it restores the exact backup. After
reload it checks the public homepage, `/app`, a historical query deep link, and
the Privacy page; any smoke failure invokes the checked-in rollback operation.

To deliberately restore Cockpit ownership of `/`, run from the repository:

```bash
cd website
./operations/rollback-unified-entry.sh
```

The rollback validates Nginx, reloads it, and confirms the Cockpit build marker
at the public root. It does not delete either product's immutable releases, so
the unified entry can be diagnosed and reinstalled without rebuilding.

A final read-only recovery rehearsal verified that the live site contains both
the Cockpit and unified-entry includes, while the exact backup contains the
Cockpit include and no unified-entry include. Both immutable release roots were
present, the rollback script passed shell parsing, and the production Nginx
configuration passed a privileged syntax check. The rehearsal did not switch
or reload the live route.

## Verification evidence

### Build and dependency gates

- website `npm ci`, dependency audit, Vite production build, and unified-entry
  contract check passed;
- the release contract also verifies the Manifest route/media type, relative
  icon scope, focusable skip targets, absence of unpausable motion, isolated
  assets, and the lack of redundant stylesheet or preload-shim artifacts;
- Cockpit dependency audit reports zero known vulnerabilities at `moderate` or
  higher after updating Storybook, Vite, Markdown-It, source-map-js, and
  brace-expansion resolution;
- Cockpit production build completed in a clean Node 24 container;
- the clean dependency image passed Cockpit lint, architecture boundaries, CSS
  token validation, and Storybook `10.6.5` production build;
- artifact export was verified as an ordinary deployment user and leaves no
  root-owned temporary release tree;
- the focused Cockpit UI contract set accounted for 83 passing scenarios after
  updating one stale owner-preview fixture to the current membership contract;
  no test was skipped, weakened, or deleted.
- after aligning offline deep-link ownership, Cockpit lint, architecture and
  CSS-token gates passed, as did all 17 focused core UI contracts; the website
  release gate now mechanically compares every edge application-query key with
  the Service Worker allowlist.
- the complete Cockpit accessibility suite passed all 52 desktop/mobile
  scenarios with no critical or serious axe violation, and the deployed
  public-release contract passed 2/2 in Firefox desktop and 390 x 844 mobile
  profiles against revision `54394447-20261028T205112Z`.

### Public route and security checks

- Nginx configuration validation and reload passed;
- all route-table entries above returned their expected owner and HTTP 200;
- public HTML and Cockpit HTML are not stored by clients;
- hashed website assets are served with a one-year immutable cache policy;
- the scoped Web Manifest is served as `application/manifest+json`; its
  relative SVG icon resolves correctly on the shared origin and remains valid
  after the canonical-domain cutover;
- the marketing document does not declare that compatibility Manifest:
  Cockpit alone owns the installable `/manifest.webmanifest`, and the sitemap
  contains only the indexable homepage rather than the noindex Privacy notice;
- OpenGraph and Twitter cards use the reachable
  `https://oc.enjoyapier.cloud/social-card.png` during the filing gate; the
  1200 x 630 PNG returned HTTP 200 and the canonical-cutover command has an
  explicit build-time switch back to the canonical image origin;
- the public root uses a same-origin CSP, denies framing, disables camera,
  microphone, and geolocation, establishes one-year host-only HSTS, and sends
  nosniff and strict referrer headers;
- `/contextoctopus/`, its explicit index, and its Privacy copy return the same
  document security policy as the public root; no reachable website copy falls
  back to the less-specific Cockpit policy or an empty policy;
- every advertised public destination was checked anonymously; the page no
  longer exposes the private source repository, an unavailable public-docs
  route, the agent-facing setup manual, or an email address without verified
  delivery;
- organization access is accurately labeled as an invitation-only private
  preview until a verified public contact route and open enrollment exist;
- `/app` retains Cockpit's same-origin, workbench-frame, PWA, and media policy;
- the previously deployed Omnigent return `/?omnigent_auth=complete` remains in
  the Cockpit compatibility allowlist, while the checked-in provider contract
  uses `/cockpit?omnigent_auth=complete` for future deployments.

### Real-browser review

The public release was reviewed with a real headless Chromium instance at
1440 x 1000 and 390 x 844:

- homepage layout, hierarchy, product explanation, pricing path, and control
  room visual were reviewed from screenshots;
- the `Open app` journey landed on the deployed Cockpit revision
  `54394447-20261028T205112Z`;
- browser Back restored the public page;
- no horizontal overflow appeared at either viewport;
- mobile navigation opened cleanly, Escape closed it, and focus returned to
  the menu button;
- both skip links moved focus to `MAIN#main`, not merely the URL fragment;
- every visible link and button met the 24 x 24 px WCAG 2.2 target minimum at
  the 390 px viewport;
- normal navigation produced no browser console errors or warnings;
- UTM navigation stayed public and made no application API requests;
- historical query routes reached Cockpit without losing their query;
- the legacy reset fragment reached the real recovery form and removed the
  sensitive fragment after consumption;
- with the deployed Service Worker controlling the browser, an offline
  `/?kind=team` navigation returned the explicit Cockpit offline document and
  preserved its URL, while an offline `/?utm_source=...` website navigation
  remained outside the Worker and produced the browser's ordinary network
  error; reconnecting restored the public homepage;
- the expert selector no longer rotates or animates indefinitely: Claude stays
  selected until the user deliberately chooses another agent, and the short
  handoff signal plays once;
- axe-core WCAG A/AA checks reported zero violations on desktop website,
  mobile website, and Cockpit admission. The website's one incomplete group
  consisted of decorative glyphs and illustration labels; manual computed-style
  review confirmed ratios of 14.57:1 for white expert labels on the dark panel,
  5.92:1 for muted copy on white, and 15.54:1 for ink on the coral tint.

The final cold public Lighthouse run made five total requests (the document and
four subresources), loaded one 1.93 kB interaction script, two self-hosted
fonts, no external stylesheet, and no render-blocking resource. It transferred
about 91 kB and scored 96 Performance, 100 Accessibility, 100 Best Practices,
and 100 SEO. Observed metrics were FCP 1.4 s, LCP 1.5 s, TBT 220 ms, and CLS
0.052 over a roughly 117 ms emulated RTT. The first public performance baseline
before stylesheet, preload, and duplicate-Manifest removal was 61, so the final
score is a material improvement rather than a selected local-only result. These
are rollout observations, not a cross-region performance guarantee.

Reviewed screenshots and browser traces remain under ignored
`output/playwright/` paths and are intentionally not committed.

## Canonical-domain status

The 2026-10-31 read-only follow-up, including real-browser identity routing,
mobile review, origin Host-header proof, and the current ICP/TLS blockers, is
recorded in
[`contextoctopus-public-entry-review-2026-10-31.md`](../evidence/contextoctopus-public-entry-review-2026-10-31.md).

`contextoctopus.com` and `www.contextoctopus.com` resolve to
`211.159.154.240`, the same public edge. At this deployment, HTTPS connections
to the canonical name were still reset by the cloud filing gate. The valid
fallback is `oc.enjoyapier.cloud`; `oc.enjoyapier.com` has no DNS record.

The website already declares the intended canonical origin. When filing and
certificate issuance are available, the route architecture does not change:

1. verify a public ACME probe reaches the origin;
2. issue and install the canonical root + `www` certificate;
3. install the canonical TLS server with both checked-in includes: the existing
   Cockpit application contract and the unified website entry contract;
4. retain `/contextoctopus/` as the website asset namespace so it cannot
   collide with Cockpit's `/assets/`; only the public host changes;
5. repeat the route, identity, mobile, accessibility, and rollback checks in
   this receipt;
6. retain the `.cloud` origin as a time-bounded redirect or operational
   fallback only after the canonical release is stable.

No product or repository merger is required for that domain cutover.
The canonical template and bootstrap smoke now enforce `/`, `/privacy.html`,
`/app`, a historical query deep link, and the `www` redirect before declaring
the cutover successful.
