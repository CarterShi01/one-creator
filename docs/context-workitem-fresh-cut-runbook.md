---
doc: runbook
title: "Context / WorkItem P13 fresh-cut runbook"
status: current
summary: "Safely inventory, freeze, back up, and remove legacy Context and WorkItem state"
last_reconciled: "2026-08-16"
---

# Context / WorkItem P13 fresh-cut runbook

This runbook is the operator companion to
`tools/migration/workitem_fresh_cut.py`. It does not replace the immutable handoff or its
human confirmation gate. All manifest, database, backup, restore, and receipt
artifacts stay under `OC_STORAGE_SNAPSHOT_ROOT`; none are committed to the
business repository.

## Safety model

- `OC_STORAGE_ROOT/state/oc.db` is protected inventory. The tool rejects it as
  either a legacy database or a filesystem deletion target.
- Legacy principal databases are retained. Cleanup removes only manifest-bound
  WorkItem, lease, run-event, runner-execution/checkpoint, and WorkItem
  `export_state` rows. Record refs, Session anchors, and Runner presence remain.
- Work Units and recovery exports first move into a same-filesystem quarantine.
  SQLite row removal uses one `BEGIN IMMEDIATE` transaction per legacy database.
  An execution journal makes a crash or retry explicit; it never reports green
  until database and filesystem postconditions pass.
- Destructive mode requires the exact manifest digest, verified backup and
  empty-root restore receipts, the latest green dry-run receipt, and a later
  human confirmation receipt bound to all those digests.

## 1. Baseline and writer freeze

Set the two roots explicitly, prove that snapshots are outside the authority,
run the strict Doctor, and stop every actual writer listed by the deployment.
Do not guess service names. Capture the real commands, exit codes, and stopped
states in a JSON receipt with this minimal shape:

```json
{
  "kind": "writer-service-state-receipt",
  "status": "green",
  "writers": [
    {"name": "deployed-writer-name", "stopped": true, "exit_code": 0}
  ]
}
```

The file may contain additional deployment evidence. It must not contain
tokens, cookies, passwords, database rows, or environment-file contents.

## 2. Inventory and immutable manifest

```bash
set -euo pipefail
: "${OC_STORAGE_ROOT:?}"
: "${OC_STORAGE_SNAPSHOT_ROOT:?}"
test "$(realpath "$OC_STORAGE_ROOT")" != \
  "$(realpath "$OC_STORAGE_SNAPSHOT_ROOT")"
case "$(realpath "$OC_STORAGE_SNAPSHOT_ROOT")/" in
  "$(realpath "$OC_STORAGE_ROOT")/"*) exit 1 ;;
esac

CUT_ID="$(date -u +%Y%m%dT%H%M%SZ)"
CUT_ROOT="$OC_STORAGE_SNAPSHOT_ROOT/context-workitem-fresh-cut/$CUT_ID"
mkdir -m 700 -p "$CUT_ROOT"

mapfile -d '' LEGACY_DBS < <(
  find "$OC_STORAGE_ROOT/state/tenants" -mindepth 2 -maxdepth 2 \
    -type f -name oc.db -print0 | sort -z
)
ARGS=()
for database in "${LEGACY_DBS[@]}"; do ARGS+=(--db "$database"); done

# If export_state was written from a container namespace, bind that one exact
# deployment alias explicitly. Do not add parent directories or scan for aliases.
AUTHORITY_ALIAS_ARGS=(--authority-alias /var/lib/one-creator/storage)

python3 tools/migration/workitem_fresh_cut.py \
  "${ARGS[@]}" \
  "${AUTHORITY_ALIAS_ARGS[@]}" \
  --authority-root "$OC_STORAGE_ROOT" \
  --storage-root "$OC_STORAGE_ROOT/durable/git/projects" \
  --output "$CUT_ROOT/deletion-manifest.json"
MANIFEST_SHA256="$(sha256sum "$CUT_ROOT/deletion-manifest.json" | awk '{print $1}')"
printf '%s  deletion-manifest.json\n' "$MANIFEST_SHA256" \
  > "$CUT_ROOT/deletion-manifest.sha256"
```

Zero legacy databases are valid input. The resulting manifest is green only if
the central database is present and no unexplained old Work Unit, Backlog, or
WorkItem recovery export exists. Pre-ContextProtocol rows may derive their
cleanup-only Work Unit relation from an exact canonical
`kanban://<project>/<unit>` Board ref, but only when the WorkItem project and one
live/archive path agree. This does not create a runtime compatibility reader.

