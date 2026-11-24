# Windows Client 0.5.2 field loop

Date: 2026-11-24  
Status: published and deployed; Windows in-app upgrade acceptance pending

## Scope

This release takes over `master` at `c02231a93c3b30fa8929b1ae7b22890a9b476e3e`, including the four-palette client
visual update, and closes the first findings from the recovered 0.5.1 Windows workstation. It does not expand the Mac
release scope.

The field workstation remains on its recovered 0.5.1 profile while the candidate is built. Its Account device session,
selected Carter center, old 0.4.17-to-0.5.0 transaction and query cache must not be deleted or re-created. The acceptance
upgrade is 0.5.1 to 0.5.2 through the in-product updater, not another manual over-install.

## Findings and repairs

### R2-01: a failed Project authority read became a successful empty page

`spaceIndexPage` assembled `/v1/projects` through a tolerant multi-source reader. The reader correctly recorded a failed
source, but the collection composition then flattened the absent value and returned `count: 0`. The desktop could persist
that false empty result and tell the person to create a duplicate Project.

The Project collection now rejects an unavailable Project source as retryable `503 project_source_unavailable`. A true
HTTP 200 response with an empty `projects` array remains the only empty collection. The 0.5.2 upgrade also retires the v1
derived query cache, so an affected empty result cannot survive the repair; Account sign-in, selected center and Project
resources are not stored in that cache and remain untouched. The production HTTP account test now creates a real Project,
uses a per-device `app_session` against `/v1/me` and `/v1/projects`, and requires that exact Project in both responses,
proving that a desktop human session receives the Account's live Authorization projection rather than merely a list shape.

### R2-02: overlapping startup status reads exposed an internal busy error

The native main process and renderer could both ask for `status` during startup. A process-wide boolean rejected the
second read, and Electron prefixed the rejection with the private `oc:invoke` channel name. The runtime operation gate now
shares concurrent status reads; a status requested during a mutation waits and then reads the resulting state. A second
mutation still fails closed. The preload boundary strips Electron's private IPC prefix from every rejected native call.

Unit coverage proves read coalescing, read-after-mutation, mutation exclusion and IPC error sanitization. An Electron UI
regression uses a deliberately slow startup status and requires one native status call with no error banner; it requires a
machine with a display and is part of the Windows candidate acceptance.

### R2-03: slow reads

The 0.5.1 workstation observed 1.4-5.6 second calls while the Linux publisher was under release-test load. This release
does not hide a failed read as cached data. Steady-state Carter latency is measured after build load ends and the Windows
round records the real client timings separately.

## Validation ledger

- Workspace typecheck, lint/architecture and view tests: passed, including the unavailable Project regression.
- Desktop host unit suite: passed (210/210 after the 0.5.2 version cut).
- Desktop client build and bundle check: passed.
- Client browser contract: all 99 contracts are covered. The first bounded group passed 67/67 and the remaining group
  passed after `OC_STREAM_FIXTURE_EXEC` selected the repository venv for its contexture-dependent fixture.
- Web verify stages passed: lint/architecture/CSS/visual checks, 18 script tests, migration check, 16 core browser
  contracts, production/PWA build, Storybook build, 47 smoke contracts, 39 accessibility contracts and the bundle budget
  (510,694 bytes gzip against a 524,288-byte ceiling).
- Account application-session, Authorization composition and expanded HTTP-session checks: passed. The HTTP suite passed
  on a quiet host with a real app session asserting the owner projection through `/v1/me` and `/v1/projects`.
- Current-system documentation: strict ADR validation passed 148 checks (with three existing research TODO warnings),
  68 current-system checks passed, 11 documentation self-tests passed and lifecycle validation passed.
- Changed-area system E2E: passed 6/6 journeys in 10.1 minutes (`J01`, `J09`, `J02`, `J10`, `J03`, `J08`), run id
  `e2e-20261124062737-cbc04b18`, with zero leaked resources after automatic cleanup.
- The targeted Electron renderer regression cannot launch on this SSH-only Linux host because it has no display server;
  the operation gate and IPC boundary are covered by unit tests and the same visible behavior remains mandatory in the
  Windows field acceptance below.

## Publication and field acceptance

- source SHA: `a4ec701a4a1e1cbb7dc2e6fc08c70f008819eb71`
- release-metadata SHA: `cfc3acfda1f63aa2f345374b6907565f6f739587`
- website release id: `website-0.5.2-20261124-a4ec701a4`
- Windows installer: 158,963,475 bytes / SHA-256
  `24ff16d05971c29764f4e970e9d060c216683de843671f6286d1dadb8fc35c29`
- Linux x64 bundle: 55,408,184 bytes / SHA-256
  `158718e0b69777fa84cd28dcb16273a74170f253570a74c53e1b6ef8370442af`
- Carter runtime release: `0.5.2-a4ec701a4a1e`; the in-place update retained the instance identity, owner, public
  origin and Project data after first writing backup `oc-backup-20261124T072704Z.zip` (44,040,977 bytes).
- public descriptor, anonymous catalog, exact Range acquisition, Linux manifest/signature/runtime re-download and
  bootstrap hash: passed.
- Windows 0.5.1 -> 0.5.2 updater handoff, receipt and preserved state: pending
- four-palette Windows titlebar, persistence, drag region and compact ribbon: pending
- close/reopen, automatic Carter reconnect and Windows restart: pending

