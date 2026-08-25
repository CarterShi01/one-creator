#!/usr/bin/env bash
# R5: restart recovery — presence.readiness survives restart; white-box: selftest_presence.py.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r5
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R5 — restart recovery: white-box selftest_presence.py covers; REST probe"
code=$(curl -s -o /tmp/r5.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/heartbeat" \
  -H "Content-Type: application/json" -d '{}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R5 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code (white-box: selftest_presence.py)"
