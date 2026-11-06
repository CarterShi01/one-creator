# ContextOctopus website

Public English marketing website for ContextOctopus. This package is
independently deployable and does not import or modify the signed-in Cockpit.

## Local development

```bash
npm install
cp .env.example .env.local
npm run dev
```

Production build:

```bash
npm run build
npm run preview
```

The complete shared-origin release gate uses the production asset namespace:

```bash
npm run verify
```

The generated site is entirely static. `dist/` is disposable build output and
must not be committed.

The public website deliberately does not declare an installable Web Manifest.
Cockpit owns the product PWA at `/manifest.webmanifest`; the website's scoped
Manifest file remains only as a compatibility asset for older releases.

## Configuration

All public destinations are configured at build time:

| Variable | Purpose |
| --- | --- |
| `VITE_PRIMARY_LABEL` | Primary action copy, for example `Get started` or `Join the personal alpha` |
| `VITE_PRIMARY_URL` | New-user destination; defaults to `/console?intent=create-cockpit` |
| `VITE_CONSOLE_URL` | Returning-account destination; defaults to `/console` |
| `VITE_CANONICAL_URL` | Client-side canonical-link origin for standalone builds |
| `VITE_BASE_PATH` | Asset base: `/contextoctopus/` for the unified product or `./` for a relocatable disaster-recovery build |
| `VITE_SOCIAL_IMAGE_URL` | Absolute share-card URL; defaults to the reachable `.cloud` fallback during filing |

Vite embeds these values in the public bundle. Never put credentials or
private service URLs in this file.

The build inlines the single small shared stylesheet into both HTML documents.
This removes one render-blocking round trip on a high-latency public edge. The
website CSP therefore permits inline styles, while scripts remain restricted to
same-origin files. Hashed JavaScript and font assets retain immutable caching.

## Launch checklist

- Confirm every advertised integration against the current product release.
- Choose the honest primary action based on onboarding readiness.
- Add a verified public contact route before open commercial enrollment.
- Review the privacy notice and product terms with counsel before a commercial
  launch.
- Point `contextoctopus.com` to the static `dist/` output and keep the product
  at the configured app URL.

## Production deployment

The current production shape is deliberately small: public-edge Nginx serves
immutable Website assets, while the application build serves the official
Console at `/console` and the private workspace at `/cockpit`. No Website Node
process runs in production. The three surfaces share one product origin and
route contract, not one responsibility or data boundary.

For the existing public-edge host:

```bash
# Build and publish a new release. On the current shared origin its assets use
# /contextoctopus/ so they cannot collide with Cockpit's /assets/ namespace.
./operations/deploy-static.sh

# Run once after DNS and the filing gate allow public TLS. This installs the
# canonical website + Cockpit route composition and obtains the root + www
# certificate.
./operations/bootstrap-edge.sh
```

For the canonical cutover, publish the same site immediately before bootstrap
with `VITE_SOCIAL_IMAGE_URL=https://contextoctopus.com/social-card.png`. The
canonical document URL is already stable; this variable only keeps share-card
fetches reachable while canonical TLS is blocked.

Set `CONTEXTOCTOPUS_DEPLOY_HOST` when the SSH alias differs from
`beijing-idea-factory`. The publisher retains prior releases under
`/var/www/contextoctopus/releases/`; rollback is an explicit repoint of
`/var/www/contextoctopus/current` followed by public smoke checks. It never
prunes releases or changes another Nginx site.

Production acceptance checks:

```bash
curl -fsSIL https://contextoctopus.com/
curl -fsSIL https://www.contextoctopus.com/
curl -fsS https://contextoctopus.com/privacy.html >/dev/null
```

### Unified product entry on the current origin

While the canonical domain is blocked by its filing gate, the complete product
uses `https://oc.enjoyapier.cloud` as one public origin:

- `/` is the public ContextOctopus website;
- `/console` is the official Account, Plan, Component and Cockpit-management
  entry;
- `/cockpit` is the private workspace entry;
- `/app` is a legacy redirect to `/console`;
- existing `/?v=...`, `/m`, `/setup`, `/handbook`, and `/api` routes remain
  Cockpit-owned;
- `/contextoctopus/` remains a transition alias and static asset namespace.

Install the checked-in, reversible composition only after publishing a Website
release and an application release that understands `/console` and `/cockpit`:

```bash
./operations/deploy-static.sh
./operations/install-unified-entry.sh
```

The installer takes one exact pre-unification Nginx backup, validates the full
host configuration before reload, and runs public website/app/deep-link smoke
checks. Roll back the route composition without rebuilding either product:

```bash
./operations/rollback-unified-entry.sh
```

The current product decision, user journeys, security boundary, and rollout
sequence are recorded in
[`../docs/briefs/contextoctopus-website-console-cockpit-design.md`](../docs/briefs/contextoctopus-website-console-cockpit-design.md).
The older unified-Web document remains implementation history, not the current
route contract.

### Temporary Cockpit-origin fallback

The older fallback-only mode remains available for disaster recovery or a
pre-unification environment. It publishes the website below the existing
Cockpit origin without changing Cockpit's root or APIs:

```bash
VITE_BASE_PATH=./ ./operations/deploy-static.sh
./operations/install-fallback-path.sh
```

This exposes only `https://oc.enjoyapier.cloud/contextoctopus/`. It is a legacy
transition mechanism, not the current information architecture. The fallback
installer keeps one exact pre-change Nginx backup and restores it if validation
fails. The relative build also remains coherent if the canonical HTTP origin is
intermittently reachable while filing is pending. Once the canonical domain is
available—or the marketing and signed-in product are deliberately unified—the
temporary include should be removed and a root-base release published again.

The implementation and acceptance criteria are recorded in
[`../docs/research/contextoctopus-website-v1-plan.md`](../docs/research/contextoctopus-website-v1-plan.md).
