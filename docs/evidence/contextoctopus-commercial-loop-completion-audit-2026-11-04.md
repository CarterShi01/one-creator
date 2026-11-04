# ContextOctopus commercial loop completion audit

Date: 2026-11-04

Language: English is authoritative

Reviewed source: `7f4832aa4146a54929adb6898bd20306e1f25282`

This audit tests the full Goal rather than redefining completion around the
implemented subset. “Contract green” means current executable code proves the
behavior in an isolated environment. “Live green” requires the corresponding
production user journey or provider observation; one cannot substitute for the
other.

## Current decision

The software boundary is substantially implemented and the anonymous official
entry and first real Account callback are live, but the Goal is not complete.
The natural-user installation, real Instance claim and live Preview Billing
activation cannot be accepted while the product OCI packages are private.
Recommended cloud additionally lacks Marketplace and fresh-provider
acceptance.

## Requirement ledger

| Goal requirement | Current executable evidence | Current live evidence | Verdict |
| --- | --- | --- | --- |
| One website entry and official Home | `/app`, official/private session separation, Home store and Catalog are covered by Panel and browser contracts | website 200; `/app` reached WorkOS; one verified callback created an Account and digest-only Session; sign-out revoked it and return login issued a new one; Catalog 200 | Admission, logout and return login green |
| Account, Instance, Plan and Component management | Panel 74/74 covers durable Account, Instance binding, optimistic Components, Plan and activation projection | Home revision 1 has 1 Account, 1 Session and 0 Instances | Account issuance green; Instance, live Plan and Components open |
| Local installation | immutable installer, first-run, model onboarding, claim and five-service lifecycle are covered by Deployment tests and an isolated Docker drill | verified release bytes are public, but required GHCR images are private and no install command is advertised | Blocked at anonymous OCI publication |
| Existing-server installation | same signed release, coexistence doctor, explicit public origin and claim contract are covered by Deployment tests | same publication blocker; no natural-user server install has run | Blocked at anonymous OCI publication |
| Recommended-cloud installation | DigitalOcean metadata, ingress, Packer candidate and first-login contracts are executable | no Marketplace URL, approved snapshot, fresh Droplet, renewal/reboot or Vendor Portal acceptance | External provider acceptance missing |
| Claim, health and open Cockpit | proof-of-possession, replay/expiry/theft rejection, heartbeat, owner bootstrap and identity handoff tests pass | no live claimed Instance exists | Contract green; live journey missing |
| Invitation and private authorization | current Account domain, identity, recovery and HTTP suites pass; no local password path remains | no production invited member has completed admission | Regression green; live acceptance missing |
| Cockpit to Omnigent SSO | OIDC provider tests, Panel admission projection and current UI/system contracts pass | the production Account has no claimed Instance through which to exercise the handoff | Regression green; live acceptance missing |
| Verifiable Mock payment | Preview success, failure, delay, cancel, replay/idempotency and browser UI contracts pass | production is now explicitly `preview`, no-charge, with activation key `9c29b942dfac7390c44dbaa9`; no checkout exists | Enabled safely; live activation missing |
| Instance-bound signed activation and safe Free downgrade | activation signature/key/time/catalog tests and OC `check_plan_access` pass, including offline grace, Free fallback and scheduling mutation gate | production signer is healthy; no paired Instance has fetched a lease | Contract and signer green; live lease missing |
| Deployment versus Distribution | Deployment lifecycle and Distribution Agent-only facade are separate; current facade, bootstrap and Omnigent-connect tests pass | no public Personal Instance is ready for a post-ready Distribution handoff | Boundary green; live sequence missing |
| Recovery and rollback | Home backup/verify/isolated restore, Personal recovery contracts and guarded production receipts exist | a second production drill preserved the live Account, stripped all Sessions from the backup, restored it exactly in isolation and left live state unchanged | Green for current non-empty Account state |
| Documentation, CI and remote master | detailed design, packaging, implementation plan and evidence are committed; current infra, Cockpit and OC gates are green | production and GitHub states are independently inspected | Green, subject to the open journeys above |

## Current focused revalidation

