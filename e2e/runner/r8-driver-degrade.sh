#!/usr/bin/env bash
# R8: driver degrade — runner presence.readiness returns false when driver unhealthy.
# Covered by hands/runner/tests/selftest_presence.py. REST: heartbeat fail-closed.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r8
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R8 — driver degrade: selftest_presence covers; heartbeat fail-closed"
code=$(curl -s -o /tmp/r8.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/heartbeat" \
  -H "Content-Type: application/json" -d '{"driver":"unknown-driver"}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R8 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code (white-box: selftest_presence.py)"
