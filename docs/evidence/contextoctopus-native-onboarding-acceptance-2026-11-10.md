# Native Linux center onboarding acceptance — 2026-11-10

Status: **accepted for the private Linux-center path**

Product revision: `f3afb2414bed5d8f88703c3c67f4bbbb886d73b9`

Installed release: `0.4.1-private.22-f3afb2414bed`

## Scope

This acceptance used the current machine as a real owner-operated Linux OC
center and a separate Windows VPS as a new user's browser. The public official
Home remained the identity and account authority only; it did not host or proxy
the private OC's work data.

The completed path was:

1. build and gate one protected native Linux runtime;
2. install/update it through the native systemd lifecycle;
3. create an Instance claim against the official Home;
4. sign into the official Account with real WorkOS + Google authentication;
5. accept the Instance claim from Windows;
6. exchange the accepted claim into a local Owner binding;
7. sign into the private OC through the signed identity handoff;
8. open authenticated Workspace and System / Address from Windows.

## Production defects found and fixed

- The temporary website preview gate returned preview HTML to the machine JSON
  claim endpoints. Exact proof-based onboarding endpoints and the read-only
  handoff key endpoint now bypass only the browser preview cookie gate. Website
  pages and acquisition routes remain gated or unavailable.
- The official Home normalizes the WorkOS issuer to
  `https://api.workos.com`, while the native service expected the older
  trailing-slash spelling. Issuer comparison now treats only the trailing slash
  as insignificant and continues to reject every other issuer difference.
- A new Owner with no Focus document was shown a false source-outage warning.
  Missing Focus state is now a healthy empty state; a genuine upstream error
  remains unavailable and fail-visible.

## Evidence

- `contextoctopus status`: native, ready, live, `ownerReady: true`; `oc-app`
  and `edge` healthy with zero restarts.
- Windows Workspace showed the authenticated owner account, connected state,
  System / Connections and System / Address. The latter showed
  `https://carter-oc.enjoyapier.cloud`, a valid Let's Encrypt certificate and
  no official data-plane participation.
- Local Account authority contained one active Owner, one consumed identity
  claim and one durable WorkOS subject binding after the browser login.
- No running Prefect, Omnigent or Hermes process, container or image was part
  of the installed runtime. The active runtime has only supervisor, `oc-app`
  and the bundled Caddy edge.
- Anonymous acquisition remains closed: `/install.sh`,
  `/server/catalog.json`, `/releases/native/example` and `/v2/` returned 404
  when checked through the preview boundary.

Verification completed:

- native runtime tests: 41 passed;
- OC session handoff test: passed;
- official Identity tests: 39 passed;
- official website tests: 39 passed, 1 artifact-dependent test skipped because
  public artifacts are deliberately unpublished;
- protected validation: build, artifact gate, unit, source baseline,
  source/protected equivalence and live runtime all passed;
- real Windows browser: Google authentication, claim acceptance, private OC
  handoff and authenticated Workspace navigation passed; the new-Owner Today
  page was rechecked after the empty-state fix and showed no source outage.

## Final runtime budget

- xz archive: 56,188,540 bytes;
- unpacked logical bytes: 229,070,064;
- allocated bytes on this ext4 target: 239,177,728;
- regular files: 3,465.

The archive remains private and is not installed on the official download
host. This acceptance does not authorize public acquisition before the
separate security/signing decision, and it does not replace Windows or macOS
native-installer acceptance.
