#!/usr/bin/env bash
# Build and start the pinned Omnigent Canary profile without exposing it publicly.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../../.."

read_setting() {
  local name="$1" value=""
  value="${!name:-}"
  if [[ -z "$value" && -f .env ]]; then
    value="$(sed -nE "s/^${name}=//p" .env | tail -1)"
  fi
  printf '%s' "$value"
}

require_secret() {
  local name="$1" value
  value="$(read_setting "$name")"
  if [[ ${#value} -lt 24 ]]; then
    echo "ERROR: $name must be set to an independent 24+ character secret" >&2
    exit 1
  fi
  export "$name=$value"
}

require_hex_secret() {
  local name="$1" value
  value="$(read_setting "$name")"
  if [[ ${#value} -lt 64 || $(( ${#value} % 2 )) -ne 0 || ! "$value" =~ ^[0-9a-fA-F]+$ ]]; then
    echo "ERROR: $name must be a 32+ byte hex secret (generate with: openssl rand -hex 32)" >&2
    exit 1
  fi
  export "$name=$value"
}

require_secret OC_OMNIGENT_POSTGRES_PASSWORD
require_hex_secret OC_OMNIGENT_ACCOUNTS_COOKIE_SECRET
require_secret OC_OMNIGENT_INIT_ADMIN_PASSWORD

python3 hands/providers/omnigent/verify_source.py
python3 hands/providers/omnigent/materialize_agents.py --check

storage_root="$(read_setting OC_STORAGE_ROOT)"
if [[ -z "$storage_root" ]]; then
  storage_root="$(pwd)/oc-storage"
elif [[ "$storage_root" != /* ]]; then
  echo "ERROR: OC_STORAGE_ROOT must be absolute" >&2
  exit 1
fi
case "$storage_root" in
  /|/home|/root) echo "ERROR: refusing broad OC_STORAGE_ROOT=$storage_root" >&2; exit 1 ;;
esac
export OC_STORAGE_ROOT="$storage_root"
mkdir -p "$storage_root/providers/omnigent/postgres" \
  "$storage_root/providers/omnigent/data"

compose=(docker compose -f docker-compose.yml)
"${compose[@]}" --profile omnigent up -d --build omnigent-postgres omnigent-server
"${compose[@]}" --profile omnigent ps omnigent-postgres omnigent-server
