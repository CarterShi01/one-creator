# Official release host and official Home

The OC provider's own infrastructure: where signed runtime releases are
published, and the official Home (account, membership, Instance claim). It
holds no customer Workspace data and is never in a customer's network path.

## Current security hold

Public acquisition is intentionally closed by ADR 0152. Candidate files may be
received and retained on the release host for controlled testing, but
`/releases`, `/install.sh` and `/server/catalog.json` return 404, Official Home
advertises no release, and the website renders every installer as unavailable.
The public site also ships no JavaScript source maps.

The production website is additionally behind a temporary invited-tester gate.
Its cleartext code is operator-held only: Official Home receives
`OC_PREVIEW_ACCESS_CODE_SHA256` and an independent
`OC_PREVIEW_SESSION_SECRET_B64`, while Nginx validates the signed HttpOnly
session through a loopback `auth_request`. This gate limits who can inspect the
changing website; it does not approve or publish any installer. The acquisition
security hold below remains authoritative after a tester enters the site.

Do not enable a download merely because a candidate passes functional tests.
One immutable candidate needs security scanning, hardening, source
protection/package encryption, native signing and owner approval before a
separate reviewed change may expose it. Until then, installation and onboarding
tests use local retained bytes or a mock acquisition origin.

## What a retained release candidate is

One immutable directory of candidate bytes per version (private while the
security hold is active):

```text
https://oc.enjoyapier.cloud/releases/native/<semver>/
  release.json                               manifest: version, release id, source revision, artifacts
  release.json.sig                           Ed25519 signature by the OC release key
  oc-runtime-<semver>-linux-x86_64.tar.gz    the runtime a Linux server installs
  oc-runtime-<semver>-linux-arm64.tar.gz
```

There is no mutable `latest`, no customer container image and no customer
registry. The archive
is the same bundle the desktop installers embed
([`deployment/native`](../README.md)). It carries no Python source: the
product is one native library (ADR 0153), and `release.py package` refuses a
bundle that is not protected or does not match its protection receipt. The
release machine needs no C compiler; keep `.gen/native-cache/protect/` between
releases so a build recompiles only what changed. `install.sh` on the official site pins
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

Installs the receiver and adds the closed `/releases/` route to the existing
`oc.enjoyapier.cloud` TLS server (`oc.enjoyapier.cloud.nginx.conf`), keeping an
exact Nginx backup and rolling back if validation or the public smoke check
fails. `releases.contextoctopus.com.nginx.conf` is a closed template for a
future dedicated release origin; issuing DNS or a certificate does not expose
the retained bytes.

## Building and retaining a candidate during the security hold

On the controlled release machine, from a clean `master`:

```bash
# 1. Build both Linux bundles, package, sign, pack the publication.
CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES \
  deployment/official/build-official-release.sh <semver>

# 2. Optionally retain it on the release host (needs RELEASE_PUBLISH_*).
#    The public edge remains 404; this is not publication.
CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE=YES \
RELEASE_PUBLICATION_PACKAGE_PATH=$PWD/dist/official/<semver>/publication.tar \
RELEASE_PUBLICATION_RECEIPT_PATH=$PWD/dist/official/<semver>/receipt.json \
  deployment/official/publish-package.sh
```

Do not run `publish-personal-offer.sh`, build the public site with
`OC_SERVER_DOWNLOAD_DIR`, or populate the four `OC_HOME_*` release values while
the hold is active. The public-byte verifier is intentionally expected to fail
with 404. Functional installation uses the retained local candidate directly.
After a future candidate passes every ADR 0152 gate and receives explicit owner
approval, reopening the Nginx route and the anonymous verifier is part of that
separate reviewed change.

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
