#!/usr/bin/env bash
# R3: lease fencing — stale run_id is blocked; covered by check_runner_stale_flow.py.
# Black-box: /v1/runner/block endpoint is fail-closed without runner credential.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r3
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R3 — /v1/runner/block fail-closed; stale-flow: oc_app/tests/check_runner_stale_flow.py"
code=$(curl -s -o /tmp/r3.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/block" \
  -H "Content-Type: application/json" -d '{"runner_id":"probe","run_id":"stale"}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R3 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code (white-box: check_runner_stale_flow.py)"
