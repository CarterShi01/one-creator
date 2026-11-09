# ContextOctopus website

The public, English download-first entry for **one OC desktop application**.
Dependency-free HTML/CSS/JavaScript with Vite and existing bundled fonts; no
application imports, analytics, embedded password form, or payment collection.
An authenticated website session changes only the secondary Account label.
Downloads never become “Open Console.”

The static pages stay dependency-free. The separate `account.html` entry
(`account/`) is the React Account area backed by the official identity service
(`official/identity`, same-origin `/api/home*` and `/api/auth/*`). It imports
only brand tokens and `BrandMark` from the product UI (Vite alias `@oc-brand`)
and the Home contract from `official/identity/contract/home.ts`. The homepage
Account label probes `GET /api/home` (official session) and never an OC instance.

## Agent-led and Linux entry

The Linux center card is independent of the three native desktop downloads.
It offers one checksum-bound bootstrap command only after the official Personal
files and every digest-pinned OCI image have passed public acquisition gates.
Recommended cloud remains visibly coming later and never blocks self-hosting.
The command is for an interactive SSH terminal; existing Docker/Compose and an
HTTPS edge to loopback port 8787 are prerequisites, not silently installed.

On the deployment machine, run `deployment/server_acquisition.py` with the
retained publication package and receiver receipt, or consume the release
workflow's `contextoctopus-server-entry-<version>` artifact. Set
`OC_SERVER_DOWNLOAD_DIR` to that verified directory when building this website.
The build rechecks `catalog.json`, `install.sh` and their bound public evidence;
a configured invalid input fails the build. Without an input, the Linux card is
unavailable and `install.sh` exits nonzero without installing. The build publishes
`/server/catalog.json` and `/install.sh`; immutable Linux files remain on the
existing official `/releases/personal/<version>/` host, never GitHub download URLs.
See the [design](../docs/design/50-delivery/linux-center-acquisition.md) and
[publication and remote-client runbook](../docs/runbooks/oc-linux-center-publication.md).

After starting or selecting an OC, copy its instruction to an **existing Agent**.
The Agent identifies its own environment and executes the installer; OC desktop
does not discover Agents or activate a Provider Host. The existing-OC form can
generate this instruction locally without transmitting or storing the address.
It points to the selected OC's anonymous `GET /api/setup` (`oc.agent-setup/1`),
not an official service's authority or an invented central Client CDN.

MCP admission and optional Host execution require distinct consent. Agent-only
machines need no OC desktop. The visible `#linux-headless` section distinguishes
Linux center creation (existing Deployment, verified Personal release,
`existing-server` target) from Agent enrollment against an existing OC.
Unavailable releases must stop installation; handbook pages are not release
availability evidence. There is no Linux desktop artifact. The three Windows /
Mac catalog checks and immutable native filenames remain unchanged.

The published native preview remains **0.2.1** even though current source
implements the Agent-led entry. A visible note beside downloads and the journey
distinguishes these facts. Producing and verifying the newer native application
belongs to the deployment-machine build/publication process; source changes
never imply that the current source version exists as a Windows, Mac or Linux
download.

## Develop and verify

```powershell
npm ci --ignore-scripts
Copy-Item .env.example .env.local
npm run dev
npm test
npm run verify
npm run test:browser
```

`verify` is cross-platform: it builds under `/contextoctopus/`, runs focused Node
tests, checks descriptor-generated edge routes and the unified entry, and checks
shared brand tokens/mark. Browser
tests use the **already installed** `frontend/client/host/node_modules/playwright`; no new
browser framework is added. They start and stop their own local Vite servers.
Screenshots are saved under `official/site/test-results/website/`.
Optional `npm run test:edge` uses an **already installed** local
`nginxinc/nginx-unprivileged` image (or `OC_WEBSITE_NGINX_IMAGE`) to verify actual
unified/recovery static-file ranges/headers and account routing.
It never pulls an image, deploys, or connects to a real identity service. Its local
loopback-only container and project-local fixture files are removed afterward.

