# Desktop-first Website, Account, and Workspace: executed evidence

Date: 2026-11-06.

## Completion update — 2026-11-07

Both phases' code and developer-preview delivery were merged into remote
`master` at `5cc6f0c4`. Public production services were not automatically deployed.

The developer-preview deliverables are now complete at v0.2.1 using current
application source `bfec18913575da8f53bdb047d04568fb7187aaca`.
The earlier hosted-CI blocker below is retained as history, not used to claim a
test ran. Current Mac ZIPs are built with electron-builder's supported custom
distribution path from the hash-pinned, hardware-accepted native bundles.
Both architectures preserve all 72 Mach-O binaries exactly; the frozen-runtime
inventories preserve 204 Intel and 205 Apple Silicon files/links/modes exactly.
Current ASAR files, header integrity, version, public account origin, plist URL
registration, executable ZIP modes and CRC were all checked from actual outputs.
The provenance explicitly records `freshMacExecution: false`.

Continuation also found and fixed two real entry defects: `protocols` must be
inside effective builder configuration for Mac; Windows NSIS needs its own
install-context registration/owned cleanup macros. URI data follows `--` and
cannot select a native state root. An Account link received during initial
runtime inspection waits instead of failing with a busy-operation dialog.

Windows v0.2.1 was built as NSIS with these macros, its frozen closure checked,
and the actual packaged application launched. Current native contracts are
24 passing Node checks and 13 passing source-Electron journeys, with packaged
launch validated separately.

| Current platform | File | Bytes | SHA-256 |
|---|---|---:|---|
| Windows x64 | `OC-0.2.1-win-x64.exe` | 123317233 | `a71ce94408b6287de4e2901a47ed8b699e577c43a7bed975541409ffd15a3808` |
| Mac Apple Silicon | `OC-0.2.1-mac-arm64.zip` | 131166035 | `2849a875d295f95083387a3e8d9ef8e64dd00825f84280f38e281dcf2613b343` |
| Mac Intel | `OC-0.2.1-mac-x64.zip` | 135765853 | `1ec5a4313db3a01b55c95b05d2455279675d851b945ce4ca5d0dac8995e7aa03` |

These current files are pinned by the public download descriptor and staged
for real static HTTP publication. They are unsigned developer previews, not a
signed commercial release. Production deployment and payment settings were not
changed. A future native-source change or signed/notarized release still requires
real Mac build/acceptance rather than this conservative resource-only path.

## Initial status before the completion update

The first desktop phase is merged into remote `master` at `ee6f790e`.
The second phase is implemented and persisted on
`feat/oc-desktop-first-entry-20261106`; it is not merged into production master
or deployed to the public site.

There are deliberately two distinct build provenances:

