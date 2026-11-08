# OC major-version validation: first full-system checkpoint

Date: 2026-11-07

OC base: `7389247b2820d557e3424a4d7b14257be0a1f54c` (`origin/master`)

Validated merged master: `0738275908402ed0645654af0c4b0f2814942a74`

Contexture base: `27f20868fe74ed4ebe7807c2f5f65572301c8745` (`origin/master`)
Validation branch: `codex/full-release-validation-20261107`

## Decision

The current source baseline is coherent enough to continue release-candidate
work, but the public major-version cutover is **not approved yet**.

The shared Workspace, browser client, independent desktop frontend, Contexture
Node Catalog integration, Agent-led enrollment boundaries and the majority of
system journeys pass locally. The actual public acquisition route does not yet
serve that product: the deployed first page enters the retired sign-in funnel,
the download catalog is HTML, and installer-shaped missing paths can return the
Cockpit HTML document with HTTP 200. Current native source is also `0.4.1` while
the public release descriptor is the honest unsigned `0.2.1` preview.

No production deployment or public artifact replacement was performed.

## Change map reviewed

The changes since 2026-11-04 are not a normal frontend refresh. They change the
product and deployment boundaries:

- `cockpit/workspace` is the shared business kernel: identity, routes,
  controllers, queries, mutations, layout and all 24 product surfaces.
- `cockpit/desktop` is now the complete primary desktop frontend and has its own
  build and static release namespace, `/_oc_desktop/`.
- top-level `desktop` remains the narrow Windows/macOS Electron shell: native
  lifecycle, selected OC origin, PKCE Account flow and bounded IPC. It loads the
  selected OC's same-origin `/cockpit?surface=desktop` workspace.
- `cockpit/web-next` remains browser/mobile and Account/setup compatibility. It
  is no longer the authority for desktop composition.
- the public website is download-first. Anonymous users choose Windows x64,
  macOS arm64 or macOS x64; Account and private Workspace are secondary paths.
- enrollment is Agent-led. The desktop copies the selected OC's machine-readable
  instruction to an existing Agent; it does not discover or install Agents.
- account identity, machine admission, MCP access and optional execution
  authority are distinct approvals.
- Hermes-family runtime, Core-native Agent sessions, Assistant and Speech have
  moved out of or been retired from Core. External Agent adapters and gateways
  own those observations.
- OC consumes Contexture's compiled Node Catalog directly, without the former
  local patch layer. The compiled application currently reports 79 Roles,
  62 Skills and 333 Tools.
- Website, Web client and Desktop static payloads now have separate publication
  pointers and fail-closed route contracts. Updating one is not a silent update
  of the others.

## Executed evidence

