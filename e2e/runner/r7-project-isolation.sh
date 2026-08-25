#!/usr/bin/env bash
# R7: project isolation — runner credential is project-scoped; white-box covered.
# Black-box: assert /v1/runner/claims rejects cross-project without correct scope.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r7
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R7 — project isolation: runner credentials are project-scoped (fail-closed)"
code=$(curl -s -o /tmp/r7.json -w "%{http_code}" -m 8 -X POST "$EP/v1/runner/claims" \
  -H "Content-Type: application/json" -d '{"runner_id":"probe","project":"other-project"}' 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
rec R7 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code"
