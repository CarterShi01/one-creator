#!/usr/bin/env bash
# Consistent Omnigent authority backup: PostgreSQL plus artifact directory.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$repo_root"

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
if [[ "$storage_root" != /* ]]; then
  echo "ERROR: OC_STORAGE_ROOT must be absolute" >&2
  exit 1
fi
case "$storage_root" in /|/home|/root) echo "ERROR: unsafe OC_STORAGE_ROOT" >&2; exit 1 ;; esac

backup_root="${OC_OMNIGENT_BACKUP_ROOT:-$storage_root/backups/omnigent}"
if [[ "$backup_root" != /* ]]; then
  echo "ERROR: OC_OMNIGENT_BACKUP_ROOT must be absolute" >&2
  exit 1
fi
case "$backup_root" in /|/home|/root|"$storage_root") echo "ERROR: unsafe backup root" >&2; exit 1 ;; esac

docker inspect oc-omnigent-postgres >/dev/null 2>&1 || {
  echo "ERROR: oc-omnigent-postgres does not exist" >&2; exit 1;
}
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup_root"
stage="$(mktemp -d "$backup_root/.stage-$stamp-XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT

docker exec oc-omnigent-postgres pg_dump -U omnigent -d omnigent --format=custom \
  --no-owner --no-privileges >"$stage/postgres.dump"

provider_data="$storage_root/providers/omnigent/data"
if [[ -d "$provider_data/artifacts" ]]; then
  tar -C "$provider_data" -czf "$stage/artifacts.tar.gz" artifacts
else
  tar -czf "$stage/artifacts.tar.gz" --files-from /dev/null
fi

(
  cd "$stage"
  sha256sum postgres.dump artifacts.tar.gz > SHA256SUMS
)
cat >"$stage/manifest.json" <<EOF
{
  "schema": "oc.omnigent-backup/1",
  "created_at": "$stamp",
  "upstream_commit": "8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e",
  "contents": ["postgres.dump", "artifacts.tar.gz", "SHA256SUMS"]
}
EOF
python3 hands/providers/omnigent/validate_backup.py "$stage" >/dev/null
chmod -R go-rwx "$stage"
target="$backup_root/$stamp"
mv "$stage" "$target"
trap - EXIT
printf '%s\n' "$target"
