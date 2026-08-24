#!/usr/bin/env bash
# Migrate host crontab references after the tracked top-level infra/ retirement.
# Read-only by default. Host state changes only with an explicit --apply.
set -euo pipefail

MODE="${1:---check}"
case "$MODE" in
  --check|--apply) ;;
  *) echo "usage: $0 [--check|--apply]" >&2; exit 2 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OLD_HEARTBEAT="$ROOT/infra/governance/learning_heartbeat.sh"
NEW_HEARTBEAT="$ROOT/storage/storage-ops/learning_heartbeat.sh"
OLD_DOCTOR="$ROOT/infra/governance/doctor.py"
NEW_DOCTOR="$ROOT/ops/observe/doctor.py"

for required in "$NEW_HEARTBEAT" "$NEW_DOCTOR"; do
  [ -f "$required" ] || { echo "missing canonical target: $required" >&2; exit 1; }
done

CURRENT="$(mktemp)"
UPDATED="$(mktemp)"
trap 'rm -f "$CURRENT" "$UPDATED"' EXIT
crontab -l >"$CURRENT" 2>/dev/null || :

if ! grep -F -e "$OLD_HEARTBEAT" -e "$OLD_DOCTOR" "$CURRENT" >/dev/null; then
  echo "PASS host crontab has no retired one-creator infra paths"
  exit 0
fi

echo "retired host crontab references:"
grep -nF -e "$OLD_HEARTBEAT" -e "$OLD_DOCTOR" "$CURRENT"
if [ "$MODE" = "--check" ]; then
  echo "run $0 --apply to migrate them atomically" >&2
  exit 1
fi

python3 - "$CURRENT" "$UPDATED" "$OLD_HEARTBEAT" "$NEW_HEARTBEAT" "$OLD_DOCTOR" "$NEW_DOCTOR" <<'PY'
from pathlib import Path
import sys

source, target, old_heartbeat, new_heartbeat, old_doctor, new_doctor = sys.argv[1:]
body = Path(source).read_text(encoding="utf-8")
body = body.replace(old_heartbeat, new_heartbeat).replace(old_doctor, new_doctor)
Path(target).write_text(body, encoding="utf-8")
PY

mkdir -p "$ROOT/ops/.state"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="$ROOT/ops/.state/crontab-before-infra-to-ops-$STAMP"
cp "$CURRENT" "$BACKUP"
crontab "$UPDATED"

if crontab -l 2>/dev/null | grep -F -e "$OLD_HEARTBEAT" -e "$OLD_DOCTOR" >/dev/null; then
  echo "migration verification failed; restore with: crontab $BACKUP" >&2
  exit 1
fi

echo "PASS host crontab migrated"
echo "rollback: crontab $BACKUP"
