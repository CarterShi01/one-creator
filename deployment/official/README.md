# Official release host and official Home

The OC provider's own infrastructure: where signed runtime releases are
published, and the official Home (account, membership, Instance claim). It
holds no customer Workspace data and is never in a customer's network path.

## Private-preview acquisition

Anonymous product acquisition remains closed by ADR 0152. The owner has approved
two narrower channels: an invited tester may install an immutable, signed and
protected Linux release, or the owner-approved protected Windows x64 private
preview, through the website preview gate. `install.sh` is public
because it contains no product bytes. It reads the preview code silently from
`/dev/tty`, exchanges it over HTTPS for a signed cookie, and uses that cookie for
`/releases/native/**`; the temporary cookie jar is deleted on exit. The catalog
and runtime never become anonymous. The Windows preview remains explicitly
unsigned and ineligible for anonymous or stable release; macOS stays
unavailable until its platform gates pass. The public site ships no JavaScript
source maps.

The Windows client also uses this official site as its only update source. It
fetches `/downloads/release.json` and `/downloads/release.json.sig`, verifies
the product-pinned Ed25519 key, and then downloads only the immutable filename,
size and SHA-256 named by that manifest. During the private preview the Client
exchanges the same preview code for an HttpOnly website session; the cleartext
code is not retained. GitHub, GHCR, Microsoft Store and a customer OC Instance
are not software distribution paths (ADR 0159).

The production website is additionally behind a temporary invited-tester gate.
Its cleartext code is operator-held only: Official Home receives
`OC_PREVIEW_ACCESS_CODE_SHA256` and an independent
`OC_PREVIEW_SESSION_SECRET_B64`, while Nginx validates the signed HttpOnly
session through a loopback `auth_request`. The same session protects Linux
catalog and runtime bytes. It is an invitation boundary, not DRM and not approval
for a stable anonymous release.

Do not enable a download merely because a candidate passes functional tests.
An invited Linux candidate still needs protected-artifact checks, an Ed25519
manifest, immutable publication verification and explicit owner approval. Stable
anonymous releases additionally keep the full ADR 0152 platform/security gates.

## What a retained release candidate is

One immutable directory of candidate bytes per version (private while the
security hold is active):

```text
https://oc.enjoyapier.cloud/releases/native/<semver>/
  release.json                               manifest: version, release id, source revision, artifacts
  release.json.sig                           Ed25519 signature by the OC release key
  oc-runtime-<semver>-linux-x86_64.tar.xz    the runtime a Linux server installs
  oc-runtime-<semver>-linux-arm64.tar.xz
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
CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR=/absolute/mode-0600/preview.cookies \
CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES \
  deployment/official/install-fallback-edge.sh /absolute/path/to/contextoctopus-release-publisher.pub
```

Installs the receiver and adds the preview-gated `/releases/native/` route to the existing
`oc.enjoyapier.cloud` TLS server (`oc.enjoyapier.cloud.nginx.conf`), keeping an
exact Nginx backup and rolling back if validation or the public smoke check
fails. The smoke requires an existing preview session: it proves anonymous
requests receive no runtime bytes while that session can reach the exact
immutable namespace. `releases.contextoctopus.com.nginx.conf` is a closed template for a
future dedicated release origin; issuing DNS or a certificate does not expose
the retained bytes.

## Building and publishing an invited Linux candidate

On the controlled release machine, from a clean `master`:

```bash
# 1. Build both Linux bundles, package, sign, pack the publication.
CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES \
  deployment/official/build-official-release.sh <semver>

# 2. Retain immutable bytes on the restricted release host (needs RELEASE_PUBLISH_*).
CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE=YES \
RELEASE_PUBLICATION_PACKAGE_PATH=$PWD/dist/official/<semver>/publication.tar \
RELEASE_PUBLICATION_RECEIPT_PATH=$PWD/dist/official/<semver>/receipt.json \
  deployment/official/publish-package.sh
```

The build interpreter defaults to `/usr/bin/python3.12` because the protected
bundle contains a bounded set of version-specific bytecode. On another release
host set `CONTEXTOCTOPUS_BUILD_PYTHON` to an absolute Python 3.12 executable
with `cryptography`; the script refuses every other minor version before it
creates release bytes.

Exchange the operator-held preview code into a mode-0600 temporary Netscape
cookie jar, then pass its absolute path as
`CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR` to `publish-personal-offer.sh`. The verifier
downloads every gated byte without redirects and compares it with the retained
publication package before generating `install.sh` and `catalog.json`. Build the
site with `OC_SERVER_DOWNLOAD_DIR`, deploy it, and populate the four `OC_HOME_*`
release values only from that verified output. Never put the preview code or
cookie into Git, a URL, a shell argument, or a CI secret.

The unified Nginx installer accepts that same mode-0600
`CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR` for its post-reload production smoke. An
operator may instead supply `CONTEXTOCTOPUS_PREVIEW_ACCESS_CODE`; setting both
is rejected. Production installation now fails before mutation if neither
credential is available, rather than relying on a misleading anonymous smoke.

Removing the preview gate and enabling anonymous acquisition remains a separate
future ADR 0152 approval.

`.github/workflows/release.yml` is source verification only and has no release
authority.

## Independent OC Autopilot acquisition

OC Autopilot is an optional user-level program for developer Agent machines;
it is not part of the center runtime. Its only customer acquisition origin is
`https://oc.enjoyapier.cloud/autopilot/`. Publication is currently held closed:
all `/autopilot` routes return 404, including after preview admission. The first
prototype archive contained product-owned Python source and therefore is not a
releasable commercial artifact. Preview access is not source protection.

Before these routes can reopen, the controlled build must produce one
self-contained artifact per supported OS/architecture, compile all
product-owned Autopilot and modified Omnigent Python into native code, include
no recoverable `.py`, `.pyx`, generated C, object, wheel or source archive, and
pass the same source-bound receipt and tamper gates as the OC runtime. The
customer package must include its pinned Python runtime and open-source runtime
dependencies so that installation never fetches Python, PyPI, GitHub, GHCR or
a container image.

The website preview credential and the selected center OC's single-use machine
registration code remain separate. The website only distributes verified
machine-code bytes; it never sees the center credential. The publisher must
refuse source-bearing candidates before any upload, and Nginx may be reopened
only in the same reviewed commit that makes the native artifact gate mandatory.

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
