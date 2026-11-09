# Official Personal release host

Status: the historical Personal `0.1.0-rc.1` static files may remain online,
but the current installer rejects their external registry references and old CI
signature. They are not an install offer. A new release is available only after
the official OCI registry, OC-owned signature and public verification pass.

The initial public base is the already reviewed
`https://oc.enjoyapier.cloud/releases`. The future
`https://releases.contextoctopus.com` origin will serve the same bytes and
layout after that domain exists; it is not a second protocol or service. The
release host owns no Account, Plan, Instance or customer data. Each Personal
version is one immutable directory on disk:

```text
/personal/<semver>/
  publication.json
  contextoctopus-installer-<semver>
  contextoctopus-installer-<semver>.sha256
  contextoctopus-personal-<semver>.tar.gz
  contextoctopus-personal-<semver>.tar.gz.sha256
```

There is deliberately no mutable `latest` URL. Home receives the exact
installer URL, installer SHA-256, release URL and version from the reviewed
publication receipt. It exposes local and existing-server installation only
after every digest-pinned OCI image is anonymously retrievable. Marketplace is
an independent requirement for the recommended-cloud option only.

All customer image references use
`oc.enjoyapier.cloud/contextoctopus/{personal,mirror}/...@sha256:...`. The
Distribution v2 endpoint is public read-only. Registry writes are possible only
through an operator SSH tunnel to the host's loopback listener.

## Official Home service

`official-home.compose.yaml` runs the official Home as its own Compose project
on `127.0.0.1:18787`, with a separate storage root from every private OC. Its
target image is the official identity service
([`official/identity`](../../official/identity/README.md): WorkOS sign-in, Home
account, claims/activation, preview billing and identity-handoff issuing).
Production still runs the legacy Panel image taken from a Personal publication;
the Compose environment is a superset that serves both images. The controlled
release build now publishes `contextoctopus/official/identity` separately, and
`publish-personal-offer.sh` requires that exact digest as its third argument,
proves anonymous retrieval, and cuts Home over with rollback protection. The official site's Nginx snippets in `official/site/operations/` proxy
`/api/` to that port. It never calls an Instance's OC App and never sets an
Instance cookie; "open Workspace" redirects to `<instance>/v1/auth/start`.

## Trust and mutation boundary

`deployment/release_host.py` is a standard-library-only producer and receiver.
The receiver accepts a bounded tar stream, rejects links, traversal, duplicate
or extra files, validates the inner Personal archive and portable checksum
files, then atomically renames one version into place. A retry with identical
bytes succeeds; a retry with different bytes is rejected. Existing versions
are never deleted or replaced.

The restricted SSH publication key must be dedicated to this one purpose. The checked-in host installer
creates `contextoctopus-release` and writes an OpenSSH `authorized_keys` entry
with `restrict` plus a forced command. The key cannot request a PTY, forward a
port, select another command or obtain an interactive shell. The account owns
only `/var/www/contextoctopus-releases`; the reviewed receiver remains
root-owned.

## One-time host preparation

After the operator has generated a dedicated Ed25519 key pair, the existing
public edge can be prepared end to end with:

```bash
CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES \
  deployment/official/install-fallback-edge.sh \
  /absolute/path/to/contextoctopus-release-publisher.pub
```

This uses the established Docker-mediated host administration path, retains an
exact Nginx backup, installs the restricted receiver and the loopback-only OCI
registry, and adds `/releases/` plus public read-only `/v2/` routes to the
existing `oc.enjoyapier.cloud` TLS server. It rolls
the Nginx site back if validation or public smoke checks fail. The lower-level
`install-host.sh` remains available to a root operator on a new host.

Store the restricted publisher private key and pinned `known_hosts` only on the
controlled deployment machine. They are not GitHub secrets. The separate
Ed25519 product signing key defaults to
`/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem`,
must be mode `0600`, and requires an offline encrypted backup.

`oc.enjoyapier.cloud.nginx.conf` is the active shared-edge snippet. The future
dedicated-site template remains `releases.contextoctopus.com.nginx.conf`;
certificate issuance and its enablement remain separate reviewed operations.

`official-home.site.nginx.conf` is the complete official-plane site. It owns
only `oc.enjoyapier.cloud`; it must not contain a customer center hostname or
proxy to a customer center. A customer cloud deployment terminates its own DNS
and TLS on that customer's machine. Historical `mcp.enjoyapier.cloud` and
`studio.enjoyapier.cloud` relays are not part of the release-host contract.

## Publication and acceptance

`.github/workflows/release.yml` is source verification only and has no formal
release authority. `build-official-release.sh` runs on the controlled deployment
machine, requires clean master, builds/mirrors all images, signs the release
with the OC-owned key and produces one deterministic publication package.
Static publication remains a separate explicit mutation through the forced SSH
receiver.

With an SSH tunnel from local `127.0.0.1:5500` to the release host's
`127.0.0.1:5000`, build one retained candidate with:

```bash
CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES \
CONTEXTOCTOPUS_RECOVERY_TESTED_AT=<approved-UTC-evidence-time> \
CONTEXTOCTOPUS_PUSH_REGISTRY=127.0.0.1:5500 \
deployment/official/build-official-release.sh <semver>
```

The build retains the exact Home image reference in
`dist/official/<semver>/official-home-image.txt`. After static publication,
publish the offer and perform the guarded Home cutover with:

```bash
CONTEXTOCTOPUS_PUBLISH_PERSONAL_OFFER=YES \
deployment/official/publish-personal-offer.sh \
  <publication-receipt.json> <publication-package.tar.gz> \
  "$(cat dist/official/<semver>/official-home-image.txt)"
```

Set `CONTEXTOCTOPUS_PUBLISH_RELEASE_FILES=YES` only after the publisher SSH
environment required by `publish-package.sh` is present and the candidate has
been reviewed.

Before Home is unlocked, independently retrieve all five URLs below
`https://oc.enjoyapier.cloud/releases/personal/<version>/` over public HTTPS,
reject redirects, verify the two checksum files and compare the bytes with the
locally retained package. Then verify `release.signature.json` against the
pinned ContextOctopus public key. Prove
that the launcher image and every image in `release.json` are anonymously
readable at the exact digest. The Marketplace URL is independent; static and
OCI publication do not imply that the provider image passed live acceptance.

The byte and response-policy comparison is executable rather than a manual
check:

```bash
python3 deployment/release_host.py verify-publication \
  --receipt /absolute/path/to/contextoctopus-publication-<version>.receipt.json \
  --package /absolute/path/to/contextoctopus-publication-<version>.tar.gz
```

It refuses redirects and requires HTTP 200, the exact retained bytes,
`public, max-age=31536000, immutable`, HSTS and `nosniff` for all five files.

The anonymous image proof deliberately bypasses ambient registry credentials:

```bash
python3 deployment/public_oci.py \
  --publication-package /absolute/path/to/contextoctopus-publication-<version>.tar.gz
```

It accesses only `oc.enjoyapier.cloud` and requires the registry's
`Docker-Content-Digest` to equal every
signed reference. `deployment/official/publish-personal-offer.sh` runs both
verifiers before opening SSH or changing production Home configuration.

Run the complete offline acceptance with:

```bash
uv run --frozen python deployment/tests/selftest_release_host.py
uv run --frozen python deployment/tests/selftest_public_oci.py
```
