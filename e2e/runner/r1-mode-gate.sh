#!/usr/bin/env bash
# R1: runner heartbeat endpoint exists and is fail-closed without runner credential.
# New arch: /v1/runner/heartbeat replaces old mode-gate cron probe.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r1
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R1 — /v1/runner/heartbeat is fail-closed without runner credential"
code=$(curl -s -o /tmp/r1.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/heartbeat" \
  -H "Content-Type: application/json" \
  -d '{"runner_id":"probe","hand_ref":"hand://dev","capacity":1,"driver":"prefect","projects":{}}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
a "error field in response" bash -c "python3 -c \"import json; d=json.load(open('/tmp/r1.json')); exit(0 if 'error' in d else 1)\""
rec R1 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code"
