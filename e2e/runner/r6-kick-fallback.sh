#!/usr/bin/env bash
# R6: kick fallback — Prefect driver health; white-box: selftest_presence.py.
# Black-box: /v1/runner/claims endpoint exists (already covered by R0).
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r6
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R6 — kick/fallback: Prefect driver health checked by selftest_presence.py"
code=$(curl -s -o /tmp/r6.json -w "%{http_code}" -m 8 "$EP/v1/runner/context?card_id=x&board=b" 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R6 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code"