| Gate | Result | Boundary established |
| --- | --- | --- |
| Clean latest-master worktree | Passed | User's dirty feature worktree was left untouched; validation uses the exact fetched commit above |
| Contexture full gate | Passed: 547 tests / 567 subtests; Pyright 0; Ruff and manifests passed | Exact locked upstream, compiled catalog, bindings and patch-free integration |
| Contexture catalog checks in OC | Passed | 79 Roles / 62 Skills / 333 Tools compile from the locked source |
| Shared Workspace typecheck, lint and architecture | Passed | Shared client kernel and import boundaries |
| Independent desktop frontend build/lint | Passed | 3,871 modules, 151 mapped sources, no Web-only modules, `/_oc_desktop/` base |
| Browser client build/lint | Passed after interaction follow-up; 3,890 modules in the final build | Browser/mobile/Account compatibility remains buildable |
| Panel build and related Node contracts | Passed | Server-facing client dependencies remain buildable |
| Public website unit, build, browser and edge checks | Passed after the fixes below; 29 unit passes and 1 explicit no-artifact skip in the final verify | Wide/narrow/no-JS, catalog outage/invalid catalog, release-state transitions, signed candidate assembly/sealing/staging plan and transactional remote install, missing artifact, ranges and fail-closed production/recovery/staging routes |
| Native Node contracts | Passed: 43/43 | Electron IPC, origin trust, packaging, layout, version coherence, signed release inputs/sealing, sealed candidate identity, browser-to-native handoff and interactive evidence integrity contracts |
| Personal candidate trust verifier | Passed: 2/2 focused Python contracts; clean direct entry resolves repository modules | Exact signed Personal release/version receipt and fail-closed signature/version behavior |
| Signed desktop candidate producer | Implemented and source/contract-validated; native signed run still pending | One preflight plus Windows x64, Mac x64 and Mac arm64 signed/notarized bytes feed one derived publishable website bundle without deployment |
| Artifact-first staging bridge | Implemented and source/contract-validated; host run still pending | Closed manifest binds every deployable publication byte to source/run/version; protected staging refuses known production targets and requires three complete browser downloads |
| Public-download native bridge | Implemented and source-validated; native run still pending | Exact candidate run/source/version/descriptor is reverified before browser bytes feed signed native install/first-window/removal on Windows x64, Mac x64 and Mac arm64 |
| Interactive native acceptance gate | Implemented and source/contract-validated; labs and human runs pending | Protected self-hosted Windows 11/Intel Mac/Apple Silicon lanes reject dirty/headless machines and require digest-bound Edge/Safari, OS-security, first-use, accessibility, upgrade and uninstall evidence |
| Independent desktop-entry browser contract | Passed: 2/2 | Desktop static entry and composition boundary |
| Complete desktop Workspace contract | Passed: 49/49 in 10.2 minutes | Shared business routes, entities, mutations, responsive behavior and privilege boundaries |
| Browser client UI contract | 91/92 in the 25.8-minute serial run; the one mobile execution deep link passed alone in 22.7 seconds | Full desktop/mobile product surface regression; first timeout remains a cold-start margin warning |
| Critical/serious Axe audit | 61/62 in the 13.4-minute two-worker run; the one mobile Workspace claim passed alone in 20.7 seconds | Desktop/mobile routes, dialogs, claim, setup and responsive surfaces have no detected critical/serious Axe violations |
| Interaction follow-up contracts | Passed: 11/11 focused UI journeys and 9/9 focused Axe scenarios | Semantic tree expansion, one-tab-stop keyboard navigation, 44 px Mobile Next controls and all four shared-tree consumers |
| Agent-led setup / external-agent separation / adapters | Passed: 17 / 8 / 25 | Product wording and authority do not reintroduce desktop-owned Agent installation |
| Runtime contracts | Passed: 84; 2 Windows-only skips on Linux | Runtime and platform behavior available in this validation environment, including the new Personal candidate verifier |
| Enrollment and Web Core contracts | Passed: 20 and 16 + 17 | Machine enrollment and common Web behavior |
| Full system journeys | Passed with load caveat | 10/11 passed in the first overloaded run; isolated J04 C030-C033 then passed in 4.0 minutes (4.7 minutes total) |
| Declared E2E plan | 13/15 runnable paths passed | Two former native paths have intentionally moved to the independent native suite |
| Live public acquisition gate | **Failed closed, as intended** | Production catalog returned HTML rather than the approved JSON/native release contract |
| Local real-Electron UI | Passed: 11/11 runnable native-shell journeys; 1 actual-package journey explicitly skipped | A temporary unprivileged Xvfb display exercised the real Electron binary, native menu, create/join boundaries, Account browser callback, HttpOnly session isolation, app-link timing and real-Python viewer; the skipped journey still requires an installed Windows/macOS package |
| Local complete Workspace integration | Passed: 1/1 | The actual desktop frontend hosted every shared business route without a second shell or native privileges |

The J04 first-run failure was a 90-second readiness timeout while the host was
running the full UI suite and roughly two dozen services. It was not relabeled a
pass: the clean isolated rerun is recorded separately.

The two browser timeouts above were also kept as first-run failures. Both clean
isolated reruns passed, but their 20–23 second duration leaves little margin
inside a 15-second element expectation on a loaded deployment/test host. This is
a performance and test-stability risk, not evidence of a deterministic broken
route.

