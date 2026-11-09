# ContextOctopus Personal deployment

This directory owns the lifecycle of one user-controlled, local-first OC
Instance. The terminal product contract is
[Local-first Personal product](../docs/design/50-delivery/local-first-personal-product.md);
the active delivery work is tracked in the
[execution plan](../docs/briefs/contextoctopus-local-first-personal-delivery-execution-plan.md).

## Two placements

- **This computer (default).** The desktop application ships the whole center
  as a bundled runtime — no Docker, WSL, Nginx, PostgreSQL or PHP. See
  [`native/`](native/__init__.py): `python -m deployment.native
  {create,start,stop,status,doctor,owner-continue,backup,restore,uninstall}`,
  the bundle builder `native/build_bundle.py`, and the
  [plan](../docs/briefs/local-native-runtime-plan.md) /
  [handoff](../docs/briefs/local-native-runtime-handoff.md).
- **A Linux server (frozen).** The signed container release under
  [`server/`](server/README.md), described below. It keeps Kanboard as its Work
  store (`OC_WORK_STORE=kanboard`) until its own migration.

## Product boundary

A user downloads one signed product from the official website and chooses one
of two actions:

- **Start this OC** installs the writable center on the selected machine.
- **Connect to an existing OC** joins a center without creating another one.

The complete frontend, backend, engines, and private data run on that private
Instance. The official website provides acquisition, updates, identity,
pairing, and Plan metadata; it is not a customer Workspace or data plane.

The initial Personal release is one eight-service product:

1. Edge
2. OC App
3. Kanboard
4. Omnigent Server
5. Omnigent PostgreSQL
6. Prefect Server
7. Prefect PostgreSQL
8. Automation Worker

Edge serves the web build and forwards the one human API (OC App `/v1`, browser
session cookie), MCP and distribution paths to OC App; there is no separate
Node BFF. Only Edge (`127.0.0.1:8787`) and the private Workbench
(`127.0.0.1:6767`) are published by Compose, both on loopback. A remote
placement's existing HTTPS ingress proxies to those exact surfaces.
OC App, Kanboard, Prefect, Omnigent PostgreSQL, and workload credentials stay
private. The person sees one OC Account; generated database, OIDC, Kanboard,
and workload credentials are machine secrets, not additional accounts.

Base Personal uses the owned local filesystem content store and bounded text
search. It requires no model, embedding key, vector dimension, OpenViking, or
Hermes. OpenViking is an optional future capability. Hermes is outside the
source, image, Compose, recovery, and publication boundary.

## Customer acquisition

Customer installation is served only by the official origin:

```text
https://oc.enjoyapier.cloud/install.sh
https://oc.enjoyapier.cloud/server/catalog.json
https://oc.enjoyapier.cloud/releases/personal/<version>/...
https://oc.enjoyapier.cloud/v2/...
```

The customer path has no GitHub Releases, Actions artifacts, GHCR, source
checkout, mutable image tag, or public SSH dependency. The installer verifies
the fixed OC Ed25519 release key, closed archive inventory, file hashes, and
official-registry image digests before mutation.

Heavy builds run on the owned build/deployment machine. The Beijing release
host receives a closed publication package through the existing private SSH
bridge and forced command. Public port 22 is not part of acquisition.

## Lifecycle CLI

Commands are plan-only unless `--apply` is explicitly present. The packaged
installer contains this same lifecycle client; customers do not need a source
checkout.