The opt-in public acquisition check starts at the deployed first page, without a
session, and accepts only an explicitly approved HTTPS origin. It requires the
visible same-origin download link, exact repository descriptor, JSON catalog,
native MIME/attachment headers, and byte ranges. Candidate acceptance also makes
the browser download the complete installer and verifies its size and SHA-256:

```text
OC_PUBLIC_ORIGIN=https://oc.enjoyapier.cloud \
OC_PUBLIC_TARGET=windows:x64 \
OC_PUBLIC_ACQUISITION_FULL=1 \
npm run test:public-acquisition
```

Targets are `windows:x64`, `macos:arm64`, and `macos:x64`. A different staging
host must be named explicitly in `OC_PUBLIC_ALLOWED_HOSTS`; redirects, login
pages, HTML catalog fallbacks, unavailable files, changed bytes, and private
artifact URLs fail closed. Evidence is written to
`test-results/public-acquisition/`. This proves deployed acquisition bytes, not
native installation, signing, Gatekeeper/SmartScreen, or first launch; those
remain native disposable-machine gates.
The manual `OC public acquisition validation` workflow runs this gate for all
three public targets. When
`OC_PUBLIC_ACQUISITION_ARTIFACT_DIR` is explicitly set, the check also requires
`OC_PUBLIC_ACQUISITION_FULL=1` and copies the already verified browser download
into that clean handoff directory without overwriting a prior file. The separate
`OC public native acquisition validation` workflow uses this mode on matching
Windows x64, Mac x64 and Mac arm64 runners; native code independently rechecks
the receipt and bytes before signature, install, packaged first-window and
removal checks. This deterministic bridge is not a claim about visible browser
chrome or OS security-dialog UX. The cross-platform interactive-lab decision
and complete human journey are recorded in
[`docs/research/oc-desktop-acquisition-test-lab-2026-11-07.md`](../docs/research/oc-desktop-acquisition-test-lab-2026-11-07.md).

The public website does not declare an installable manifest. The existing
Workspace owns its PWA; `site.webmanifest` is a compatibility asset only.
Privacy remains `/privacy.html` with `noindex`. Styles are bundled inline;
scripts/fonts are same-origin assets and no credentials enter a public bundle.

## Real download delivery

`downloads/release.json` is the canonical desktop **download descriptor**. It
pins the supplied Windows x64, Mac Apple Silicon (arm64), and Mac Intel (x64)
files, exact sizes, SHA-256, native MIME types, signing status, channel, and
release notes. Do not edit `frontend/client/host/package.json` to publish a catalog.

The checked-in public descriptor remains the 0.2.1 preview while desktop source
has advanced independently. Windows is a newly built NSIS preview installer.
Mac preview downloads are current-resource ZIP apps using the exact native payload
from successful two-architecture hardware acceptance run `42246580152`.
Every Mach-O binary, runtime file, mode and link is checked unchanged, while
the current ASAR, version, account origin and actual bundle URL registration
are verified anew. This is not represented as a fresh Mac hardware run.
The prior v0.2.0 files remain separate; their bytes are never overwritten.
For Mac ZIPs, unzip and move `OC.app` to Applications.

`scripts/desktop-downloads.mjs` verifies each regular, nonsymlink file using
streaming SHA-256 and exact byte size **before advertising it**. Files resolve
only from a trusted build-time directory, never a request parameter. Requests
are an exact whitelist, not a filesystem browser or URL proxy. There is no
GitHub Actions URL, redirect, token, or login requirement.

The same validated publication supplies:

1. Server-rendered, usable-without-JavaScript download cards.
2. `GET /downloads/catalog.json` (`no-store`).
3. `GET` / `HEAD` `/downloads/oc/<version>/<filename>` with native Content-Type,
   attachment filename, exact Content-Length, nosniff, immutable caching,
   digest ETag, Last-Modified, conditional requests, and single byte ranges
   (`206`; invalid/multi ranges return `416`).
4. Build output at `dist/downloads/catalog.json` and
   `dist/downloads/oc/<version>/<filename>`. `closeBundle` copies the real bytes,
   verifies the staged copy again, then renames it. **Do not commit binaries.**

Dev middleware serves verified source files. Preview middleware revalidates
the **built** files and catalog, not `frontend/client/host/dist`, so preview exercises the
actual static publication. Changed/missing files fail closed, never HTML or an
authentication redirect. After replacing local artifacts, restart Vite.

