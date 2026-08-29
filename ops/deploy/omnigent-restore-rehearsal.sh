#!/usr/bin/env bash
# Non-destructive restore rehearsal in a disposable PostgreSQL tmpfs.
set -euo pipefail

source_dir=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) source_dir="${2:-}"; shift 2 ;;
    *) echo "usage: $0 --from /absolute/backup" >&2; exit 2 ;;
  esac
done
if [[ "$source_dir" != /* ]]; then
  echo "ERROR: an absolute --from path is required" >&2
  exit 2
fi
source_dir="$(realpath -e "$source_dir")"
for required in manifest.json SHA256SUMS postgres.dump artifacts.tar.gz; do
  [[ -f "$source_dir/$required" ]] || { echo "ERROR: missing $required" >&2; exit 1; }
done
python3 external/execution/omnigent/validate_backup.py "$source_dir"

container="oc-omnigent-restore-rehearsal-$$"
cleanup() {
  docker stop "$container" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker run -d --rm --name "$container" \
  --tmpfs /var/lib/postgresql/data:rw,size=256m \
  -e POSTGRES_DB=omnigent \
  -e POSTGRES_USER=omnigent \
  -e POSTGRES_PASSWORD=rehearsal-only \
  postgres:16-alpine >/dev/null

ready=false
for _attempt in $(seq 1 30); do
  if docker exec "$container" pg_isready -U omnigent -d omnigent >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 1
done
if [[ "$ready" != true ]]; then
  docker logs "$container" >&2
  echo "ERROR: rehearsal database did not become ready" >&2
  exit 1
fi

docker exec -i "$container" pg_restore -U omnigent -d omnigent \
  --no-owner --no-privileges <"$source_dir/postgres.dump"

table_count="$(docker exec "$container" psql -U omnigent -d omnigent -Atc \
  "select count(*) from pg_catalog.pg_tables where schemaname not in ('pg_catalog','information_schema');")"
if [[ ! "$table_count" =~ ^[0-9]+$ || "$table_count" -lt 1 ]]; then
  echo "ERROR: restored database contains no application tables" >&2
  exit 1
fi

gzip -t "$source_dir/artifacts.tar.gz"
artifact_entries="$(tar -tzf "$source_dir/artifacts.tar.gz" | awk 'END { print NR + 0 }')"
printf 'restore rehearsal passed: tables=%s artifact_entries=%s\n' \
  "$table_count" "$artifact_entries"