```bash
python3 deployment/contextoctopus.py plan --target local
python3 deployment/contextoctopus.py plan --target existing-server \
  --instance-root /opt/contextoctopus

python3 deployment/contextoctopus.py doctor --target existing-server \
  --instance-root /opt/contextoctopus --release-dir /path/to/release --json

python3 deployment/contextoctopus.py install --target existing-server \
  --instance-root /opt/contextoctopus \
  --release-url https://oc.enjoyapier.cloud/releases/personal/<version>/contextoctopus-personal-<version>.tar.gz \
  --official-home https://oc.enjoyapier.cloud \
  --private-public-origin https://my-oc.example.com --apply

python3 deployment/contextoctopus.py status \
  --instance-root /opt/contextoctopus --json
python3 deployment/contextoctopus.py finish-setup \
  --instance-root /opt/contextoctopus --no-open-browser --apply
python3 deployment/contextoctopus.py connection --target existing-server \
  --instance-root /opt/contextoctopus

python3 deployment/contextoctopus.py migrate-origin \
  --instance-root /opt/contextoctopus \
  --private-public-origin https://my-oc.example.com \
  --workbench-public-origin https://my-studio.example.com
# After DNS, trusted TLS, and both public health probes are ready:
python3 deployment/contextoctopus.py migrate-origin \
  --instance-root /opt/contextoctopus \
  --private-public-origin https://my-oc.example.com \
  --workbench-public-origin https://my-studio.example.com --apply

python3 deployment/contextoctopus.py backup \
  --instance-root /opt/contextoctopus --apply
python3 deployment/contextoctopus.py restore \
  --instance-root /opt/contextoctopus \
  --backup-evidence /opt/contextoctopus/state/receipts/snapshot-<operation>.json \
  --apply

python3 deployment/contextoctopus.py update \
  --instance-root /opt/contextoctopus \
  --release-dir /path/to/new-release \
  --backup-evidence /opt/contextoctopus/state/receipts/snapshot-<operation>.json
python3 deployment/contextoctopus.py rollback \
  --instance-root /opt/contextoctopus
python3 deployment/contextoctopus.py diagnostics \
  --instance-root /opt/contextoctopus --json
```

`backup --apply` stops and proves all nine services stopped, captures the
complete persistent data/config/identity set with the networkless helper in the
pinned OC App image, verifies the archive, and resumes the exact release.
`restore --apply` verifies instance/release identity and archive bytes, stops
the whole product, atomically swaps the data root, retains the previous root
for rollback, and resumes all nine services. No per-engine recovery prompt or
user-managed recovery credential exists in the base path.

`finish-setup` resumes the one Account/Owner handoff after interruption.
`connection` returns the non-secret Windows/macOS connection card for a ready
center. Joining clients need the private HTTPS origin and the same OC Account,
not Docker, SSH, a database credential, or an Agent token.
`migrate-origin` coordinates the private Workspace host, Workbench host, and
OC host allowlist. The apply path first requires the new public DNS/TLS health
probes, atomically rewrites canonical configuration, reconciles the current
signed release, and restores the previous origins if readiness fails.

## Release invariants

- exactly nine reviewed services and seven unique digest-pinned images;
- official registry references only in the signed customer release;
- exactly two loopback published surfaces and no public database/internal API;
- one closed six-field placement-derived user configuration;
- generated owner-private runtime secrets and storage roots;
- no build contexts, host namespaces, devices, privileged containers,
  arbitrary hooks, shell lifecycle commands, or broad host cleanup;
- local Docker daemon only (`DOCKER_HOST` and `DOCKER_CONTEXT` are ignored);
- signed immutable release, current/previous pointers, and dry-first lifecycle;
- whole-instance snapshots before update or destructive retirement; and
- official/private planes remain independently deployable when colocated.

## Verification

From the repository root:

```bash
.venv/bin/python -B deployment/tests/selftest_deployment.py
.venv/bin/python -B deployment/tests/selftest_public_oci.py
.venv/bin/python -B deployment/tests/selftest_release_host.py
.venv/bin/python -B deployment/tests/check_product_staging.py \
  --contexture-source vendor/contexture \
  --receipts-directory /tmp/contextoctopus-product-receipts \
  --deployment-suite
python3 deployment/personal_image.py
python3 -m pytest -q deployment/tests/test_personal_snapshot.py
```

The public official/site/catalog remains fail-closed until an actual signed RC has
passed official-origin installation and Linux acceptance. Windows/macOS are not
called stable until the real signed/notarized packages and joined-client path
have independent evidence.