The first direct local Electron attempt stopped before application code with
Chromium's explicit `Missing X server or $DISPLAY` error. The host was left
unchanged: an unprivileged, temporary Xvfb assembled from official Ubuntu
packages then supplied only the missing display boundary. The unchanged real
Electron suite passed all 11 runnable journeys in 44.5 seconds, and the complete
desktop Workspace integration passed in 41.2 seconds. The one skipped Electron
test is intentionally guarded by `OC_DESKTOP_PACKAGED=1`; it requires the actual
installed Windows/macOS candidate and was not relabeled as a local pass.

GitHub-hosted validation is currently unavailable as new evidence. Current
Actions runs are rejected before step one because the repository account has a
billing/spending restriction. Historical Windows x64, Intel Mac and Apple
Silicon Mac lifecycle runs predate this master commit and do not prove the
current candidate.

## Defects found and corrected in source

1. The service worker had dropped the historical application-root query keys
   `assistant_session` and `notebook_session` while the edge still allowed them.
   This broke the unified-entry contract. Both keys are restored.
2. Two UI contracts still required the retired manual Agent fallback and a
   hard-coded official setup URL. They now require the new fail-closed state:
   the selected OC must provide machine-readable enrollment information.
3. `/start` hard-coded `v0.1.0` while the homepage used the validated release
   descriptor. Every HTML entry now resolves `%OC_DESKTOP_VERSION%` through the
   same descriptor, and the unified-entry check prevents renewed drift.
4. The website's illustrative product image now declares intrinsic dimensions,
   preventing layout shift.
5. A deployed-public-acquisition test now starts at the real HTTPS first page,
   refuses redirects/login/HTML fallback, compares the live catalog with the
   repository descriptor, verifies byte ranges and headers, and can browser-
   download and hash the full installer. A three-platform manual workflow
   preserves screenshots and receipts.
6. The native validation workflow now also triggers on `master`; this will
   produce current evidence once Actions capacity is restored.
7. The shared accessible tree used an `aria-hidden` span as a separately
   clickable expansion affordance. Expansion now belongs to the semantic
   `treeitem`, the visual indicator only delegates pointer intent, and the tree
   maintains one roving tab stop while preserving arrow-key navigation.
8. Mobile Next retained several 30–42 px primary controls and hid the composer
   textarea outline without a container-level replacement. Primary actions,
   links and state controls now provide at least 44 px touch targets, and the
   composer exposes a visible `:focus-within` state.
9. The website publication path, UI copy and exact Nginx routes were hard-coded
   to unsigned `DEV PREVIEW` v0.2.1. A correctly signed release candidate would
   either be rejected or still presented as a preview. Release identity,
   signing copy and exact edge whitelists now come from one strict descriptor;
   synthetic signed-candidate and stable transitions are regression-tested.
10. Public acquisition previously stopped after a Linux browser downloaded the
    bytes. A guarded native workflow now performs that complete browser download
    on each matching OS, hands off exactly one verified file, independently
    checks the receipt/version/hash/signing state, and exercises signature,
    native install, real packaged first window, data-preserving removal and
    structured evidence. It now verifies that the supplied run is the successful
    signed-candidate workflow on the same master SHA, consumes its sealed
    descriptor instead of the repository's older preview descriptor, and records
    source/run/version/digest identity. It remains unexecuted while Actions
    capacity and a version-coherent signed public candidate are absent.
11. No production workflow connected signed Windows and notarized dual-architecture
    Mac builds to one byte-derived website candidate. In addition, the embedded
    Cosign digest described upstream bytes even though platform signing can change
    executable bytes, which would make the installed verifier reject itself. A
    guarded candidate workflow now verifies the immutable Personal release once,
    prepares hash-pinned native verifiers, seals each manifest to final OS-signed
    verifier bytes, rechecks native signer/notarization state, and assembles exact
    descriptor/routes/publication output from the three unchanged artifacts. The
    workflow deliberately stops at an evidence artifact and remains unexecuted
    until Actions capacity and external signing authorities are available.
