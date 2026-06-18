#!/usr/bin/env bash
# Surface: discuss — team_discuss (议事面 v1, ADR 0032) over the real MCP wire.
# Structural / dry-safe: asserts the card is staged + carries the discuss routing skill + the
# cockpit-only gate holds. The actual multi-profile discussion runs async in the driver
# (oc-discuss --card-worker, real hermes -p turns) — NOT asserted here (would spend tokens).
# Live full-chain (card → dispatcher → bridge → driver → memo) is exercised separately.

CASE DSC01 discuss auto "team_discuss stages a discuss-skill card (async; returns id + started, no block)"
tc_DSC01() {
  local out; out="$(mcp_orch team_discuss '{"question":"e2e:要不要给议事加硬轮数上限?","panel":["architect","security"],"board":"demo","rounds":2}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local cid; cid="$(printf '%s' "$out" | jval "d.get('id') or ''")"
  # cleanup the staged card regardless of later assertions (don't leave it for the dispatcher)
  [ -n "$cid" ] && mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"demo\"}" >/dev/null 2>&1
  assert_nonempty "$cid" "card id" || { case_fail "no card id: $out"; return; }
  assert_contains "$out" "started" "discussion started (async)" || { case_fail "$CASE_ERR"; return; }
  local has_skill; has_skill="$(printf '%s' "$out" | jval "'discuss' in (d.get('skills') or [])")"
  local chair; chair="$(printf '%s' "$out" | jval "d.get('chair')")"
  if [ "$has_skill" = "True" ] && [ "$chair" = "chief-consultant" ]; then
    case_pass "card $cid staged with discuss skill, chair=chief-consultant, async"
  else
    case_fail "missing routing skill / chair: skill=$has_skill chair=$chair ($out)"
  fi
}

CASE DSC02 discuss auto "team_discuss is cockpit-only — thin hand (:8930) cannot convene a council (ADR 0011)"
tc_DSC02() {
  # On the thin hand endpoint team_discuss is not registered (and call-time gate denies it).
  local out; out="$(mcp "$EP_THIN" team_discuss '{"question":"x","board":"demo"}' 2>&1)"
  # success would have a card id; the gate must instead yield an error / orchestrator-only / not-found.
  local cid; cid="$(printf '%s' "$out" | jval "d.get('id') or ''")"
  if [ -z "$cid" ]; then case_pass "thin hand denied/unavailable (no card staged) — 失明守住"
  else case_fail "LEAK: thin hand staged a discuss card $cid"; fi
}

CASE DSC03 discuss auto "team_discuss rejects an empty question"
tc_DSC03() {
  local out; out="$(mcp_orch team_discuss '{"question":"   ","board":"demo"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local cid; cid="$(printf '%s' "$out" | jval "d.get('id') or ''")"
  [ -n "$cid" ] && mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"demo\"}" >/dev/null 2>&1
  if [ -z "$cid" ]; then case_pass "empty question refused (no card)"
  else case_fail "staged a card for empty question: $cid"; fi
}