On the reviewed source boundary:

- Panel completed 73 tests with zero failures, including Home backup, billing,
  claim, identity handoff, installation offer, Components and Omnigent OIDC;
- Account domain, identity, invitation/recovery, HTTP session, device and
  retired-password contracts passed;
- signed Plan cache, offline grace, Free fallback and the real scheduling gate
  passed;
- the OC Distribution facade passed; and
- Distribution single-facade bootstrap and Omnigent connection completed 13
  tests with zero failures.

The hosted-sign-in recovery slice also passed the complete 74-test Panel
suite, the 69-journey Chromium smoke contract, all 62 desktop/mobile critical
or serious accessibility checks, the 17-test browser core contract, the
five-journey bounded human-wait navigation contract, production and Storybook
builds, and online plus offline dependency audits with zero findings. It maps
only cancellation, expiry, or a generic failure into the browser URL; raw
provider detail is never reflected. A historical test conflict found by the
full gate was resolved in favor of the later explicit product contract:
mobile HITL messages may retain Chat and expose only the URL produced by the
validated `messageExecutionHref` boundary, never a URL parsed directly from
message fields.

Clean-runner workflow `41808663603` then passed on source `dfd178ad`: Panel
production-image construction and compilation, Web type/lint/production build,
92 UI contracts and all 13 Cockpit system E2E journeys completed successfully.
This is the remote acceptance boundary for both the sign-in recovery and the
transitive dependency remediation.

The prior code boundary `bdbd9d34` also completed the clean-runner infra,
Cockpit system E2E and complete offline architecture workflows. The two
Preview Billing cutover commits change only the guarded operations script. In
addition to the successful guarded production run and protected receipt, both
resulting Cockpit clean-runner workflows completed successfully: run
`41803079707` for `331efc4d` and run `41803222851` for `2463488a`. Each passed
the UI contracts and Cockpit Next system E2E boundary rather than relying only
on local shell syntax or the production mutation result.

## Remaining acceptance sequence

1. Change the four product GHCR packages to public in GitHub's package UI.
2. Re-run the exact anonymous six-image digest verifier and only then publish
   the retained `0.1.0-rc.1` offer into Home.
3. Run the advertised local and existing-server installer paths, claim an
   Instance, verify health and open its private Cockpit.
4. Exercise Components, no-charge Preview purchase, signed lease refresh, the
   paid scheduling mutation, Free downgrade, invitation and Omnigent SSO on
   that real claimed Instance.
5. Treat recommended cloud separately: complete Marketplace snapshot,
   fresh-Droplet ingress/certificate renewal/reboot and Vendor Portal review,
   or retain it as the explicitly proven external provider blocker allowed by
   the implementation plan.
6. Inspect official storage after these journeys to prove it still contains no
   Project, Work, Expert Team or Agent-history payload.

Until steps 1 and 2 pass, Home correctly emits no installation command. Until
steps 3 through 5 pass, contract evidence must not be presented as a completed
natural-user commercial loop.

A privacy-reduced WorkOS directory inspection at `2026-11-04T10:00:11Z`
subsequently reported one verified user, a November 4 sign-in and one active
WorkOS Session. Home independently advanced to revision 1 with one complete
issuer/subject Account and one digest-only Session expiring after seven days.
It still contains zero Instances, checkouts, activations or claims.

The protected non-empty-state recovery drill at
`/home/deploy/oc-cockpit-backups/home-account-restore-drill-20261104T100115Z/`
backed up source revision 1, verified it, restored revision 2 into a separate
empty directory, reproduced the Account exactly and retained zero Sessions in
the backup boundary. The temporary restored state was removed after comparison;
the live state checksum remained
`c814c735282dc331227a604f9c2eaf15a1c3420edd80e36694a6da144242d85c`.

The owner then confirmed the returned placement Home in PC Chrome, signed out
and completed a fresh return login. Home advanced from revision 1 to revision
3 and retained exactly one Session created at `2026-11-04T10:04:34Z`; the
earlier digest was absent. WorkOS independently reported one active Session
created at the same time. The official admission/logout/return journey is now
accepted.
