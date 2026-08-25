#!/usr/bin/env bash
# R4: HITL resume — complete endpoint fail-closed; white-box: selftest_oc_app_client.py.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r4
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R4 — /v1/runner/complete fail-closed; HITL: selftest_oc_app_client.py"
code=$(curl -s -o /tmp/r4.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/complete" \
  -H "Content-Type: application/json" -d '{"runner_id":"probe","run_id":"1","outcome":"done"}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R4 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code"
