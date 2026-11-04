# ContextOctopus commercial loop final local gate

Date: 2026-10-31

Language: English is authoritative

Verified source boundary: `4aab960b8cd83c08571d54a7032ff7e3744c9c92`

Scope: the official Home/private Instance product boundary, passwordless
Account lifecycle, preview billing and Instance-bound Plan activation,
Component projection, Personal deployment and recovery contracts, and the
complete offline Agent-interface release gate. This receipt does not claim
that the public Personal release or canonical domain is available.

## Outcome

The local product and release-candidate boundary is green.

- The final uninterrupted offline gate completed 71 steps with status `pass`
  in 671.58 seconds. Its isolated evidence directory was
  `output/verification/contextoctopus-commercial-loop-final` on the verification
  host, from `2026-10-30T23:24:38Z` to `2026-10-30T23:35:50Z`.
- The real-browser contract suite passed 13/13 serial journeys in 7.7 minutes.
  It covered Account admission and member governance, program access, Project,
  Work, Expert Team, Resident, information, mobile, scheduling, resources and
  architecture diagnostics without browser request interception.
- Contexture compiled 82 Roles, 63 Skills and 365 Tools. The application
  exposed 166 human REST routes, 19 architecture facts and 19 owner modules.
- All 34 owner-module behavioral contracts passed. The Plan projection is now
  a declared four-layer owner module and its signed lease, offline grace, Free
  fallback and real scheduling gate are part of that executable contract.
- Panel's 72 Node tests passed. Project details now read the lightweight Team
  roster required to resolve Project Type bindings instead of reporting a
  valid `team/goal` Role as missing.
- The passwordless routing oracle proves the four retired password Tools are
  absent and `account/invite-identity-account` is present. Member session
  revocation is available through the real Cockpit UI and keeps membership and
  authorization intact while requiring the user to authenticate again.
- Runtime and Architecture Hand releases for Claude Code, Codex and Hermes were
  rebuilt with the deterministic producer. Archive review found no unexpected
  business payload change: package/plan digests changed and Claude's digest
  version marker followed them.
- The generated operator runtime contains the explicit
  `OC_RUNTIME_PROFILE=operator` boundary. Personal Compose is catalogued as a
  `personal-instance` entry owned by `deployment/personal` and is executable
  neither by the core operator environment nor by a manual owner runbook.

## Deployable-byte evidence

The Personal image contract and complete Deployment selftest passed against
the same source boundary. Fresh Docker builds completed for:

- `contextoctopus-personal-oc-app:final`;
- `contextoctopus-personal-panel:final`;
- `contextoctopus-personal-edge:final`.

All three carry the exact source revision above. The OC App image imported the
Personal composition with no Hermes, Prefect, Omnigent or SkillOpt package or
module available. A real Edge container returned a healthy `/healthz` and
redirected `/app` exactly to `https://oc.example.com/app`.

The Storage boundary reported zero denied paths, seven reviewed exceptions and
176 structural allowances. The complete custody suite passed its SQL,
passwordless Account, transaction, backup, restore, provider migration,
concurrency, path-race and recovery tests. Mount-namespace-only read-only
checks were skipped because this verification host does not allow `unshare`;
the tests remain present and fail closed rather than being weakened.

The earlier real five-container first boot, non-empty backup/restore cutover and
automatic rollback drills remain recorded in:

- [Personal first run](contextoctopus-personal-first-run-2026-10-31.md);
- [Personal maintenance](contextoctopus-personal-maintenance-2026-10-31.md);
- [Personal restore and cutover](contextoctopus-personal-restore-cutover-2026-10-31.md).

## Identity and payment evidence boundary

Contract-mode browser journeys begin after the external WorkOS authorization
boundary with a short-lived synthetic Account session signed by the isolated
test issuer. They still execute live Account epoch, permission and application
authorization checks. Full/review mode accepts only a real WorkOS-backed
session; the synthetic issuer is deliberately unavailable there.

Preview billing is an explicit, replaceable adapter. It never claims a charge.
Its success, failure, delay, cancellation, idempotency, signed activation and
safe Free downgrade behavior are executable tests. Replacing it with a payment
provider must preserve the neutral checkout/event contract and requires a
separate production review.

## Remaining external gates

Every independent source, architecture, deployment and local verification
slice is complete. Two external publication gates remain:

1. `personal-ingress`: the canonical `contextoctopus.com` route is still
   intercepted by the ICP/certificate boundary described in
   [the public-entry review](contextoctopus-public-entry-review-2026-10-31.md).
   The existing `oc.enjoyapier.cloud` fallback remains the reviewed entry.
2. `release-ci`: the manual master-only GitHub workflow has not produced and
   published the first multi-architecture, SBOM/provenance/Sigstore-backed
   Personal release and immutable installer. The restricted official-host
   package, receiver and pinned-SSH transport now pass offline acceptance, but
   no public bytes or receipt exist. SSH push access is not GitHub API
   authorization, so this host cannot honestly dispatch or approve the first
   workflow run.

Home therefore continues to fail closed: it does not emit an installation
command or advertise the unpublished Personal runtime as Ready.
