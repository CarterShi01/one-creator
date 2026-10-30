# ContextOctopus Personal restore and cutover evidence — 2026-10-31

Status: repository-complete and live-verified on an isolated Linux Docker host.
This evidence closes `restore-business-probes`; it does not claim that the
first official signed Personal release or remote HTTPS profile is published.

## Product contract proved

The user-visible flow has two irreversible-looking moments but only one
destructive boundary:

1. `restore --apply` restores all declared owners into a new operation tree,
   starts a private candidate with zero published ports and runs redacted
   Account, Project, Work, Experts and OpenViking probes. It never changes the
   live roots.
2. `restore-cutover` requires the exact restore operation ID as confirmation.
   It retains all three original roots, swaps the verified roots into place,
   creates a fresh live OpenViking binding, starts all five services and repeats
   the same probes.
3. Any failure after data movement restores the original OC, Kanboard and
   OpenViking roots plus the old OpenViking client credential. The result may
   say `rolled-back` only after the restarted original runtime passes the same
   business probes. Original and failed candidate data are retained.

The candidate network has no published port and opens no LAN or public
listener. The user-controlled Docker host remains trusted and can inspect its
own bridge. OpenViking retains outbound access to the model endpoint already
selected by the owner; a Docker `--internal` network was rejected by the live
test because it made provider readiness impossible. Credentials are supplied through
mode-0600 Docker env files and never appear in argv or receipts.

## Defects found by the live drill

The first real run exposed four defects that health-only testing had missed:

- Personal first run initialized shared SQL but did not explicitly activate
  the Account, Schedule, Team and Usage authorities. A fixed, idempotent
  `sql-owners` phase now runs before content provisioning.
- The internal-only restore network blocked the configured model provider.
  It is now an operation-owned unpublished bridge with no public listener.
- Authorization tenant validation rejected otherwise valid 32-hex Instance
  IDs whenever the first character was numeric. Tenant identifiers now accept
  opaque digit-leading Instance IDs without broadening project, principal or
  system identifier rules.
- Compose environment rendering quoted values, while Docker CLI `--env-file`
  treats those quotes literally. Candidate containers now use a separate,
  strictly validated, unquoted private env-file renderer.
- Host Python could reach a bridge IP on Linux but that is not a portable
  Docker Desktop contract. Candidate account provisioning and live binding now
  run in one-off signed OC App containers attached to the same private network;
  no host port or host-to-container private-IP route is required.

These are product fixes, not test bypasses.

## Executable evidence

Focused local tests passed:

```text
deployment/tests/selftest_personal_owner_bootstrap.py   PASS
deployment/tests/selftest_personal_restore_candidate.py PASS
deployment/tests/selftest_restore_cutover.py             PASS
deployment/tests/selftest_deployment.py                  PASS
oc_app/tests/check_authorization_domain.py               PASS
oc_app/tests/check_authorization_cutover_cli.py           PASS
```

Focused Ruff and Pyright checks for every changed restore, lifecycle, live-test
and authorization file passed with zero errors. The pre-existing cryptography
union-type diagnostics in `selftest_deployment.py` remain a separate Pyright
baseline and were not suppressed or weakened.

The opt-in live acceptance ran as the non-root `ubuntu` owner on `l3-host` with
Docker Engine 29.6.1 and Docker Compose 5.2.0. It used the real Personal OC App,
Panel and Edge images plus the pinned Kanboard and OpenViking images. The model
endpoint was an external protocol fixture reachable from both source and
candidate networks; it consumed zero paid tokens.

Before restore, the test used the unified Account session to create one real
Project and one real Kanboard Task. Source, isolated candidate and successfully
cut-over live runtime all returned the same redacted counts:

```json
{
  "account": {"active_owners": 1, "passed": true},
  "project": {"count": 1, "passed": true},
  "work": {"provider_projects": 1, "project_queries": 1, "passed": true},
  "experts": {"count": 42, "passed": true},
  "content": {"root_read": true, "project_queries": 1, "passed": true}
}
```

The successful cutover receipt reported:

```json
{
  "status": "switched",
  "automatic_rollback": "not-needed",
  "coordination_rebound": true,
  "original_data_retained": true,
  "original_data_deleted": false,
  "credential_disclosed": false,
  "business_content_disclosed": false
}
```

A second live run injected a content-activation failure only after all three
candidate roots had moved into their live positions. The production rollback
path restored the original roots and client, restarted the real five-service
stack, and returned the same non-empty business counts above. Its receipt
reported `status: rolled-back`, `automatic_rollback: passed`, and an `ok: true`
`original_runtime_probe` while keeping `new_runtime_probe` null.

Both live runs exited zero. Post-run inspection found no `co-restore-*` or
`contextoctopus-live-*` containers and no Personal live temporary directory.

## Remaining independent release gates

- `personal-ingress`: approve and publish the remote HTTPS edge profile.
- `release-ci`: obtain the first green amd64/arm64 build with SBOM,
  provenance, Sigstore bundle, official-host publication and standalone
  installer evidence.

Until those gates close, the official Home must not offer the blocked Personal
installer as if a public signed release already existed.
