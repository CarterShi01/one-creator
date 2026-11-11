# ContextOctopus website

> Anonymous product acquisition remains closed by ADR 0152. During private
> preview, an owner-approved protected Linux release may be acquired only with
> the signed preview session; Windows and macOS stay unavailable. The public
> `install.sh` contains no product bytes, and the build contains no source maps.

The public website for OC, written for people who are not technical: what OC is,
how to get it, and a signed-in home that shows the OCs a person owns.

During the temporary private preview, the production edge protects every route
with `auth_request` before serving this website, Account APIs, or held download
namespaces. An invited tester sees `public/preview-access.html`, submits one
preview code to the loopback official identity service, and receives a signed
HttpOnly seven-day session. The code and signing secret are never part of this
static build. `/api/health` remains available to uptime monitoring. Removing
the preview gate is an explicit operator change. The Linux installer reuses this
gate: it reads the code silently from the terminal, exchanges it for a temporary
cookie, and deletes that cookie after the protected runtime download.

| Page | Route | What it is for |
| --- | --- | --- |
| `index.html` | `/` | Introduction and downloads. Static HTML with a small script; complete without JavaScript. |
| `account.html` | `/account` | "My OC": sign in, confirm a newly installed OC, open an OC, plan and features. React. |
| `privacy.html` | `/privacy.html` | Plain-language privacy notice. `noindex`. |

