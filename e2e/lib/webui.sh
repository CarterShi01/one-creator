#!/usr/bin/env bash
# webui.sh — webui reachability checks. Per the test plan, INTERACTIVE webui cases
# (pure-chat, kanban UI, team panel) are driven through the Windows a-browser against
# the PUBLIC url (real user path, real login) and recorded via `run.sh record`.
# Deterministic backend state is asserted via brain-mcp (lib/mcp_call.py), which is
# the same data the UI renders. So this file only checks the surface is alive.
set -uo pipefail
[ -n "${E2E_DIR:-}" ] || E2E_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# webui_health <url> -> echoes http code; 200/302(login) both mean "alive"
webui_health() {
  local url="$1"
  curl -sS -m 8 -o /dev/null -w "%{http_code}" "$url/" 2>/dev/null || echo "000"
}

# webui_login_gated <url> -> 0 if the surface enforces auth (302->/login or 401)
webui_login_gated() {
  local url="$1" code
  code="$(curl -sS -m 8 -o /dev/null -w "%{http_code}" "$url/api/team" 2>/dev/null || echo 000)"
  [ "$code" = "401" ] || [ "$code" = "403" ]
}
