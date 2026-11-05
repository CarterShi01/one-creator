# Deployment integration verification — 2026-11-05

## Scope and reproducible inputs

- Independent tree: one-creator-hermes-separation-20261105; no commit/push.
- HEAD: `2ac0b08a0a78beeb5dabfd48f5af50aca3e7dbd9` plus uncommitted multi-agent changes. This HEAD is **not** a CI-tested commit of these changes.
- Clean reusable Contexture: adjacent contexture-mcp, commit `27f20868fe74ed4ebe7807c2f5f65572301c8745`; local exact detached clone avoids adjacent working files and SSH/HTTPS origin mismatch.
- Actual source_manager prepare --id contexture also succeeded: vendor/contexture at the same pin. No protected_release WIP copied.
- Local environment: existing Python 3.14 project venv. The Docker target is Python 3.12; real image validation remains CI work.

## Verified product payload

- OC selection: 791 repository files; 869 with the exact Contexture package. All selected Python/stub files syntax-checked, all final bytes compared with trusted receipts.
- Restored generic Information and Notebook profiles plus Markdown bodies; also retained Ambient body. Constructors and full runtime catalog compile succeed.
- Repo-less actual ApplicationServices is cold: no database created before explicit initialization; socket connections forbidden in the probe.
- Read-only Contexture catalog: 79 roles, 62 skills, 334 tools.
- Explicit temporary-only account/schedule/team/usage owner initialization and Minimal Project repository roundtrip succeed. This is not a four-provider deployment or live business E2E.
- DirectoryBoundary/files, owner import and migration adapters, storage layout/schema, project context genres, agents registry and discovery source registry are selected. All runtime role/skill Markdown is compiled through the catalog.
- Installer's ten-file overlay exactly covers the former deployment/providers + ops/recovery COPY roots; only ops/recovery README is omitted. Inherited OC deployment modules plus the overlay import both deployment.contextoctopus and ops.recovery.cli repo-less.

## Artifact authority and local regression matrix

- CI generates trusted source receipts before builds and passes them from outside each image. App requires its receipt; installer requires both inherited App and overlay receipts.
- Exported filesystem rejects missing/extra/changed payload bytes even when an artifact rewrites its own receipt. Compose five-service mismatch, empty artifact, excluded adapter, native payload, dependency registry, symlink/hardlink and unknown-file cases are covered.
- Generic history, unknown JavaScript and third-party lazy Python imports are not blanket-rejected. Dedicated registry dependencies and executable provider markers remain rejected.
- Full deployment, DO ingress, DO first-login, owner bootstrap, restore candidate, restore cutover, release-host transport, public OCI, Marketplace host bundle/contract and 31 boundary tests passed locally.
- Corrected task-TTY dependence in deployment selftest and Python 3.10 leakage in fake release-host transport PATH. Auto first-boot now requires an available private origin.
- Local Packer validation is shell syntax only. An earlier attempt invoked the downloading wrapper before its network behavior was inspected; it was stopped, and the final matrix uses bash -n. No Docker/Cython/cloud billing operation was run.

## Outstanding CI/deployment evidence

- No CI run was triggered or remote CI status queried: network scope was source-fetch only. There is no new published SHA for these uncommitted changes.
- Real linux/amd64 + linux/arm64 builds, locked image dependencies, registry export gates and anonymous digest pulls are pending; synthetic export tar tests are not those results.
- Current personal-runtime manifest remains blocked by release-ci and personal-ingress. Its package-visibility explanation is a checked-in status, not a fresh registry observation.
- Marketplace real snapshot, fresh Droplet first-login, certificate issuance/renewal, reboot, backup/restore and vendor approval remain unverified. No credentials or real provider data accessed.