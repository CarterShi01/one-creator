# ContextOctopus official Home production evidence

Date: 2026-11-04

Language: English is authoritative

Scope: enable the account-only official Home at the temporary canonical origin,
retain the private-instance custody boundary, and verify the anonymous website
to hosted-sign-in journey. The reviewed temporary origin is
`https://oc.enjoyapier.cloud`; no `contextoctopus` product domain is assumed to
exist yet.

## Outcome

The public website and official Home now form one admission path:

1. an anonymous visitor opens the website;
2. `Start free` opens `/app`;
3. `/api/home` returns an explicit `official_session_required` response;
4. the browser is redirected through `/api/auth/start`; and
5. WorkOS AuthKit offers verified email plus Google, Microsoft, GitHub and
   Apple sign-in, with a separate sign-up action.

Home stores only official Account, Plan, Instance-link and health metadata.
Projects, Work, Expert Teams and Agent history remain on the user's private
Instance. The production state directory contains no bootstrap Instance and
the deployment did not create a customer, cloud machine or billable provider
resource.

## Production configuration

The live Panel has these reviewed properties:

- `OC_HOME_ENABLED=1`;
- `OC_HOME_PUBLIC_ORIGIN=https://oc.enjoyapier.cloud`;
- `OC_BILLING_PROVIDER=preview`, visibly presented as no-charge preview billing;
- installer, Personal archive and Marketplace publication values remain empty;
  the activation key is configured only for no-charge Preview Billing;
- the Panel container is healthy and runs as the unprivileged deploy identity
  `1002:1003`; and
- `home-state/` is mode `0700`, while `home-state.json` and `.env` are mode
  `0600`, all owned by `deploy:deploy`.

The non-secret enablement receipt is retained at
`/home/deploy/oc-cockpit-backups/home-enable-20261104T065632Z/receipt.json`.
The pre-change Compose file is retained at
`/home/deploy/oc-cockpit-backups/compose-c64d8ce6-before.yml`. Home claim and
identity-handoff secrets exist only in the protected server env file; they were
not printed, committed or placed in browser assets.

## Deployment defect found and closed

The first guarded attempt failed before Home could initialize: the host state
directory belonged to deploy uid 1002 while the image defaulted to node uid
1000. The operation restored the exact env and empty state before returning a
failure. The durable fix makes the Panel runtime uid/gid explicit in Compose
and lets `release-remote.sh` atomically bind it to the deploy user. It does not
weaken the state-directory mode.

The second guarded attempt proved the service and state were healthy, then
rolled back because the operation asserted an obsolete Catalog schema label.
The assertion now uses the normative `contextoctopus.catalog/1` label and
records the remote failing line on future rollback. The successful third
attempt retained its receipt. The failed attempts retained protected logs and
backups and left no state in the live Home.

## Executed acceptance

- the complete Panel suite passed: 73 tests, 0 failures;
- Compose resolved the default image uid and the production deploy uid/gid
  override exactly;
- the production Panel reported `running/healthy` after recreation;
- anonymous `/api/home` returned HTTP 401 with
  `official_session_required`;
- the public Catalog returned HTTP 200 with schema
  `contextoctopus.catalog/1`;
- anonymous install options returned HTTP 401;
- `/api/auth/start?return_to=%2Fapp` returned HTTP 302 to WorkOS;
- website root and health probes remained HTTP 200; and
- a fresh Playwright browser followed website `Start free` to the hosted
  `Sign in` page and observed all configured admission choices.

The post-publication acceptance rerun also passed the 91-journey Chromium UI
contract, all 62 desktop/mobile critical-or-serious axe checks, and the web
bundle budget. The focused Personal image, DigitalOcean ingress and first-login,
Marketplace candidate, Packer template, release-host and Deployment selftests
all passed unchanged. The repository-wide bare `pytest` entry is not a valid
project gate: it collects vendored Contexture and optional Hermes/OpenViking
live suites outside their owned environments. The workflow-owned focused gates
above remain the executable acceptance boundary.

