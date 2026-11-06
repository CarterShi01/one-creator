# Phase 2 implementation: website, native account, and browser Workspace

Date: 2026-11-06
Product contract: [desktop-first design](oc-desktop-first-entry-product-design.md).

Executed outcome: [acceptance evidence and current release blocker](../evidence/2026-11-06-desktop-first-entry.md).
The cross-platform preview baseline passed all five CI jobs. Current v0.2.1
developer archives are now delivered through actual Windows packaging and
guarded Mac resource packaging with byte-identical hardware-validated native
payloads, current ASAR/plist checks, and explicit provenance. Hosted CI billing
does not prevent this preview path; fresh native and signed production acceptance
are not misrepresented by it.

## Ordered delivery

1. Merge the validated desktop branch into current remote master, retaining
   unrelated master fixes and user work. Completed at `ee6f790e`.
2. Inventory official Home APIs, native lifecycle, website configuration,
   download publication and return/callback consumers.
3. Implement native browser sign-in and canonical account routing without
   changing authentication authority or private membership rules.
4. Replace Console's product layout with reusable account/plan settings and
   wire it into the installed application.
5. Rebuild the homepage around real downloads and direct browser access.
6. Update Workspace entry chrome and all directly related legacy links.
7. Test complete acquisition/auth/claim/management/work journeys and release
   the updated code through isolated native CI.

## Authorities remain unchanged

Official Home continues to own identity linkage, installation registration,
plan/catalog, checkout, signed activation and claim decisions. Private OC
continues to own membership, private work and local domain authorization.
The native process owns local lifecycle and explicitly authorized execution.

Do not move Home secrets, model credentials, or payment decisions into the
native renderer. Reuse Home sessions and service methods, not a new account DB.

## Native authentication

Implement a first-party browser-to-native session grant:

- Native creates random state and an S256 PKCE verifier/challenge.
- A loopback callback binds to `127.0.0.1` with an OS-assigned port and one exact
  callback path. No arbitrary external callback or wildcard listener.
- Native starts a bounded official request; opens only a validated same-official-
  origin sign-in/approval URL in the default browser.
- Existing identity login authenticates the person. A browser confirmation
  authorizes this native sign-in; starting a request never signs it in.
- One-time, short-lived code is bound to the exact callback, challenge and
  approved account. Exchange requires the verifier and is single-use.
- Native stores the issued official session in an HttpOnly, secure cookie in
  its browser session. Token/verifier never enter a URL, renderer, log, artifact
  or general-purpose native command.
- Account and Workspace views may share a browser partition: host-only cookies
  retain their origin isolation, while existing Home/private SSO can continue.
- Cancellation, timeout, replay, wrong state, foreign origin and server restart
  have explicit outcomes. No silent plaintext credential fallback.

The native account flow must not reuse a machine workload credential as a
human session or automatically enable a Host.

The app declares its first-party account origin as public `ocOfficialHome`
package metadata, independently of the Personal runtime release. An existing
approved installation's official-origin setting can override it. This keeps
sign-in available before Docker, model indexing, or Brain creation; no account
origin is inferred from a download URL or supplied by a remote renderer.

## Download publication

Use one validated catalog for Website and client update/download affordances:

- fixed product/schema/version/channel;
- Windows x64, Mac arm64 and Mac x64 entries;
- public immutable URL, size, SHA-256, signing status and release notes;
- no private GitHub Actions URL, token or account requirement in a public link.

Build/preview serving may use the already verified `desktop/dist` artifacts.
Available catalog entries require the real file and matching digest. Production
publication stages immutable native files alongside static Website assets;
missing resources are unavailable or fail the publication gate, not fake success.
Do not turn unsigned developer builds into a "stable signed" release.

## Route compatibility

Make `/account` canonical. `/console` and legacy `/app` are aliases, not separate
applications. Preserve query/hash for pending claims without leaking claim
fragments to request URLs. Existing auth return-path validation stays strict.

Update server-generated claims, native owner continuation validation,
deployment launch paths, website configuration, Workspace account menus,
service-worker/route fixtures and directly related tests as a coherent batch.
Continue accepting the previous claim path during migration.

The existing frontend lock referenced an unavailable `minimatch@11.0.4`
tarball, blocking a clean restore. The existing pinned `glob@14.0.3` accepts
`^11.0.2`; its subtree is pinned to the available `11.0.3` patch, retaining a
canonical npm tarball URL and integrity. Other dependency subtrees are unchanged.
This is a build prerequisite, not a feature or a claim of a vulnerability fix.

## Verification surfaces

- Website build and semantic entry/download checks.
- Browser UI: download remains primary while anonymous/signed in, platform
  choice, actual HTTP file response/ranges, unavailable publication, keyboard
  navigation, narrow layouts and direct existing-Workspace access.
- Panel/authority tests: Home session, ownership, claim, billing preview,
  component CAS, callback validation, old routes.
- Native unit/Electron tests: external browser initiation, callback, PKCE,
  cancellation, no credential IPC, account status/logout, endpoint continuity.
- Existing Workspace targeted contracts plus type/build checks.
- Native Windows/Intel Mac/Apple Silicon packaging and lifecycle CI.

Document actual results separately from configured CI or mocks. Preserve old
user state and never deploy/publish private source or change production
membership merely to obtain a passing test.
