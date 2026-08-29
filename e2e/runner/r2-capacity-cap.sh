#!/usr/bin/env bash
# R2: capacity cap — runner context endpoint contract (fail-closed without credential).
# Full capacity gating: hands/runner/tests/selftest_presence.py (white-box).
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r2
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R2 — /v1/runner/context is fail-closed; selftest_presence covers capacity"
code=$(curl -s -o /tmp/r2.json -w "%{http_code}" -m 8 -X GET "$EP/v1/runner/context?card_id=probe&board=demo" 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R2 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code (white-box: selftest_presence.py)"