### Public catalog schema (v1)

```json
{
  "schemaVersion": 1,
  "product": "OC",
  "version": "0.2.1",
  "channel": "dev-preview | release-candidate | stable",
  "label": "DEV PREVIEW | RELEASE CANDIDATE | CURRENT RELEASE",
  "releaseNotes": ["human-readable release notes"],
  "artifacts": [{
    "platform": "windows | macos",
    "arch": "x64 | arm64",
    "filename": "OC-0.2.1-win-x64.exe",
    "size": 123317233,
    "sha256": "64 lowercase hex characters",
    "contentType": "native file MIME type",
    "signing": "unsigned | authenticode | developer-id-notarized",
    "available": true,
    "url": "/downloads/oc/0.2.1/OC-0.2.1-win-x64.exe"
  }]
}
```

There are always exactly three entries, ordered Windows x64, Mac arm64, Mac
x64. An unavailable entry has `available: false`, `url: null`, and
`unavailableReason: "artifact-missing" | "artifact-invalid"`; expected metadata
is retained and labeled as expected, not as a verified downloadable file.
No local filesystem paths are disclosed. A `dev-preview` must contain only
`unsigned` artifacts. `release-candidate` and `stable` require Windows
`authenticode` plus macOS `developer-id-notarized`; a stable version cannot be a
prerelease SemVer. The homepage, cards, compatibility page and warnings are
rendered from that same state, so a signed release cannot still be labeled as an
unsigned preview. The checked-in 0.2.1 files remain an **unsigned DEV PREVIEW,
not stable**. The website explains OS warnings without recommending disabling
system-wide protections. Safari's `Intel` user agent is **never** used to guess
the Mac chip.

After changing the descriptor, regenerate the two exact Nginx whitelists and
review the diff. CI and `verify` fail if either edge configuration is stale:

```text
npm run sync:download-routes
npm run check:download-routes
```

### Required publication vs. source-only CI

Without artifacts, `npm run build` succeeds with explicit unavailable cards
and catalog entries. Node tests always cover missing/corrupt files and required
publication rejection. Positive byte tests run only when all supplied artifacts
exist; skips are reported, not called successful native validation.

A genuine publication build must require the files:

```powershell
$env:OC_DOWNLOADS_REQUIRED = "1"
$env:VITE_BASE_PATH = "/contextoctopus/"
$env:VITE_SOCIAL_IMAGE_URL = "https://contextoctopus.com/social-card.png"
npm run build
npm run check:unified
npm run preview
```

`OC_DOWNLOAD_ARTIFACT_DIR` defaults to `../../frontend/client/host/dist`, relative to `official/site/`.
No new installer is invented and no existing binary's release identity changes.
The output includes about 398 MB of native files. `dist/` is disposable/ignored.

### Signed candidate assembly

The manual `OC signed desktop release candidate` workflow builds and verifies the
three production artifacts on their native architectures before the website sees
them. `scripts/assemble-release-candidate.mjs` accepts only those exact regular,
nonsymlink files, requires their version to equal `frontend/client/host/package.json`, rejects
missing or extra directory entries, and derives size and SHA-256 from unchanged
bytes. It replaces the checked-in developer-preview descriptor only inside the
ephemeral workflow checkout, emits `release-candidate` signing states, regenerates
the exact Nginx routes, and requires all three downloads during the final build.

The resulting artifact contains `dist/`, the derived descriptor, edge configs and
test receipts. It is a candidate for staging review, not an automatic publication
or stable promotion. The repository descriptor remains an honest unsigned preview
until a separately approved release change deliberately advances it.

After browser and edge checks, `scripts/release-candidate-publication.mjs` seals
every `dist/` file, descriptor and production/staging route contract into
`test-results/release-candidate/publication.json`. The manifest binds those bytes
to the exact source SHA, workflow run, version and candidate canonical origin;
an independent mode rereads and hashes the artifact without rebuilding source.
Public repositories also receive a GitHub provenance attestation for that closed
manifest.

