#!/usr/bin/env bash
# R0: runner claims idempotency — black-box REST fail-closed probe.
# Full idempotency: hands/runner/tests/selftest_oc_app_client.py (white-box).
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r0
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R0 — /v1/runner/claims is fail-closed without runner credential"
code=$(curl -s -o /tmp/r0.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/claims" \
  -H "Content-Type: application/json" -d '{"runner_id":"probe","hand_ref":"hand://dev"}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
a "response is JSON" python3 -c "import json; json.load(open('/tmp/r0.json'))"
rec R0 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code"