AuthKit emitted third-party report-only CSP diagnostics and a missing hosted
favicon; the form and every configured sign-in action remained present. No
product-origin console or network failure was observed in the admission path.

## Production restore drill

The enabled production Home was backed up, verified offline and restored into
a separate empty state root. The restore advanced the isolated repository from
revision 0 to revision 1, reproduced every durable record exactly, and proved
that sessions are revoked by the export/restore boundary. It did not replace
or mutate the live Home state.

The retained protected evidence is
`/home/deploy/oc-cockpit-backups/home-restore-drill-20261104T073303Z/` on the
production host. Its `receipt.json`, backup, verification and restore receipts
bind the same backup checksum
`a273dd1119a266fffbaea28cbbf0b5c31037568e8d8ad50248b6cbaa8675570e`.
The live state SHA-256 remained
`2584b2035ebc8757a3920262d7728f3c875c88e6a37fe77d9d5f40a1858b3879`
before and after the drill. The protected backup remains available for audit;
the temporary restored state was removed after exact comparison.

## Final Panel copy deployment and browser review

The release-wait copy was corrected after the anonymous OCI gate became the
remaining publication condition. Production no longer claims that backup,
restore or rollback work is still running. It now says that the signed Personal
installer is finishing public availability checks and that installation will
appear when ready.

Only `panel/src/home/install-options.ts` differed between the reviewed live
source and repository revision
`bdbd9d34ba57e6aba8c82f3527303402f830cbcf`. The guarded Panel-only deployment:

- retained the prior source and image
  `sha256:06cf8b95b63206d6fd4e1b58bca08d9a5fc9401e098a55448f0e521ab17bdfbc`;
- built and activated image
  `sha256:979e2e31fcd64ffb0ff7de7b4091825eae99202e6b047cd992a4714bbe3618fb`;
- proved Panel health, public health, anonymous Home protection, Catalog and
  compiled-copy presence; and
- preserved the live Home state checksum
  `2584b2035ebc8757a3920262d7728f3c875c88e6a37fe77d9d5f40a1858b3879`.

The protected receipt and rollback material are retained at
`/home/deploy/oc-cockpit-backups/panel-copy-20261104T084149Z/`.

A new isolated Playwright Chromium session then reviewed the public origin at
1440 x 1000. The website rendered the expected English product and pricing
hierarchy. `Open app` reached `/app` and then the hosted WorkOS `Sign in` page,
where email, Google, Microsoft, GitHub, Apple and sign-up actions were visible.
The expected anonymous `/api/home` HTTP 401 was the only product-origin console
response; remaining diagnostics were WorkOS-hosted report-only CSP, favicon and
headless GPU notices.

## Hosted sign-in recovery deployment

The live admission path was refined after the first human attempts reached
Google's own account-verification step but did not return to the product
callback. The browser contract now distinguishes a user cancellation, an
expired local PKCE flow and an otherwise unsuccessful exchange without
reflecting provider descriptions, authorization codes or identity details.
The recovery screen says that direct email admission uses a six-digit
one-time code and keeps Google as an independent alternative.

The guarded Panel deployment backed up the two changed source files and prior
image, rebuilt only Panel and retained an automatic rollback path. It changed
image `sha256:979e2e31fcd64ffb0ff7de7b4091825eae99202e6b047cd992a4714bbe3618fb`
to `sha256:fc2668fa6cf33b150e29c109bf270ec6faf4594502391fea973245e609053760`.
The protected receipt is retained at
`/home/deploy/oc-cockpit-backups/auth-recovery-20261104T093039Z/receipt.json`.
Panel remained `running/healthy`, Home remained ready, anonymous Home remained
HTTP 401, Auth start remained HTTP 302, and the Catalog retained schema
`contextoctopus.catalog/1`.