`OC desktop candidate staging acceptance` consumes only that exact workflow
artifact. Its protected Environment publishes to the fixed isolated
`/var/www/contextoctopus-staging` root, while
`operations/contextoctopus.staging.nginx.conf` supplies a version-independent,
noindex, physical-file-only acquisition edge. Production origins, the known
production host and production web root are rejected. The remote installer
rejects linked or extra upload entries, rehashes every dist file and moves the
staging `current` symlink only after the immutable copy passes again. The three
platform jobs then browser-download and hash the complete staged files against
the sealed descriptor. Host provisioning, secrets and the exact sequence are documented in
[`docs/runbooks/oc-desktop-candidate-staging.md`](../docs/runbooks/oc-desktop-candidate-staging.md).

## Configuration and routes

| Variable | Purpose |
| --- | --- |
| `VITE_CANONICAL_URL` | Canonical product origin; defaults to `https://contextoctopus.com` |
| `VITE_SOCIAL_IMAGE_URL` | Absolute share-card URL; set the reachable canonical or disaster-recovery host |
| `VITE_BASE_PATH` | `/contextoctopus/` shared asset namespace, `/` isolated hosting, or `./` recovery |
| `OC_DOWNLOAD_ARTIFACT_DIR` | Trusted local installer directory, server/build-only |
| `OC_DOWNLOADS_REQUIRED` | `1`: fail publication unless all three files verify; otherwise explicit unavailable |

`VITE_PRIMARY_URL`, `VITE_PRIMARY_LABEL`, and `VITE_CONSOLE_URL` are retired:
configuration cannot redirect acquisition into an account/placement funnel.
`/account` is a secondary account, plan, claim and recovery fallback.
`start.html` is a noindex compatibility document pointing to public downloads
and the direct existing-Workspace form, not a placement wizard.

The direct browser form accepts an HTTPS **origin**, or loopback HTTP
(`localhost`, `127.0.0.1`, `[::1]`), and navigates to that origin's `/cockpit`.
It rejects credentials, queries, fragments and paths; does not store or send
the address to Home; and does not infer a Workspace from website login.

### Static hosting and disaster recovery

No deploy, publication, remote membership change, or production command is
performed by build or tests. Existing `operations/` rollback backups
remain intact. Release output is entirely static; production needs no Node
process. A static edge must map **same-origin** `/downloads/catalog.json` and the
descriptor-generated `/downloads/oc/<version>/<filename>` whitelist to
`dist/downloads/`, returning actual native files with attachment/native MIME
types, Content-Length/ranges, nosniff and immutable cache headers; the catalog
must not be cached immutable. Missing download paths must return 404, never an
SPA fallback, auth gateway, or proxy success.

The checked-in unified edge routes `/account` internally to the application
document (preserving query), `/api/` to the official identity service
(`official/identity` on `127.0.0.1:18787`, see `operations/oc-cockpit-next-app.conf`),
legacy `/app` to `/account` (preserving query), and legacy `/start` to
`/#downloads`. The desktop client no longer signs in to the official website, so
there is no native-auth flow; account management is opened from the client in the
system browser. `/console` compatibility stays application-owned.
Download routes are an exact descriptor-generated static whitelist with a
fail-closed unknown-file route, in both unified and disaster-recovery snippets.
The static publisher defaults to required-artifact mode. **No
installer/publisher has been run.**
Do not assume a website build edits a running edge. Preserve legacy query/hash
claim continuity in the application; do not convert fragments into server query
parameters. `contextoctopus://open` is an optional, user-clicked installed-app
shortcut; it carries no endpoint, credentials, query, hash, or execution consent.

For disaster recovery, `VITE_BASE_PATH=./` keeps asset links relocatable. Download
URLs deliberately remain canonical same-origin `/downloads/...`; the recovery
host must publish that root namespace alongside the relocated website. `/api`,
`/account`, `/cockpit`, and `/handbook/` remain application-owned. No-JavaScript
download cards and public catalog links still work independently of Home.

Existing deployment installers retain their exact prior-config and last-good
backups, nginx validation, non-pruning releases, and rollback semantics. This
change does not run them. Review hosting identity, product
terms, and verified support/legal contact before commercial launch. Preview
support remains the invitation channel; no unverified email is advertised.
