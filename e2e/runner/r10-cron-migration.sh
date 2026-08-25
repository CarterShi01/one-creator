#!/usr/bin/env bash
# R10: cron migration — Prefect replaces old cron; cron operations via oc-app gateway.
# White-box: distribution-contract selftest covers Prefect client.
# Black-box: assert cron operations exist in Contexture gateway.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r10
source "$HERE/lib/runner-common.sh"
export OC_APP_TOKEN="$(grep -E '^OC_COCKPIT_TOKEN=' "$LIVE_HOME/.env" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
echo "▶ R10 — cron migration: Prefect replaces old cron; verify cron ops in gateway"
out="$(mcp_orch contexture_open '{"ref":"schedule"}' 2>&1)"
n="$(printf '%s' "$out" | python3 -c "import sys,json;d=json.load(sys.stdin);print(len(d.get('tools',[])))" 2>/dev/null)"
a "schedule domain exposes ≥5 cron tools (Prefect-backed)" bash -c "[ '${n:-0}' -ge 5 ]"
rec R10 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "schedule_tools=$n"
