#!/usr/bin/env bash
# R12: card tool policy — runner's tool usage is gated by project_gate.py.
# White-box: distribution/lifecycle/claude_code/lib/project_gate.py.
# Black-box: /v1/runner/context endpoint exists and is fail-closed.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r12
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R12 — card tool policy: /v1/runner/context fail-closed; gate in project_gate.py"
code=$(curl -s -o /tmp/r12.json -w "%{http_code}" -m 8 \
  "$EP/v1/runner/context?card_id=test&board=demo" 2>/dev/null)
a "no-auth → 401/403" bash -c "[ '$code' = 401 ] || [ '$code' = 403 ]"
# White-box: project_gate handles mcp__oc-app__work-execution__next-work tool name
a "project_gate covers new tool names" bash -c \
  "grep -q 'work-execution/next-work' '$REPO_DIR/distribution/lifecycle/claude_code/lib/project_gate.py'"
rec R12 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "http=$code"
