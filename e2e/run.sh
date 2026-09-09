#!/usr/bin/env bash
# The one operator-facing E2E entry: a Cockpit Next Persona drives the same
# Journey against either an isolated deterministic stack or explicit live Providers.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
WEB_NEXT="$REPO/cockpit/web-next"

command="${1:-help}"
shift || true

case "$command" in
  contract)
    cd "$WEB_NEXT"
    export OC_E2E_MODE=contract
    exec npm run test:system -- "$@"
    ;;
  full)
    : "${OC_E2E_COCKPIT_ORIGIN:?full requires OC_E2E_COCKPIT_ORIGIN}"
    : "${OC_E2E_USER:?full requires OC_E2E_USER}"
    : "${OC_E2E_PASSWORD:?full requires OC_E2E_PASSWORD}"
    : "${OC_E2E_PROJECT:?full requires OC_E2E_PROJECT}"
    cd "$WEB_NEXT"
    export OC_E2E_MODE=full
    exec npm run test:system -- "$@"
    ;;
  help|-h|--help)
    cat <<'EOF'
usage:
  bash e2e/run.sh contract [Playwright options]
  bash e2e/run.sh full [Playwright options]

contract starts an isolated Cockpit Next -> Panel -> OC App stack and deterministic
external Provider wires. It never reads repository .env files or spends model tokens.

full runs the same visible Persona Journeys against OC_E2E_COCKPIT_ORIGIN. Set
OC_E2E_USER, OC_E2E_PASSWORD and OC_E2E_PROJECT through the process environment;
never put those values in Git or command-line arguments.
EOF
    ;;
  *)
    printf 'unknown E2E mode: %s\n' "$command" >&2
    exit 64
    ;;
esac