Create the two-sample freeze receipt only after the service-state evidence is
complete:

```bash
python3 tools/migration/workitem_fresh_cut.py \
  --freeze-check \
  --manifest "$CUT_ROOT/deletion-manifest.json" \
  --manifest-sha256 "$MANIFEST_SHA256" \
  --service-state-receipt "$CUT_ROOT/writer-service-state.json" \
  --output "$CUT_ROOT/writer-freeze.json"
```

## 3. Backups

First use the repository primitives to commit and remotely verify durable Git,
and to create every Desk snapshot plus exactly one stopped-source Hermes
provider snapshot. Save their JSON output under `CUT_ROOT`. Snapshot directories
must be outside `OC_STORAGE_ROOT`.

```bash
python3 storage/storage-ops/backup_git.py \
  --storage-root "$OC_STORAGE_ROOT" --commit --push --json \
  > "$CUT_ROOT/durable-git-backup.json"

# Repeat the Desk command for every actual Desk principal.
python3 storage/storage-ops/backup_snapshot.py \
  --storage-root "$OC_STORAGE_ROOT" --channel desk \
  --principal "$DESK_PRINCIPAL" --create \
  --output "$CUT_ROOT/snapshots/desk-$DESK_PRINCIPAL" --json

python3 storage/storage-ops/backup_snapshot.py \
  --storage-root "$OC_STORAGE_ROOT" --channel provider \
  --source-stopped --create \
  --output "$CUT_ROOT/snapshots/provider-hermes" --json
```

Then let the fresh-cut tool call `storage.sqlite_backup.create_backup` and
`verify_backup` for the protected central database and every legacy database,
while binding the Git and filesystem evidence into one receipt:

```bash
DESK_SNAPSHOT_ARGS=()
# Append one exact binding for every Desk snapshot created above:
# DESK_SNAPSHOT_ARGS+=(--desk-snapshot \
#   "$DESK_PRINCIPAL=$CUT_ROOT/snapshots/desk-$DESK_PRINCIPAL")

python3 tools/migration/workitem_fresh_cut.py \
  --backup \
  --manifest "$CUT_ROOT/deletion-manifest.json" \
  --manifest-sha256 "$MANIFEST_SHA256" \
  --writer-freeze-receipt "$CUT_ROOT/writer-freeze.json" \
  --backup-root "$CUT_ROOT/backup-artifacts" \
  --durable-git-receipt "$CUT_ROOT/durable-git-backup.json" \
  "${DESK_SNAPSHOT_ARGS[@]}" \
  --provider-snapshot "$CUT_ROOT/snapshots/provider-hermes" \
  --output "$CUT_ROOT/backup-receipt.json"
```

## 4. Empty-root restore and final dry-run

The restore action calls `storage.sqlite_backup.restore_backup`, restores and
verifies every filesystem snapshot, clones durable Git from its remote into a
brand-new directory, and compares Work Unit/export hashes to the manifest.

```bash
python3 tools/migration/workitem_fresh_cut.py \
  --restore-drill \
  --manifest "$CUT_ROOT/deletion-manifest.json" \
  --manifest-sha256 "$MANIFEST_SHA256" \
  --backup-receipt "$CUT_ROOT/backup-receipt.json" \
  --restore-root "$CUT_ROOT/empty-restore" \
  --output "$CUT_ROOT/restore-receipt.json"

python3 tools/migration/workitem_fresh_cut.py \
  --dry-run \
  --manifest "$CUT_ROOT/deletion-manifest.json" \
  --manifest-sha256 "$MANIFEST_SHA256" \
  --writer-freeze-receipt "$CUT_ROOT/writer-freeze.json" \
  --output "$CUT_ROOT/dry-run-receipt.json"
```

Hash every receipt, run strict Doctor and WorkItem E2E, and write the immutable
`002-core-report.md` with `status: needs-dev`. Stop here. The original handoff is
not confirmation.

## 5. Destructive mode after a later exact confirmation

The later confirmation receipt must name the same manifest digest, every backup
receipt digest, the restore, dry-run, and writer-freeze receipt digests, a signer
and timestamp, and the exact statement:

```text
CONFIRM DESTRUCTIVE CLEANUP <manifest-sha256>
```

Only after that later immutable confirmation may the operator invoke
`--destructive`. Always pass the confirmation file's SHA-256 separately, put the
quarantine under the authority filesystem, and put the execution receipt under
`CUT_ROOT`. Re-running the same command after a crash resumes from the bound
journal and revalidates all receipts; changing any receipt fails closed.
