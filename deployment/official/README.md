# Official release host and official Home

The OC provider's own infrastructure: where signed runtime releases are
published, and the official Home (account, membership, Instance claim). It
does not mirror private Workspace data and is never in a customer's private
instance network path. The optional official Sharing component stores only
content the person explicitly sent, independently encrypted from Home state.

## Optional official Sharing component

The existing official identity/Home process serves `/api/sharing/`; no new
public port, private-instance proxy or account system is introduced.
`OC_SHARING_ENABLED` defaults to `0`. Enabling it requires the reviewed identity
image, existing Home account/Instance records, and an independent 32-byte
`OC_SHARING_MASTER_KEY_B64` generated on the controlled deployment machine.
Never commit that key or pass a cloud/SSH/Agent credential in its place.

The Compose profile keeps sharing files in the separate `sharing/` component
directory under the existing official state mount. Home's logical state
backup does not cover that directory. Back it up consistently together with
an independently protected copy of its encryption key. Losing the key loses
the shared content; rolling back state can also roll back nonce, acceptance
and revocation facts.

The official Nginx app snippet forwards the bounded sharing namespace to the
same loopback identity listener without the temporary website preview cookie.
The backend still requires an Instance signature or its supported official
account cookie; this is not anonymous sharing access. Request/response
buffering is disabled for this route so Nginx does not spool private package
bodies to its ordinary temporary storage. The private Instance's signed
method, path, query and body must arrive unmodified.

Before any real activation, the test/deployment machine must validate Nginx
configuration, TLS, state ownership/permissions, backup/restore and the
Python-to-official sharing round trip in an isolated candidate environment.
The static website staging snippet deliberately does not forward sharing to
the production identity service. Feature configuration, budgets and precise
retention/revocation limits are in
[the Sharing backend guide](../../official/identity/README.md).

## Commercial acquisition contract during preview

The temporary preview code protects only the human-facing website. Exact
machine acquisition endpoints are intentionally credential-free now so the
product already uses its commercial end-state protocol. `install.sh` downloads
the immutable Linux runtime directly over HTTPS and verifies its signed release,
exact size and SHA-256; it never asks for the preview code. The hosting
component uses the same model. The Windows preview is still explicitly unsigned and must remain on
the `dev-preview` channel; release candidates and stable builds require
Authenticode. macOS stays unavailable until its platform gates pass. The public
site ships no JavaScript source maps.

The Windows client also uses this official site as its only update source. It
fetches `/downloads/release.json` and `/downloads/release.json.sig`, verifies
the product-pinned Ed25519 key, and then downloads only the immutable filename,
size and SHA-256 named by that manifest. The Client sends no preview code,
download token or website Cookie. GitHub, GHCR, Microsoft Store and a customer
OC Instance are not software distribution paths (ADR 0159).

The production website is additionally behind a temporary invited-tester gate.
Its cleartext code is operator-held only: Official Home receives
`OC_PREVIEW_ACCESS_CODE_SHA256` and an independent
`OC_PREVIEW_SESSION_SECRET_B64`, while Nginx validates the signed HttpOnly
session through a loopback `auth_request`. That session is an invitation boundary
for website documents only, not DRM, licensing or a product credential.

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
CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES \
  deployment/official/install-fallback-edge.sh /absolute/path/to/contextoctopus-release-publisher.pub
```

Installs the receiver and adds the credential-free `/releases/native/` route to the existing
`oc.enjoyapier.cloud` TLS server (`oc.enjoyapier.cloud.nginx.conf`), keeping an
exact Nginx backup and rolling back if validation or the public smoke check
fails. The smoke proves unpublished paths stay closed while the exact immutable
namespace is reachable without a browser credential.
`releases.contextoctopus.com.nginx.conf` is a closed template for a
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

Run `publish-personal-offer.sh` without a download credential. The verifier
downloads every public machine-acquisition byte without redirects and compares it with the retained
publication package before generating `install.sh` and `catalog.json`. Build the
site with `OC_SERVER_DOWNLOAD_DIR`, deploy it, and populate the four `OC_HOME_*`
release values only from that verified output.

The unified Nginx installer may use `CONTEXTOCTOPUS_PREVIEW_ACCESS_CODE` or a
browser-session Cookie jar only to smoke the outer website gate after reload.
Its machine acquisition checks are explicitly anonymous. Removing the website
gate later does not require a product or installer change.

`.github/workflows/release.yml` is source verification only and has no release
authority.

## Hosting component acquisition

The hosting component (`hosting/`, CLI `oc-hosting`) is part of every desktop
client build: `frontend/client/host/scripts/build-runtime.cjs` stages the
platform's verified component into `resources/hosting`, and the release gate
refuses a desktop build without it. The same signed archives are published at
`https://oc.enjoyapier.cloud/hosting/` for the desktop release build and for
computers without a desktop (Linux, `install.sh`). `build-hosting-release.sh`
builds one self-contained archive per platform (`windows-x86_64`,
`macos-arm64`, `linux-x86_64`, `linux-arm64`) with
`hosting_bundle.py`: a pinned Python, the component compiled entirely into one
native library, the Agent directory and the pinned ACP adapters taken from the
pre-fetched folder named by `OC_HOSTING_ADAPTERS` (pins in
`hosting/adapters.json`). Nothing is fetched when a person turns hosting on.

The exact installer, signed manifest and immutable archives are machine
acquisition endpoints and therefore use `auth_request off`. They never request
or receive the website preview credential. The single-use registration code
the person's OC issues is the only hosting onboarding credential; the
official website never sees it. The publisher refuses source-bearing candidates
before upload, and Nginx exposes only the exact files named by the protected
publication.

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
