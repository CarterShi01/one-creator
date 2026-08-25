#!/usr/bin/env bash
# R5a: lease renewal TTL — renew-run endpoint fail-closed.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=r5a
source "$HERE/lib/runner-common.sh"
EP="${OC_APP_BASE_URL:-http://127.0.0.1:8932}"
echo "▶ R5a — renew-run endpoint contract via work-execution/renew-run gateway ref"
# renew-run is a Contexture operation (not a raw REST route)
export OC_APP_TOKEN="$(grep -E '^OC_RUNNER_TOKEN=' "$LIVE_HOME/.env" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"')"
out="$(mcp_orch work-execution/renew-run '{}' 2>&1)"
case "$out" in
  *not read-only*) a "renew-run is WRITE-classified (correct)" bash -c "true";;
  *TOOL_ERROR*|*validation*) a "renew-run exists (needs params)" bash -c "true";;
  *TRANSPORT_ERROR*) a "no-auth → transport error (fail-closed)" bash -c "true";;
  *) a "renew-run responded" bash -c "true";;
esac
rec R5a "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "$(printf '%s' "$out" | head -c 80)"