1. **Cross-platform v0.2.0 acceptance baseline:** `06864dd9ad688b81b000683c800621be9186f975`.
   [Run 42246580152](https://github.com/CarterShi01/one-creator/actions/runs/42246580152)
   completed successfully in all five jobs: Personal edge, Website/Account UI,
   Windows x64, Intel Mac, and Apple Silicon Mac. Native jobs actually built and
   launched the packages, installed/reinstalled/upgraded them, uninstalled them,
   and checked preservation of user data.
2. **Latest source refinements:** through `f5114b23`. These add account access
   before a Brain/Personal release exists, use the active official entry, localize
   native account failures, and leave URL-scheme registration to installers.
   The current Windows package is built and launched locally. Final-source Mac
   repackaging cannot be represented as passed: new GitHub jobs did not start.

The public download descriptor pins only the first provenance. A later local
same-version build is not substituted into those immutable downloads.

## Delivered experience

- Website acquisition is direct Windows/Mac download, independent of login.
  Windows x64, Apple Silicon, and Intel are explicitly distinguished.
- Console is no longer a product destination. `/account` contains identity,
  owner-linked OC installations, plan preview, component settings, and claim
  recovery. `/console` and `/app` preserve legacy query/hash through migration.
- The native app opens an unprivileged Account view, and sign-in uses the system
  browser, explicit approval, S256 PKCE, an exact IPv4 loopback callback, and a
  one-time code. Home sessions remain HttpOnly and host-only.
- Existing official-to-private SSO reuses the native browser partition without
  bypassing private membership. Neither Account nor Workspace gets native IPC.
- `/cockpit` and its work routes remain browser-accessible. New chrome offers
  Account settings and opening the installed app, without an internal business
  UI rewrite.
- Human account sign-in, machine admission, Agent registration, and execution
  authorization remain separate. No silent second Brain or automatic execution
  authorization is introduced.
- Headless/server installers remain a deliberate advanced path, not the
  default signup/placement funnel.

Design: [product contract](../briefs/oc-desktop-first-entry-product-design.md).
Implementation: [ordered delivery](../briefs/oc-desktop-first-entry-implementation.md).

## Executed checks

| Surface | Evidence |
|---|---|
| Current frontend | TypeScript/Vite production build, architecture/token/brand lint passed |
| Account and routes | 22 focused entry/core contracts passed, including real 1440px/390px layout checks |
| Account/Workspace journeys | 14 focused browser journeys passed: ownership, claim fragments, complete preview activation, component preferences, legacy intent preservation, browser continuation |
| Accessibility | 10 desktop/mobile Account, upgrade, claim, component, and advanced-installer axe checks passed without critical/serious violations |
| Native current source | 21 Node contracts and 12 source-Electron journeys passed; the packaged journey is a separate actual-app check |
| Native account | Starts without Docker/release/Brain; cancellation; real loopback return; private launch in the same partition; no renderer credentials; Unicode split across network chunks |
| Official authorities | 35 Home/native-auth/claim/billing/identity regressions passed in an isolated read-only POSIX Node container |
| Runtime baseline | 77 Python cases executed by the successful native run; platform-appropriate skips remain explicit |
| N-machine/M-Agent | Existing 5-machine and 12-machine scenarios, three distinct Agent targets per machine, retained in native runtime acceptance |
| Downloads | Eight Node checks; all 398,240,700 baseline installer bytes were read over actual local HTTP and matched size/SHA-256 |
| Public edge | Real isolated nginx verified native MIME types, attachment headers, ranges, exact allowlisting, canonical account routes, and existing Panel API proxy |
| Website UX | 1440px, 390px/320px, authenticated/anonymous, no JavaScript, unavailable/invalid catalog, recovery base, keyboard menu/Escape passed |
| Current documentation | Strict validation passed all 127 ADR records; three unrelated nonblocking research suggestions remain |
| Latest Windows package | Frozen dependency/resource closure and actual packaged-app launch passed, unsigned developer preview |
| Full deployment regression | Current `deployment.tests.selftest_deployment` passed offline as UID 1000 in an isolated Linux Python 3.11 container, with exact PyYAML/cryptography/jsonschema prerequisites and read-only source |
| Actual private Panel image | Built from its pinned Node base; bounded startup and real HTTP health passed with no published ports |
| Actual private Edge image | Built current Workspace/Account assets; real health, all six account/console/app aliases, exact query preservation, and source-revision HTML checks passed on isolated container loopback |

PatternFly font-resolution warnings remain in the existing frontend build;
they were not silently treated as a new feature or repaired outside this scope.
Production signing/notarization and live third-party identity-provider credentials
are not simulated by the fixture account tests.

## Immutable baseline download files

These historical baseline files preceded the current files pinned in
[`website/downloads/release.json`](../../website/downloads/release.json).
They are unsigned developer previews, not stable signed releases.

| Platform | Filename | Bytes | SHA-256 |
|---|---|---:|---|
| Windows x64 | `OC-0.2.0-win-x64.exe` | 122551088 | `90c6e17baffc0d1e460dcd319e78b99dd3d5b777520bf71a5d77125be765bec4` |
| Mac Apple Silicon | `OC-0.2.0-mac-arm64.dmg` | 135534527 | `79e6369869e99da7768617cfddfab811fe7813537f7b1279c2088036839bae0d` |
| Mac Intel | `OC-0.2.0-mac-x64.dmg` | 140155085 | `ec2ce6c146cfbd9c58a05362ada440df46436e4409004e65b0677b4eb37c2e5e` |

The actual files are staged under `desktop/dist/`; Website build output includes
the allowlisted same-origin `/downloads/oc/0.2.0/` namespace. Missing or modified
files become explicitly unavailable or fail required publication, never an auth
redirect, private Actions download, HTML fallback, or fake successful link.
Version labels derive from the same descriptor.

Latest-source Windows preview, kept separately at
`desktop/dist/source-f5114b23/OC-0.2.0-win-x64.exe`:

- source: `f5114b23`;
- bytes: `123316741`;
- SHA-256: `39283af3d5e498fbe11a93fa1440cd25c19d612cc85fd6b5c5f799653dfaca9b`;
- built with `--publish never`; frozen closure and packaged-app smoke passed.

## External release blocker and safe continuation

[Run 42247714992](https://github.com/CarterShi01/one-creator/actions/runs/42247714992)
failed before any latest-source job started. GitHub's check annotation states:

> The job was not started because recent account payments have failed or your
> spending limit needs to be increased. Please check the 'Billing & plans'
> section in your settings.

An ordinary retry of latest-source run `42251880317` was also refused at
attempt 2 with the same account-level annotation. The repository has zero
configured self-hosted runners, so there is no existing authorized Mac runner
to select instead.

The remaining Linux integration gates were completed locally rather than
leaving them dependent on hosted CI. For the Edge build only, this environment
needed its approved npm mirror because direct npm tarball TLS requests failed.
The temporary build image retained the exact pinned Node base and changed only
the public registry environment setting; package versions/integrities, TLS
verification, production Dockerfiles, and the pinned nginx runtime were not
weakened. Test containers were stopped and had no published host ports.

This is not a successful Mac rerun or a code-test failure. No billing settings,
spending limits, repository visibility, or production hosting were changed.
Future evidence uploads were reduced to test results plus separate installer
artifacts, eliminating duplicate unpacked apps and duplicate native archives.

After the owner resolves GitHub's account-level scheduling restriction:

1. Pick a new release version for the latest refinements rather than overwriting
   immutable v0.2.0 files.
2. Re-run the final branch's Windows/Intel Mac/Apple Silicon acceptance and the
   existing image/entry documentation gates.
3. Pin the exact same-source artifacts and rerun required Website publication,
   including real HTTP bytes, range headers, and responsive browser checks.
4. Merge the second phase only after its release gates are satisfied; publish
   through the existing guarded Website/Personal procedures.

The active shared official entry remains `https://oc.enjoyapier.cloud`; the
canonical brand domain's ICP/deployment constraints are not bypassed by a local
preview. Public Website/Panel deployment, a real paid checkout, and signed
commercial desktop distribution have not been claimed as completed.
