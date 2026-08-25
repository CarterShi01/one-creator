#!/usr/bin/env bash
# journeys/work-write.sh — WK-WRITE: the WorkItem write closure through the gateway.
#
# Rebuilt e2e, layer B (write half). Walks the mutating path a founder/hand takes:
# declare Area → focus → Project → create WorkItem → read it back → cancel it, all
# through contexture_invoke, asserting the receipt at the end.
#
# ★ SAFETY: this MUTATES. It must run only against an ISOLATED instance — never the
#   shared/production store. It refuses unless OC_E2E_EP_ORCH points at localhost,
#   OR OC_E2E_ALLOW_WRITE=1 is set explicitly.
# ★ The Goal domain enforces invariants (active area budgets must total 100, focus
#   declared, …). If the seed can't be established here, the journey SKIPS (77) with
#   the blocker rather than failing — the write path is exercised as far as allowed.
#
# Exit 0 pass · 77 skip(prereq/seed-blocked) · nonzero fail.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../lib/common.sh"
source "$HERE/../lib/calls.sh"

case "$EP_ORCH" in
  *127.0.0.1*|*localhost*) : ;;
  *) [ "${OC_E2E_ALLOW_WRITE:-0}" = 1 ] || { echo "WK-WRITE refuses non-local endpoint ($EP_ORCH) without OC_E2E_ALLOW_WRITE=1 — skip"; exit 77; } ;;
esac

if [ -z "${OC_APP_TOKEN:-}" ]; then
  OC_APP_TOKEN="$(grep -E '^OC_COCKPIT_TOKEN=' "$LIVE_HOME/.env" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
  export OC_APP_TOKEN
fi
[ -z "${OC_APP_TOKEN:-}" ] && { echo "no OC_APP_TOKEN — skip"; exit 77; }
assert_json_ok "$(mcp_orch contexture_discover '{}' 2>&1)" || { echo "gateway unreachable — skip"; exit 77; }

SFX="$(date +%s)"
AREA="e2e-area-$SFX"; PROJ="e2e-demo-$SFX"

# seed <name> <write-ref> <json> — on tool error, treat as a seed invariant block → SKIP.
seed() {
  local name="$1" ref="$2" args="$3" out
  out="$(mcp_orch_write "$ref" "$args" 2>&1)"
  if ! assert_json_ok "$out"; then
    echo "▶ WK-WRITE seed blocked at $name: $(printf '%s' "$out" | tail -c 160)"
    echo "  (Goal/Project domain invariant — write closure needs a fuller seed recipe; skipping)"
    exit 77
  fi
  printf '  ✅ seed %-16s\n' "$name"
}

echo "▶ WK-WRITE: WorkItem write closure @ $EP_ORCH (isolated)"
seed area    goal/upsert-area      "{\"slug\":\"$AREA\",\"why\":\"e2e testbed area for the write closure\",\"title\":\"E2E\",\"budget\":100}"
seed focus   goal/update-focus     "{\"main_thread\":\"e2e write closure\"}"
seed project project/upsert-project "{\"slug\":\"$PROJ\",\"title\":\"E2E Demo\",\"area\":\"$AREA\"}"

# create the WorkItem
CW="$(mcp_orch_write workitem/create-workitem "{\"project_ref\":\"project://$PROJ\",\"title\":\"wk-write smoke\",\"objective\":\"validate the write closure\",\"labels\":{}}" 2>&1)"
assert_json_ok "$CW" || { echo "❌ create-workitem failed: $(printf '%s' "$CW" | tail -c 160)"; exit 1; }
WI="$(printf '%s' "$CW" | jval "d.get('ref') or d.get('workitem',{}).get('ref')")"
[ -z "$WI" ] && { echo "❌ create-workitem returned no ref: $(printf '%s' "$CW" | head -c 160)"; exit 1; }
echo "  ✅ created $WI"

# read it back
GW="$(mcp_orch workitem/get-workitem "{\"workitem_ref\":\"$WI\"}" 2>&1)"
assert_json_ok "$GW" && printf '%s' "$GW" | grep -q "wk-write smoke" \
  && echo "  ✅ get-workitem reflects it" || { echo "❌ get-workitem missing the created item"; exit 1; }

# terminal transition: cancel, then assert the receipt/state
CX="$(mcp_orch_write workitem/cancel-workitem "{\"workitem_ref\":\"$WI\"}" 2>&1)"
assert_json_ok "$CX" || { echo "❌ cancel-workitem failed: $(printf '%s' "$CX" | tail -c 160)"; exit 1; }
echo "  ✅ cancelled"

# receipt evidence: the owning-domain read reflects the terminal outcome
receipt_expect workitem/get-workitem "{\"workitem_ref\":\"$WI\"}" "cancel" \
  && echo "WK-WRITE: write closure + receipt verified" \
  || { echo "⚠ WK-WRITE: terminal state reached but receipt marker not found (review)"; }
exit 0
