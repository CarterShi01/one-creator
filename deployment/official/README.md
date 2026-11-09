# Official release host and official Home

The OC provider's own infrastructure: where signed runtime releases are
published, and the official Home (account, membership, Instance claim). It
holds no customer Workspace data and is never in a customer's network path.

## What a release is

One immutable directory of public bytes per version:

```text
https://oc.enjoyapier.cloud/releases/native/<semver>/
  release.json                               manifest: version, release id, source revision, artifacts
  release.json.sig                           Ed25519 signature by the OC release key
  oc-runtime-<semver>-linux-x86_64.tar.gz    the runtime a Linux server installs
  oc-runtime-<semver>-linux-arm64.tar.gz
```

There is no mutable `latest`, no container image and no registry. The archive
is the same bundle the desktop installers embed
([`deployment/native`](../README.md)). `install.sh` on the official site pins
the exact archive checksums of one release; the server updater verifies the
manifest signature against the public key pinned in
`deployment/native/release.py` before downloading anything else.

## Trust and mutation boundary

`deployment/release_host.py` is a standard-library-only producer and receiver.
The receiver accepts one bounded tar stream over a dedicated SSH key restricted
to a forced command, rejects links, traversal and unknown members, checks every
artifact against the manifest, then atomically renames the version into place.
Identical bytes may be sent again; different bytes for a published version are
refused; nothing is ever deleted or replaced.

`install-host.sh` creates the `contextoctopus-release` account, whose
`authorized_keys` entry carries `restrict` plus the forced command. The account
owns only `/var/www/contextoctopus-releases`; the receiver stays root-owned.

The restricted publisher key and pinned `known_hosts` live only on the
controlled release machine, as does the separate Ed25519 product signing key
(default `/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem`,
mode `0600`, with an offline encrypted backup). None of them is a CI secret.

## One-time host preparation

```bash
CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES \
  deployment/official/install-fallback-edge.sh /absolute/path/to/contextoctopus-release-publisher.pub
```

Installs the receiver and adds the `/releases/` route to the existing
`oc.enjoyapier.cloud` TLS server (`oc.enjoyapier.cloud.nginx.conf`), keeping an
exact Nginx backup and rolling back if validation or the public smoke check
fails. `releases.contextoctopus.com.nginx.conf` is the template for a future
dedicated release origin serving the same bytes.

## Publishing a release

On the controlled release machine, from a clean `master`:

```bash
# 1. Build both Linux bundles, package, sign, pack the publication.
CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES \
  deployment/official/build-official-release.sh <semver>

# 2. Send it to the release host (needs the RELEASE_PUBLISH_* environment).
CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE=YES \
RELEASE_PUBLICATION_PACKAGE_PATH=$PWD/dist/official/<semver>/publication.tar \
RELEASE_PUBLICATION_RECEIPT_PATH=$PWD/dist/official/<semver>/receipt.json \
  deployment/official/publish-package.sh

# 3. Re-download every public file anonymously, compare with the package, and
#    produce the official site's Linux entry (install.sh + catalog.json).
deployment/official/publish-personal-offer.sh \
  dist/official/<semver>/receipt.json dist/official/<semver>/publication.tar
```

Step 3 refuses redirects and requires HTTP 200, the exact bytes,
`Cache-Control: … immutable`, HSTS and `nosniff` for all four files. It changes
nothing remotely; it prints the remaining operator steps: build and deploy the
official site with `OC_SERVER_DOWNLOAD_DIR`, and set
`OC_HOME_INSTALLER_URL`, `OC_HOME_INSTALLER_SHA256`,
`OC_HOME_PERSONAL_RELEASE_URL` and `OC_HOME_PERSONAL_RELEASE_VERSION` on the
official Home.

`build-official-release.sh` takes an optional `OC_OMNIGENT_WEB_DIST` (a built
Omnigent Workbench web UI). Without it the release works but the Workbench
page is API-only.

`.github/workflows/release.yml` is source verification only and has no release
authority.

## Official Home service

`official-home.compose.yaml` runs the official Home — the provider's own
service, not a customer Instance — as its own Compose project on
`127.0.0.1:18787` with its own storage root. Its image is the official identity
service ([`official/identity`](../../official/identity/README.md): WorkOS
sign-in, account, claims/activation, preview billing, identity-handoff
issuing). The official site's Nginx snippets in `official/site/operations/`
proxy `/api/` to that port. It never calls an Instance's OC App and never sets
an Instance cookie; "open Workspace" redirects to `<instance>/v1/auth/start`.

The official Home is the provider's own service and still runs as a container
on the official host; that is unrelated to how customers install OC. Building
and publishing its image, and switching the running Home to it, are operator
steps. A guarded cutover with backup and rollback existed for container
releases (`publish-personal-offer.sh` at `188eb2f6`); it was tied to the
container publication and has to be rebuilt for runtime releases.

`official-home.site.nginx.conf` is the complete official-plane site. It owns
only `oc.enjoyapier.cloud` and must not contain or proxy to a customer
hostname: a customer's private-cloud OC terminates its own TLS on the
customer's own server.

## Tests

```bash
python -m unittest deployment.tests.test_native_release
```