The first static deployment attempt stopped before production mutation because
the release gate found current `glob` and `minimatch` advisories in a Storybook
transitive dependency. A reviewed override moved that single dependency chain
to `glob` 14.0.3 and `minimatch` 11.0.4; online and offline audits then reported
zero findings, and both the production and Storybook builds passed. Static
revision `dfd178ad-20261104T0938Z` was then atomically activated.

A fresh anonymous Chromium session inspected the actual public origin. The
expired-flow URL rendered “That sign-in attempt expired,” described the
six-digit email option and produced the clean retry
`/api/auth/start?return_to=%2Fapp`. Following that link reached hosted AuthKit
with `Continue with email`, Google, Microsoft, GitHub, Apple and sign-up. The
official state checksum remained
`2584b2035ebc8757a3920262d7728f3c875c88e6a37fe77d9d5f40a1858b3879`.

Clean-runner workflow `41808663603` subsequently passed for `dfd178ad`,
including the Panel production image, Panel compilation, Web production build,
92 UI contracts and all 13 Cockpit system E2E journeys.

At `2026-11-04T09:49:46Z`, a read-only WorkOS API inspection was reduced to
counts and timestamps before output; it exposed no email, user ID, session ID
or credential. The configured environment contained one verified user created
on October 30, no user created or signed in on November 4, and zero WorkOS
sessions. Official Home independently remained at revision 0 with zero
Accounts and zero Sessions. This rules out a completed provider authentication
that was subsequently lost by the ContextOctopus callback: the current human
attempts have not yet completed at the provider boundary.

## First real Account callback and non-empty restore

The owner completed a fresh WorkOS sign-in from a PC Chrome browser. At
`2026-11-04T09:58:45Z`, official Home advanced from revision 0 to revision 1
and durably created one Account plus one Session. The Account has the complete
`id`, `issuer`, `subject` and verified-email fields. The Session record contains
only `accountId`, timestamps and a digest: no raw session token is persisted.
It expires after the configured seven-day lifetime. No Instance, checkout,
activation or claim was created by sign-in.

A privacy-reduced provider recheck at `2026-11-04T10:00:11Z` reported one
verified WorkOS user, a newest sign-in at `2026-11-04T09:58:44Z`, and one active
WorkOS Session created at `2026-11-04T09:58:45Z`. These independent provider
and Home observations prove that the official callback completed. Browser
confirmation of the returned placement screen and logout/return journey remain
separate acceptance items.

The owner subsequently confirmed that PC Chrome rendered “Where should your
private work system live?”, selected `Sign out`, and completed a fresh return
login. Home advanced from revision 1 to revision 3 and contained exactly one
replacement digest-only Session created at `2026-11-04T10:04:34Z`; the prior
Session was absent. WorkOS independently reported one active Session created
at `2026-11-04T10:04:34Z` and a matching newest sign-in. This accepts the
returned Home, logout revocation and return-login journey.

The first non-empty official-state recovery drill then used the live Panel
image and a read-only state mount. It created and verified a protected backup,
restored that backup into a new isolated mode-0700 directory and proved the
single Account was reproduced with complete identity fields. The backup and
restored state intentionally contained zero Sessions, while the live state
checksum remained
`c814c735282dc331227a604f9c2eaf15a1c3420edd80e36694a6da144242d85c`
before and after, so the browser session was not revoked. The isolated restored
copy was removed after exact comparison. The backup, command receipts and
non-secret drill receipt are retained at
`/home/deploy/oc-cockpit-backups/home-account-restore-drill-20261104T100115Z/`.

## No-charge Preview Billing cutover

The explicit Preview Billing adapter was enabled after its focused production
cutover acquired an independent Ed25519 activation key. This does not configure
Stripe, a payment method or any provider capable of charging money. The live
catalog continues to expose Free as tokenless, Personal Pro as the only
self-service paid-shaped preview, and Enterprise as non-self-service.