12. The old website publisher rebuilt whatever source happened to be checked out
    and immediately moved `/var/www/contextoctopus/current`; it could not consume
    a reviewed client candidate or provide an isolated acceptance origin. The new
    candidate now emits a closed byte manifest, and a separate Environment-gated
    workflow revalidates one exact run, refuses the known production origins,
    host and root, atomically switches only
    `/var/www/contextoctopus-staging/current`, rehashes the uploaded dist tree on
    the host, and requires full browser downloads for all three native artifacts.
    Its remote transaction and checksum-failure rollback are exercised against a
    temporary isolated root. Its stable staging Nginx contract is noindex,
    physical-file fail-closed and regression-tested in the isolated edge
    container. No staging infrastructure was created or mutated in this audit.
13. The human OS-security lane existed only as a research checklist, so a release
    could not distinguish a real Edge/Safari, NSIS/Finder, SmartScreen/Gatekeeper
    and copy/accessibility review from an informal screenshot. The new protected
    workflow first requires all three candidate-bound deterministic native
    receipts and checks their exact descriptor and per-platform artifact identity,
    then binds three labeled interactive labs to that sealed candidate, rejects
    shared/dirty/headless machines, machine-generates the download/quarantine
    receipts from the sole Edge/Safari file, and requires 13 digest-inventoried
    artifacts plus explicit fresh-install and separate-snapshot upgrade claims.
    Its mutation and incomplete-claim failures pass locally; no real lab journey
    is claimed by this implementation.

## Interaction audit follow-up

The complete automated Axe audit found no critical or serious violations after
isolated rerun. Manual review against the current Web Interface Guidelines then
found two lower-severity structural issues: the shared tree's hidden clickable
expansion span and Mobile Next controls below 44 px. Both are corrected in the
validation branch rather than deferred to general availability.

The focused regression is green: eleven UI journeys cover semantic expansion,
non-selection on toggle, roving keyboard focus, the complete Project reading
journey, representative 390 px touch targets, and selection/reading flows in
Project Resources, Notebook, Team and Architecture. Nine additional Axe
scenarios cover Mobile Next plus Project, Notebook, Team and Architecture at
desktop and mobile widths. The final browser build, source lint, architecture
checks, CSS token checks and shared Workspace typecheck/lint also pass.

The public page's stale `/start` version and image layout shift were corrected
during the same audit. Its release state is also now descriptor-driven instead
of being permanently labeled as an unsigned preview. These interaction and
publication-contract fixes do not change the release decision: native
acquisition and production deployment gates remain open.

## Real public journey observed

The validation used a clean browser and started from the public origin, rather
than a build directory or workflow artifact:

1. `https://oc.enjoyapier.cloud/` displayed the older “Keep the work. Change the
   agent.” page. Its primary action targeted `/console?intent=create-cockpit`.
2. The action reached protected `/api/home`, received 401 and redirected to the
   hosted WorkOS sign-in page. Anonymous users did not receive the new platform
   download choices.
3. `/downloads/catalog.json` returned the Cockpit HTML document with HTTP 200,
   not `application/json`.
4. An unknown installer-shaped path also returned HTML with HTTP 200. This is a
   severe false-success route fallback for browsers, scripts and support staff.
5. `https://contextoctopus.com` did not provide a valid TLS journey from this
   environment (certificate common-name/reset behavior). It cannot yet be used
   as the canonical acquisition origin for acceptance.

The new gate reproduces item 3 deterministically with:

```text
OC_PUBLIC_ORIGIN=https://oc.enjoyapier.cloud \
OC_PUBLIC_TARGET=windows:x64 \
npm --prefix website run test:public-acquisition
```

Expected current result: `FAIL: public acquisition: Public download catalog
returned HTML or another non-JSON response.`

An independent real-Windows reproduction at 20:50 China Standard Time reached
the same result in Edge 146 InPrivate. The visible primary action traversed
`/console?intent=create-cockpit` and ended at the hosted login instead of native
downloads. Direct requests for the catalog and an exact `0.4.1` Windows
installer-shaped URL both returned `200 text/html`. The sanitized machine and
request record is `docs/evidence/2026-11-07-windows-public-journey.json`.

