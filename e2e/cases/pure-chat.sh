#!/usr/bin/env bash
# Surface: pure-chat — the brain-free ChatGPT-style composer dimension.
# UI cases run via Windows a-browser against the public URL (recorded with `run.sh record`).

CASE PC01 pure-chat auto    "webui local surface is alive (200/302)"
tc_PC01() {
  local code; code="$(webui_health "$WEBUI_LOCAL")"
  case "$code" in
    200|302) case_pass "webui $WEBUI_LOCAL -> $code";;
    000|000000|0000*) case_skip "webui not running at $WEBUI_LOCAL (local master-up only starts oc-app+prefect+kanboard)";;
    *) case_fail "webui unreachable (got $code)";;
  esac
}

CASE PC02 pure-chat auto    "webui enforces auth (anonymous /api/team blocked)"
tc_PC02() {
  local code; code="$(webui_health "$WEBUI_LOCAL")"
  case "$code" in 000*|0000*) case_skip "webui not running (start hermes-webui to test auth gate)"; return;; esac
  if webui_login_gated "$WEBUI_LOCAL"; then case_pass "anonymous /api/team is 401/403 (auth enforced)"
  else case_fail "/api/team not auth-gated — anonymous access risk"; fi
}

CASE PC03 pure-chat browser "login at tailnet webui (\$WEBUI_PUBLIC, 9443) with HERMES_WEBUI_PASSWORD succeeds"
CASE PC04 pure-chat browser "switch composer chip to pure-chat; send msg; streamed reply, NO tool/kanban activity"
CASE PC05 pure-chat browser "pure-chat multi-turn keeps context (follow-up references prior turn)"
CASE PC06 pure-chat browser "toggle back to brain mode; same kind of msg now engages the agent (tools visible) — proves toggle is real"
CASE PC07 pure-chat browser "pure-chat leaves NO trace: after a pure-chat session, oc-e2e-demo board + recall_memory(list) unchanged (operator runs, then assert)"