The guarded operation proved Panel health, the public health and Catalog
surfaces, anonymous Home protection, the runtime activation key ID and an
unchanged official-state checksum. The non-secret activation key ID is
`9c29b942dfac7390c44dbaa9`; the private key remains only in the protected
mode-0600 deployment environment. The protected receipt and rollback material
are retained at
`/home/deploy/oc-cockpit-backups/preview-billing-20261104T085522Z/`.

The two follow-up clean-runner Cockpit workflows also completed successfully:
run `41803079707` verified the guarded cutover at `331efc4d`, and run
`41803222851` verified the absent-issuer compatibility fix at `2463488a`.
Both traversed the Cockpit Next system E2E step.

At cutover time Home still held no Account or paired Instance, so no production
checkout or activation was created. The complete preview success, failure,
delay, cancellation, idempotency, signature, key-binding and Free-fallback
contracts remain covered by the current focused suites; the authenticated live
journey remains an explicit acceptance item after the first WorkOS Account and
Instance claim exist.

## Deliberately still closed

This cutover does not advertise real paid access. Personal release `0.1.0-rc.1` has
now passed static publication and public byte identity, but its four product
OCI packages remain private until GitHub's one-time visibility confirmation.
Home therefore still advertises no installation command. The backend that
allows verified local and existing-server routes to graduate independently of
Marketplace was deployed with rollback evidence at
`/home/deploy/oc-cockpit-backups/panel-offer-code-fa66d077-20261104T071748Z`;
it remains inert while the four publication values are empty.

Billing is now the explicit no-charge preview adapter; no real payment provider
or payment method is configured. The DigitalOcean Marketplace snapshot remains
an explicit opt-in operation and does not block the two non-provider
placements.

At the final review the live Home contained one official Account, one
digest-only Session and zero Instances. The callback and durable Account issue
are accepted from independent WorkOS and Home observations, and the returned
placement screen plus logout/return journey are accepted from the browser and
replacement-session evidence. Home correctly emits no installation command
while the OCI publication gate remains closed.

## Website, Console and Cockpit visual/navigation unification

The three user-facing surfaces now implement the accepted terminal boundary:
one brand language, a separate Website component kit, and one product UI kit
for Console and Cockpit. The authoritative design is recorded in
`docs/design/30-interfaces/contextoctopus-visual-system.md`; the surface and
condition matrix is recorded in
`docs/briefs/contextoctopus-website-console-cockpit-design.md`.

The released navigation is the explicit chain Website ⇄ Console ⇄ Cockpit.
Website retains public content for signed-in visitors, Console never
automatically opens a private origin, Console actions change from Open to
Continue, Try or Review according to the private health signal, and Cockpit's
product mark returns to Console. A target-Cockpit invitation remains the only
normal Website-to-Cockpit exception.

Repository `master` contains the implementation at `093675ba` (visual and
navigation implementation `65c42039`; anonymous session-probe polish
`093675ba`). Production activated:

- Website release `20261104T120500Z-093675ba`;
- Console/Cockpit Web release `65c42039-visualnav`.

Executed acceptance included:

- Website build, unified-entry contract and cross-surface visual token/mark
  drift gate;
- Cockpit architecture and CSS-token gates plus production build;
- 17/17 core browser contracts and 97/97 complete UI contracts;
- 60 unaffected desktop/mobile axe cases in the complete run, followed by the
  two corrected Probe cases at both viewports, for all 62 critical-or-serious
  cases accepted;
- public root, `/console`, legacy `/app` and `/start`, anonymous `/api/home`,
  and Omnigent completion route smoke;
- fresh public-browser inspection at 1440px and 390px with zero horizontal
  overflow;
- actual anonymous `/cockpit` renewal reaching hosted WorkOS Sign in; and
- production authenticated-Console visual inspection with client-only API
  fixtures. That fixture proves the deployed bundle and responsive state, not
  live Account data.

The final anonymous Website inspection reported zero browser console errors or
warnings. It first probes the existing non-error `/api/me` session surface and
only requests protected `/api/home` for an authenticated principal, avoiding
an expected-but-noisy public 401.
