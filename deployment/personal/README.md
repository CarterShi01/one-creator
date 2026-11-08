# Personal release inputs

This directory is the immutable build boundary for the self-hosted Personal
product. It contains the reviewed Compose, configuration schema, Dockerfiles,
and Edge routing used by a signed release; it is not an operator checkout.

The Compose project contains eight services:

- `edge` serves the static web build and forwards the OC App human API
  (`/v1`, with the browser session cookie), MCP, and the generated machine
  routes to `oc-app`, which owns the browser session, identity handoff,
  desktop sign-in, the Workbench OIDC provider, and the domain;
- `kanboard` owns the initial Work persistence adapter;
- `omnigent-server` and `omnigent-postgres` provide the private Workbench;
- `prefect-server` and `prefect-postgres` provide orchestration; and
- `work-automation` executes product-owned flows.

There are six unique images because PostgreSQL is shared by two services and
the automation image is shared by the Prefect server and worker. Every signed
release reference is an exact digest under the official website registry.

Edge routing (`nginx.conf.template`, `oc-app-human-proxy.conf` for the cookie-carrying
`/v1/` proxy, `oc-app-proxy.conf` for machine routes generated from
`public-surface.generated.ts`): `/api/setup` is the only remaining `/api/` path
(served by OC App distribution); every other `/api/*` returns 404 because there is
no Node Panel. The Workbench signs in through OC App's OIDC provider with issuer
`<origin>/v1/oidc`. Maintenance, rollback and restore still recognise an older
installed release that carried a `panel` service and image.

Only loopback Edge `8787` and Workbench `6767` are published. All other ports,
service credentials, databases, and machine identities stay inside the private
Instance. Remote HTTPS ingress is a separate host-owned boundary and proxies
only those surfaces.

The base content adapter is the owned local filesystem store. The six-field
user configuration contains placement-derived origins, allowed hosts, cookie
policy, and the official identity handoff key. It contains no model, embedding,
vector, OpenViking, Hermes, database, Kanboard, Prefect, Omnigent, or OIDC
credential. First run generates all machine secrets and persistent roots.

`oc-app.Dockerfile` and `installer.Dockerfile` use the reviewed source selector.
The installer inherits the OC App payload and adds only lifecycle modules, so
the same file is never claimed by two artifact inventories. The OC App image
also embeds the stdlib-only networkless snapshot helper used to read and restore
provider-owned PostgreSQL files without host-root scripts.

Build and inspect local candidates:

```bash
python3 deployment/personal_image.py
docker build -f deployment/personal/oc-app.Dockerfile \
  --build-arg SOURCE_REVISION="$(git rev-parse HEAD)" \
  -t contextoctopus-personal-oc-app:verify .
docker build -f deployment/personal/installer.Dockerfile \
  --build-arg OC_APP_IMAGE=contextoctopus-personal-oc-app:verify \
  --build-arg SOURCE_REVISION="$(git rev-parse HEAD)" \
  -t contextoctopus-personal-installer:verify .
```

The controlled release builder creates the full amd64/arm64 image set, mirrors
third-party images into the official registry, signs the Personal archive and
installer, and emits the closed website publication package. GitHub and GHCR
are not customer distribution channels.

Canonical design: [Local-first Personal product](../../docs/design/50-delivery/local-first-personal-product.md).