That Windows host was deliberately not used for installation: it identified as
Windows Server 2022 Datacenter (`ProductType=3`), had a shared populated desktop,
and did not have `winapp`. These are three independent failures of the interactive
lab contract, which requires a clean, disposable Windows 11 workstation. No
download or native state was created, and the InPrivate window was closed.

## Native test-lab decision

The release needs four non-substitutable layers:

1. Linux source/product contracts on every relevant change.
2. Disposable GitHub-hosted Windows x64, Intel Mac and Apple Silicon Mac native
   build/lifecycle jobs on every `master` candidate.
3. A deployed public-acquisition test that starts at the exact HTTPS website and
   verifies the browser-delivered bytes.
4. Fresh interactive Windows 11 and real macOS environments for the visible
   browser, installer/Finder, SmartScreen/Gatekeeper, first launch, permissions,
   upgrade and uninstall journey.

The detailed machine, automation, artifact and cleanup design is in
`docs/research/oc-desktop-acquisition-test-lab-2026-11-07.md`. Browser and
Electron automation cannot substitute for native OS security UI. Recommended
interactive lanes are a disposable Azure Windows 11 client VM using Windows UI
Automation, plus dedicated Intel and Apple Silicon Mac hardware using
XCUIAutomation/accessibility. AWS EC2 Mac is suitable for reserved release
windows, subject to its dedicated-host allocation constraints.

The deterministic third layer now has a native continuation: the exact browser
artifact is handed to `windows-2022`, `macos-15-intel`, or arm64 `macos-15` on
the same job and reverified before unattended install/first-window/removal. This
reduces the gap between layers 2 and 3 but does not replace layer 4: Chromium,
silent NSIS and command-driven macOS installation cannot validate visible
Edge/Safari, SmartScreen/Gatekeeper prompts, accessibility or human wording.

## Remaining release gates

The repository-side infrastructure inventory was also read through GitHub at
20:51 China Standard Time. It currently has zero Environments and zero
self-hosted runners. The only repository Actions secrets are the existing
Personal release-host SSH pair; none of the Windows signing, Mac
signing/notarization or staging Environment secret names required by the new
desktop chain are configured. The sanitized name-only snapshot is
`docs/evidence/2026-11-07-github-release-readiness.json`.

GitHub Actions billing, GitHub Environments, self-hosted runner registration and
the workflow secret *names* are automation infrastructure, not prerequisites for
continued source, browser or local Electron validation. They can be deferred or
replaced by a controlled manual release procedure. The local acceptance above
therefore continues without them. Restoring that infrastructure is recommended
for repeatability, audit retention and protection against accidental deployment,
but its absence alone is not a product defect.

The remaining gates are the outcomes that cannot be simulated away:

- Produce one version-coherent Windows x64, Mac x64 and Mac arm64 candidate with
  the actual approved Windows signature plus Mac Developer ID signature and
  Apple notarization. This can run locally or in another CI service; it does not
  require GitHub Actions. Do not publish source `0.4.1` behind a descriptor
  claiming `0.2.1`.
- Put those exact immutable bytes behind an isolated HTTPS acceptance origin,
  with physical-file, fail-closed `/downloads/` routes, and complete all three
  browser downloads plus digest verification. A protected GitHub Environment is
  one implementation, not a requirement.
- Use clean Windows 11, Intel Mac and Apple Silicon Mac sessions to execute the
  public website through visible download, install, OS security checks, first
  run, Agent-led connection, relaunch, upgrade and data-preserving uninstall.
  Manual labs are acceptable if their evidence is bound to the candidate digest.
- Correct canonical TLS, deploy the approved website and exact native bytes, and
  immediately rerun the public browser-download-and-hash gate against production.
- Complete production SSO, real selected-OC `/api/setup`, machine approval and a
  representative external Agent connection without weakening the independent
  authorization boundaries.

Until these gates have evidence, the correct release status is **source
validation in progress / production no-go**, not “major upgrade passed.”
