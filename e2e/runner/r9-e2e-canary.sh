#!/usr/bin/env bash
# R9: e2e canary — all five runner REST routes exist on oc-app.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r9
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R9 — canary: all 5 runner REST routes exist (fail-closed, not 404)"
PASSED=0 TOTAL=0
for spec in "POST /v1/runner/heartbeat" "POST /v1/runner/claims" \
            "GET /v1/runner/context" "POST /v1/runner/block" "POST /v1/runner/complete"; do
  meth="${spec% *}"; path="${spec#* }"
  code=$(curl -s -o /dev/null -w "%{http_code}" -m 6 -X "$meth" "$EP$path" \
    -H "Content-Type: application/json" -d '{}' 2>/dev/null)
  TOTAL=$((TOTAL+1))
  if [ "$code" = "401" ] || [ "$code" = "403" ]; then
    echo "  ✅ $meth $path → $code (endpoint exists, fail-closed)"
    PASSED=$((PASSED+1))
  else
    echo "  ❌ $meth $path → $code (expected 401/403)"; FAILED=1
  fi
done
rec R9 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "routes=$PASSED/$TOTAL"
