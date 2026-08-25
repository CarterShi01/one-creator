#!/usr/bin/env bash
# R11: role fallback — runner role resolution; presence.readiness covers this.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r11
source "$HERE/lib/runner-common.sh"
export OC_APP_TOKEN="$(grep -E '^OC_COCKPIT_TOKEN=' "$LIVE_HOME/.env" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
echo "▶ R11 — role fallback: team roster via gateway (runner role resolution)"
out="$(mcp_orch contexture_open '{"ref":"team"}' 2>&1)"
n="$(printf '%s' "$out" | python3 -c "import sys,json;d=json.load(sys.stdin);print(len(d.get('roles',[])))" 2>/dev/null)"
a "team roster has ≥20 roles (role fallback source)" bash -c "[ '${n:-0}' -ge 20 ]"
rec R11 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "roles=$n"
