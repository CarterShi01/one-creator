#!/usr/bin/env bash
# Current E2E entrypoint: capability surface, security boundaries, and the
# three release-level Golden Journeys. Historical bespoke task/model-mock
# runners were removed with their product mechanisms.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"

resolve_endpoint() {
  local explicit="${OC_E2E_EP_ORCH:-}"
  if [ -n "$explicit" ]; then
    export OC_E2E_EP_ORCH="$explicit"
    return
  fi
  local base="${OC_GOLDEN_APP_BASE_URL:-${OC_APP_BASE_URL:-}}"
  if [ -z "$base" ] && [ -f "$REPO/.env" ]; then
    base="$(sed -n 's/^OC_APP_PUBLIC_URL=//p' "$REPO/.env" | head -1 | tr -d '"')"
  fi
  base="${base:-http://127.0.0.1:8932}"
  export OC_E2E_EP_ORCH="${base%/}/mcp"
}

resolve_token() {
  [ -n "${OC_APP_TOKEN:-}" ] && return
  [ -n "${OC_E2E_TOKEN:-}" ] && { export OC_APP_TOKEN="$OC_E2E_TOKEN"; return; }
  if [ -f "$REPO/.env" ]; then
    local value
    value="$(sed -n 's/^OC_COCKPIT_TOKEN=//p' "$REPO/.env" | head -1 | tr -d '"')"
    [ -n "$value" ] && export OC_APP_TOKEN="$value"
  fi
}

command="${1:-help}"
shift || true
case "$command" in
  golden)
    cd "$REPO"
    exec uv run python "$HERE/golden/run.py" "$@"
    ;;
  contract)
    cd "$REPO"
    exec uv run python "$HERE/golden/run.py" --mode contract --journey all "$@"
    ;;
  full)
    cd "$REPO"
    exec uv run python "$HERE/golden/run.py" --mode full --journey all "$@"
    ;;
  capability|sweep)
    resolve_endpoint
    resolve_token
    cd "$REPO"
    exec uv run python "$HERE/capability/sweep.py" "$OC_E2E_EP_ORCH" "$@"
    ;;
  boundary)
    resolve_endpoint
    resolve_token
    cd "$REPO"
    exec uv run python "$HERE/capability/boundary.py" "$OC_E2E_EP_ORCH" "$@"
    ;;
  *)
    cat <<'EOF'
usage:
  e2e/run.sh contract
  e2e/run.sh full
  e2e/run.sh golden --mode contract|full --journey all|hand|automation|resident
  e2e/run.sh capability [--json] [--out FILE]
  e2e/run.sh boundary [--json]

contract is free. full performs strict, real-provider, metered regression.
EOF
    [ "$command" = help ] || exit 64
    ;;
esac
