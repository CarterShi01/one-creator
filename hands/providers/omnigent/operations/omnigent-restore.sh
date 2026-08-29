#!/usr/bin/env bash
# Destructive authority restore with explicit target and a recoverable artifact move.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$repo_root"

source_dir=""
confirmation=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) source_dir="${2:-}"; shift 2 ;;
    --confirm) confirmation="${2:-}"; shift 2 ;;
    *) echo "usage: $0 --from /absolute/backup --confirm EMPTY-OMNIGENT-AND-RESTORE" >&2; exit 2 ;;
  esac
done
if [[ "$confirmation" != "EMPTY-OMNIGENT-AND-RESTORE" || "$source_dir" != /* ]]; then
  echo "ERROR: absolute --from and exact destructive confirmation are required" >&2
  exit 2
fi
source_dir="$(realpath -e "$source_dir")"
for required in manifest.json SHA256SUMS postgres.dump artifacts.tar.gz; do
  [[ -f "$source_dir/$required" ]] || { echo "ERROR: missing $required" >&2; exit 1; }
done
python3 hands/providers/omnigent/validate_backup.py "$source_dir"

read_setting() {
  local name="$1" value=""
  value="${!name:-}"
  if [[ -z "$value" && -f .env ]]; then
    value="$(sed -nE "s/^${name}=//p" .env | tail -1)"
  fi
  printf '%s' "$value"
}
storage_root="$(read_setting OC_STORAGE_ROOT)"
storage_root="${storage_root:-$repo_root/oc-storage}"
if [[ "$storage_root" != /* ]]; then echo "ERROR: OC_STORAGE_ROOT must be absolute" >&2; exit 1; fi
case "$storage_root" in /|/home|/root) echo "ERROR: unsafe OC_STORAGE_ROOT" >&2; exit 1 ;; esac

# Preserve a pre-restore authority backup before replacing anything.
OC_STORAGE_ROOT="$storage_root" "$repo_root/hands/providers/omnigent/operations/omnigent-backup.sh" >/dev/null
docker compose --profile omnigent stop omnigent-server
docker exec oc-omnigent-postgres dropdb -U omnigent --force --if-exists omnigent
docker exec oc-omnigent-postgres createdb -U omnigent omnigent
docker exec -i oc-omnigent-postgres pg_restore -U omnigent -d omnigent \
  --no-owner --no-privileges <"$source_dir/postgres.dump"

provider_data="$storage_root/providers/omnigent/data"
mkdir -p "$provider_data"
if [[ -d "$provider_data/artifacts" ]]; then
  recovery="$provider_data/artifacts.pre-restore-$(date -u +%Y%m%dT%H%M%SZ)"
  mv "$provider_data/artifacts" "$recovery"
  echo "Previous artifacts preserved at $recovery"
fi
tar --no-same-owner --no-same-permissions -C "$provider_data" \
  -xzf "$source_dir/artifacts.tar.gz"
docker compose --profile omnigent up -d omnigent-server
docker compose --profile omnigent ps omnigent-postgres omnigent-server