There is no fourth page and no placement wizard. Installation is explained in one
place (the home page's "Get OC" section) for both ways of running OC: on a
computer (desktop download) or on the person's own Linux server (one command).

## How it behaves

- **Two languages.** Every string exists in English and Chinese in the same
  document; `<html lang>` decides which is shown (`src/styles.css`). Page
  templates use the shorthand `{{English||中文}}`, expanded at build time by
  `src/bilingual.js`; scripts use `bi(en, zh)`, and the account uses
  `t(en, zh)`. The language is the saved choice, otherwise the browser's
  (`src/i18n.js`). It is never a query parameter: the edge hands some query keys
  on `/` to the application. Without JavaScript the page is English.
- **Light and dark** follow the system. Brand roles (`--oc-brand-*`) are shared
  with the product and checked by `tools/verify-contextoctopus-visual-contract.mjs`;
  the website's own roles (`--bg`, `--surface`, `--text` ...) have a dark reading.
- **One logo.** The octopus is defined in `tools/brand/mark.mjs`. `public/favicon.svg`
  and `public/social-card.svg` are generated from it
  (`node tools/brand/build-brand-assets.mjs`, with `--png` for `social-card.png`);
  the pages and `account/Mark.tsx` repeat its geometry and the same check fails
  when they differ.
- **Signed in means "my OC".** The home page asks `GET /api/home` (official
  session). A signed-in visitor who opens the bare `/` is taken to `/account`; a
  link that names a part of the page (`/#downloads`, `/#linux-headless`) is
  honoured as written, so downloads stay reachable. The website never asks an OC
  instance anything. Downloads never need an account.
- **The main button downloads for the visitor's own computer** (Windows, or Mac)
  once the live catalog confirms the file. A Mac's chip cannot be read reliably
  (Safari reports every Mac as Intel), so an unknown Mac is offered the Apple
  chip build and told so, with the other downloads one click away. Phones are
  told to use a computer; Linux is pointed at the server command.
- **Release state in plain words.** `src/release-contract.js` maps the channel
  (`dev-preview`, `release-candidate`, `stable`) to a badge, one sentence under
  the downloads and, for an unsigned preview, a "why does my computer warn me"
  question. Checksums and signing details sit behind "File details".
- **Server command.** After entering the website preview, the copy button works only after the live
  `/server/catalog.json` confirms the exact command the page was built with;
  otherwise the command is removed, not guessed. Without a published server
  release the card says so and `install.sh` exits nonzero without installing.

The anchors `#downloads` and `#linux-headless` are a contract with the product:
the desktop client and the Workspace link to them. `/account#claim=<code>` is the
link an installer shows; the account page keeps the code through sign-in and
asks one question ("Is this your OC?").

The account imports nothing from the product except the official Home contract
types (`official/identity/contract/home.ts`). Opening an OC always goes through
`/api/home/cockpits/:id/open`, which hands over to that OC's own sign-in.

## Develop and verify

```powershell
npm ci --ignore-scripts
Copy-Item .env.example .env.local
npm run dev
npm test
npm run check:account
npm run verify
npm run test:browser
```

`verify` is cross-platform: it builds under `/contextoctopus/`, runs the Node
tests, checks descriptor-generated edge routes and the unified entry, and checks
shared brand tokens/mark. Browser tests use the **already installed**
`frontend/client/host/node_modules/playwright`; no new browser framework is
added. They start and stop their own local Vite servers, and exercise the home
page (both languages, dark, 390px/320px, no JavaScript, catalog outage) and the
account page against a stand-in for the official account service (sign-in,
empty state, list, plan and feature dialogs, claim). Screenshots are saved under
`official/site/test-results/website/`.
Optional `npm run test:edge` uses an **already installed** local
`nginxinc/nginx-unprivileged` image (or `OC_WEBSITE_NGINX_IMAGE`) to verify actual
unified/recovery static-file ranges/headers and account routing.
It never pulls an image, deploys, or connects to a real identity service. Its local
loopback-only container and project-local fixture files are removed afterward.

The desktop public-acquisition check remains a future post-approval gate and must
fail while those artifacts are unavailable. The invited Linux acquisition is
verified separately from a preview Cookie jar. Once a desktop candidate is
explicitly approved, its check starts at the deployed first page and accepts only
an explicitly approved HTTPS origin. It requires the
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

1. A server-rendered download list that works without JavaScript.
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

### Public catalog schema (v2)

```json
{
  "schemaVersion": 2,
  "product": "OC",
  "scope": "windows-first | all-desktop",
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

`windows-first` contains exactly Windows x64; the two Mac choices remain visible
as frozen UI rows but are not artifact requirements. `all-desktop` contains
Windows x64, Mac arm64 and Mac x64 in that order. An unavailable active entry
has `available: false`, `url: null`, and
`unavailableReason: "artifact-missing" | "artifact-invalid"`; expected metadata
is retained and labeled as expected, not as a verified downloadable file.
No local filesystem paths are disclosed. A `dev-preview` must contain only
`unsigned` artifacts. `release-candidate` and `stable` require Windows
`authenticode` plus macOS `developer-id-notarized`; a stable version cannot be a
prerelease SemVer. The home page's badge, download list and note are
rendered from that same state, so a signed release cannot still be labeled as an
unsigned preview. The checked-in 0.2.1 files remain an **unsigned DEV PREVIEW,
not stable**. The website explains OS warnings without recommending disabling
system-wide protections. Safari's `Intel` user agent is **never** used to conclude
that a Mac has an Intel chip.

After changing the descriptor, regenerate the two exact Nginx whitelists and
review the diff. CI and `verify` fail if either edge configuration is stale:

```text
npm run sync:download-routes
npm run check:download-routes
```

### Security hold, required publication and source-only CI

Without artifacts, `npm run build` succeeds with explicit unavailable cards
and catalog entries. Node tests always cover missing/corrupt files and required
publication rejection. Positive byte tests run only when all supplied artifacts
exist; skips are reported, not called successful native validation.

A future owner-approved publication build must require the files. Do not run
this against production while ADR 0152's security hold is active:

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
`dist/` is disposable/ignored and contains only the active release scope.

### Signed candidate assembly

The Windows-first release job builds and verifies the Windows x64 production
artifact before the website sees it. A later explicit `all-desktop` scope restores
the two native Mac lanes. `scripts/assemble-release-candidate.mjs` accepts only the exact regular,
nonsymlink files, requires their version to equal `frontend/client/host/package.json`, rejects
missing or extra directory entries, and derives size and SHA-256 from unchanged
bytes. It replaces the checked-in developer-preview descriptor only inside the
ephemeral workflow checkout, emits `release-candidate` signing states, regenerates
the exact Nginx routes, and requires every artifact in the selected scope during the final build.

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
| `OC_DOWNLOADS_REQUIRED` | `1`: fail publication unless every artifact in the selected scope verifies; otherwise explicit unavailable |

`VITE_PRIMARY_URL`, `VITE_PRIMARY_LABEL`, and `VITE_CONSOLE_URL` are retired:
configuration cannot redirect acquisition into an account funnel. There is no
"open an OC by address" form: an OC is opened from the account's list, from the
desktop application, or by its own address.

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

The checked-in unified edge routes `/account` internally to `account.html`
(preserving query), `/api/` to the official identity service
(`official/identity` on `127.0.0.1:18787`, see `operations/oc-cockpit-next-app.conf`),
legacy `/app` to `/account` (preserving query), and legacy `/start`,
`/start.html` to `/#downloads`. The desktop client no longer signs in to the official website, so
there is no native-auth flow; account management is opened from the client in the
system browser. `/console` compatibility stays application-owned.
Download routes are an exact descriptor-generated static whitelist with a
fail-closed unknown-file route, in both unified and disaster-recovery snippets.
The static publisher defaults to required-artifact mode. **No
installer/publisher has been run.**
Do not assume a website build edits a running edge. Preserve legacy query/hash
claim continuity in the application; do not convert fragments into server query
parameters. `contextoctopus://connect?origin=<OC origin>` is an optional,
user-clicked shortcut in the account's list that asks the installed app to open
that OC; it carries no credentials or execution consent.

For disaster recovery, `VITE_BASE_PATH=./` keeps asset links relocatable. Download
URLs deliberately remain canonical same-origin `/downloads/...`; the recovery
host must publish that root namespace alongside the relocated website. `/api`,
`/account`, `/cockpit`, and `/handbook/` remain application-owned. No-JavaScript
download links and the public catalog still work independently of Home.

Existing deployment installers retain their exact prior-config and last-good
backups, nginx validation, non-pruning releases, and rollback semantics. This
change does not run them. Review hosting identity, product
terms, and verified support/legal contact before commercial launch. Preview
support remains the invitation channel; no unverified email is advertised.
