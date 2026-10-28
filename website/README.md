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

The generated site is entirely static. `dist/` is disposable build output and
must not be committed.

## Configuration

All public destinations are configured at build time:

| Variable | Purpose |
| --- | --- |
| `VITE_PRIMARY_LABEL` | Primary action copy, for example `Start free` or `Join the personal alpha` |
| `VITE_PRIMARY_URL` | Primary action destination |
| `VITE_APP_URL` | Sign-in/application destination |
| `VITE_DOCS_URL` | Documentation destination |
| `VITE_GITHUB_URL` | Public source destination |
| `VITE_CONTACT_URL` | Organization contact destination |
| `VITE_CANONICAL_URL` | Public website origin used for canonical and social metadata |

Vite embeds these values in the public bundle. Never put credentials or
private service URLs in this file.

## Launch checklist

- Confirm every advertised integration against the current product release.
- Choose the honest primary action based on onboarding readiness.
- Replace the contact address after the domain mailbox exists.
- Review the privacy notice and product terms with counsel before a commercial
  launch.
- Point `contextoctopus.com` to the static `dist/` output and keep the product
  at the configured app URL.

## Production deployment

The current production shape is deliberately small: the public-edge Nginx
serves immutable static releases, while the signed-in product remains at its
own application origin. No website Node process runs in production.

For the existing public-edge host:

```bash
# Build and publish a new release. This only moves the website's current link.
./operations/deploy-static.sh

# Run once after DNS points both names to the edge. This installs an isolated
# Nginx site and obtains the contextoctopus.com + www certificate.
./operations/bootstrap-edge.sh
```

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

The implementation and acceptance criteria are recorded in
[`../docs/work/contextoctopus-website-v1-plan.md`](../docs/work/contextoctopus-website-v1-plan.md).
