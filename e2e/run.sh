#!/usr/bin/env bash
# The one operator-facing E2E entry: a Cockpit Next Persona drives the same
# Journey against either an isolated deterministic stack or explicit live Providers.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
WEB_NEXT="$REPO/cockpit/web-next"

command="${1:-help}"
shift || true

profile="${1:-regression}"
selection_value=""
if [[ "$profile" == -* ]]; then
  profile="regression"
else
  shift || true
fi

selector_mode="$command"
if [[ "$selector_mode" != "contract" && "$selector_mode" != "full" ]]; then
  selector_mode="contract"
fi

case "$profile" in
  regression|smoke|affected)
    selector="$(node "$HERE/select.mjs" "$profile" "" "$selector_mode")"
    ;;
  area|journey|case)
    value="${1:-}"
    shift || true
    selection_value="$value"
    selector="$(node "$HERE/select.mjs" "$profile" "$value" "$selector_mode")"
    ;;
  *)
    printf 'unknown E2E selection: %s\n' "$profile" >&2
    exit 64
    ;;
esac

run_system() {
  local run_mode="$1"
  shift
  set +e
  npm run test:system -- "$@"
  local result=$?
  set -e
  node "$HERE/founder-review.mjs" "$run_mode" "$profile" "$selection_value" "$result"
  exit "$result"
}

case "$command" in
  contract)
    cd "$WEB_NEXT"
    export OC_E2E_MODE=contract
    export OC_E2E_GREP="$selector"
    run_system contract "$@"
    ;;
  full)
    : "${OC_E2E_COCKPIT_ORIGIN:?full requires OC_E2E_COCKPIT_ORIGIN}"
    if [[ -z "${OC_E2E_SESSION_TOKEN:-}" && ( -z "${OC_E2E_USER:-}" || -z "${OC_E2E_PASSWORD:-}" ) ]]; then
      printf 'full requires OC_E2E_SESSION_TOKEN or both OC_E2E_USER and OC_E2E_PASSWORD\n' >&2
      exit 64
    fi
    : "${OC_E2E_PROJECT:?full requires OC_E2E_PROJECT}"
    cd "$WEB_NEXT"
    export OC_E2E_MODE=full
    export OC_E2E_GREP="$selector"
    run_system full "$@"
    ;;
  help|-h|--help)
    cat <<'EOF'
usage:
  bash e2e/run.sh contract [regression|smoke|affected]
  bash e2e/run.sh contract area <name>
  bash e2e/run.sh contract journey <JID>
  bash e2e/run.sh contract case <CID>
  bash e2e/run.sh full <same selection>

contract starts an isolated Cockpit Next -> Panel -> OC App stack and deterministic
external Provider wires. It never reads repository .env files or spends model tokens.

full runs the visible Persona Journeys against OC_E2E_COCKPIT_ORIGIN. Authenticate
with a short-lived OC_E2E_SESSION_TOKEN, or OC_E2E_USER plus OC_E2E_PASSWORD, and
set OC_E2E_PROJECT through the process environment. Full-only real-Agent Journeys
also require the explicit OC_E2E_* host, Agent, workspace and project variables
documented in e2e/README.md. Never put those values in Git or command arguments.

Selecting one Case reruns its containing Journey so its state and prerequisites
remain a real user flow. affected maps Git paths to the smallest Journey set and
falls back to smoke when no business capability path matches.
EOF
    ;;
  *)
    printf 'unknown E2E mode: %s\n' "$command" >&2
    exit 64
    ;;
esac
