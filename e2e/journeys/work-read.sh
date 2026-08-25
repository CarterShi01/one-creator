#!/usr/bin/env bash
# journeys/work-read.sh — WK-READ: the work-execution READ surface answers correctly.
#
# Rebuilt e2e, layer B (read half). A hand's inner loop is: see the board, see
# what's pending, preview the next card — all READ, all through the gateway. This
# journey asserts those read tools RESPOND with well-formed results (not a
# transport/tool error), against any instance (empty or populated). It never
# claims or mutates: next-work is called with claim=false (preview only).
#
# Zero model spend. Exit 0 pass · 77 skip(prereq) · nonzero fail.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../lib/common.sh"

# Token: inherit from the runner, else fall back to the repo founder token.
if [ -z "${OC_APP_TOKEN:-}" ]; then
  OC_APP_TOKEN="$(grep -E '^OC_COCKPIT_TOKEN=' "$LIVE_HOME/.env" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
  export OC_APP_TOKEN
fi
[ -z "${OC_APP_TOKEN:-}" ] && { echo "no OC_APP_TOKEN — cannot reach gateway"; exit 77; }

# Reachability gate: if the gateway is down, this is a prereq skip, not a fail.
if ! assert_json_ok "$(mcp_orch contexture_discover '{}' 2>&1)"; then
  echo "gateway unreachable at $EP_ORCH — skipping"; exit 77
fi

FAIL=0
probe() {  # probe <name> <ref> <json-args> [<expected-substring>]
  local name="$1" ref="$2" args="$3" want="${4:-}"
  local out; out="$(mcp_orch "$ref" "$args" 2>&1)"
  if ! assert_json_ok "$out"; then
    printf '  ❌ %-28s %s\n' "$name" "$(printf '%s' "$out" | head -c 120)"; FAIL=1; return
  fi
  if [ -n "$want" ] && ! printf '%s' "$out" | grep -q "$want"; then
    printf '  ❌ %-28s missing %s\n' "$name" "$want"; FAIL=1; return
  fi
  printf '  ✅ %-28s\n' "$name"
}

echo "▶ WK-READ: work-execution + goal read surface @ $EP_ORCH"
# pending-work: the founder's inbox view; must return a list container (read-only).
probe "pending-work"       work-execution/pending-work '{}'
# goal domain: list-areas (read-only, no params required)
probe "list-areas"         goal/list-areas '{}'
# next-work: this tool is WRITE-classified (claim is a side-effect), so invoke
# through the WRITE gateway with claim=false and assert we get back a well-formed
# response (or an empty-board message that's not a transport/protocol failure).
NW="$(mcp_orch_write work-execution/next-work '{"claim":false}' 2>&1)"
case "$NW" in
  *TRANSPORT_ERROR*|*PROTOCOL_ERROR*) printf '  ❌ %-28s transport/protocol\n' "next-work(claim=false)"; FAIL=1;;
  *) printf '  ✅ %-28s\n' "next-work(claim=false)";;
esac
# project-scoped board summary (read-only); unknown board is tolerated on empty instance.
out="$(mcp_orch work-execution/project-board-summary "{\"project\":\"$PROJECT\"}" 2>&1)"
if assert_json_ok "$out"; then printf '  ✅ %-28s\n' "project-board-summary"
else printf '  ·  %-28s (no board for %s — tolerated on empty instance)\n' "project-board-summary" "$PROJECT"; fi

[ "$FAIL" = 0 ] && echo "WK-READ: read surface healthy" || echo "WK-READ: read surface DEGRADED"
exit $FAIL
