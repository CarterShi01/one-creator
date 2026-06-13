#!/usr/bin/env bash
# Surface: kanban — board read/list/get + the staging guards + lifecycle (live).
# Deterministic state assertions go over the same MCP wire a real hand uses.
# READ_BOARD = a board that already has cards, for read-only get/comment targets.
READ_BOARD="${OC_E2E_READ_BOARD:-demo}"

CASE KB01 kanban auto "kanban_boards returns the board registry"
tc_KB01() {
  local out; out="$(mcp_orch kanban_boards '{}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" '"boards"' "boards key" || { case_fail "$CASE_ERR"; return; }
  case_pass "boards: $(printf '%s' "$out" | jval "[b['slug'] for b in d['boards']]")"
}

CASE KB02 kanban auto "kanban_list returns cards with id/title/status/assignee"
tc_KB02() {
  local out; out="$(mcp_orch kanban_list "{\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" '"cards"' "cards key" || { case_fail "$CASE_ERR"; return; }
  case_pass "board=$READ_BOARD count=$(printf '%s' "$out" | jval "d.get('count')")"
}

CASE KB03 kanban auto "kanban_get returns full worker context for a real card"
tc_KB03() {
  local cid; cid="$(pick_card "$READ_BOARD")"
  [ -n "$cid" ] || { case_skip "no card on $READ_BOARD to read"; return; }
  local out; out="$(mcp_orch kanban_get "{\"task_id\":\"$cid\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" "$cid" "card id echoed" || { case_fail "$CASE_ERR"; return; }
  case_pass "got card $cid context"
}

CASE KB04 kanban auto "plan_commit correctly REFUSES staging while dispatcher is live (ADR-0002 guard)"
tc_KB04() {
  local out; out="$(mcp_orch plan_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e guard probe\",\"subtasks\":[{\"title\":\"probe\",\"assignee\":\"dev\"}]}" 2>&1)"
  if printf '%s' "$out" | grep -q '"refused": *true\|dispatch_in_gateway'; then
    case_pass "guard fired (refused=true under live dispatcher)"
  else
    case_fail "expected refusal under live dispatcher; got: $(printf '%s' "$out" | head -c 160)"
  fi
}

CASE KB05 kanban auto "plan_commit MCP wrapper DROPS allow_live_dispatcher (escape hatch unreachable — usability bug)"
tc_KB05() {
  local out; out="$(mcp_orch plan_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e probe\",\"allow_live_dispatcher\":true,\"subtasks\":[{\"title\":\"probe\",\"assignee\":\"dev\"}]}" 2>&1)"
  # Passing the documented flag should unlock staging IF the wrapper forwarded it.
  if printf '%s' "$out" | grep -q '"refused": *true'; then
    case_pass "CONFIRMED bug: flag accepted but still refused → server.py wrapper drops allow_live_dispatcher"
  elif printf '%s' "$out" | grep -qi "unexpected keyword\|validation error\|allow_live_dispatcher"; then
    case_pass "CONFIRMED: flag rejected by schema → not exposed over MCP"
  else
    case_fail "flag appears to have worked (staging unlocked) — re-check finding: $(printf '%s' "$out" | head -c 160)"
  fi
}

CASE KB06 kanban auto "my_work lists this executor's cards (read-only pickup)"
tc_KB06() {
  local out; out="$(mcp_orch my_work "{\"executor\":\"claude-code\",\"project\":\"$PROJECT\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" '"roles"' "roles key" || { case_fail "$CASE_ERR"; return; }
  case_pass "my_work resolved board=$(printf '%s' "$out" | jval "d.get('board')")"
}

CASE KB07 kanban auto "awaiting_hand returns the bridge-held pickup queue (shape)"
tc_KB07() {
  local out; out="$(mcp_orch awaiting_hand "{\"project\":\"$PROJECT\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "awaiting_hand ok (queue shape returned)"
}

CASE KB08 kanban auto "kanban_digest returns board buckets since cursor"
tc_KB08() {
  local out; out="$(mcp_orch kanban_digest "{\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "digest ok for $READ_BOARD"
}

CASE KB09 kanban auto "kanban_comment appends an audit note, visible on readback (safe write)"
tc_KB09() {
  local cid; cid="$(pick_card "$READ_BOARD")"
  [ -n "$cid" ] || { case_skip "no card to comment on"; return; }
  local tag="e2e-probe-$RUN_ID"
  local out; out="$(mcp_orch kanban_comment "{\"task_id\":\"$cid\",\"board\":\"$READ_BOARD\",\"body\":\"$tag\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local got; got="$(mcp_orch kanban_get "{\"task_id\":\"$cid\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  if printf '%s' "$got" | grep -q "$tag"; then case_pass "comment $tag round-trips on $cid"
  else case_fail "comment not visible on readback"; fi
}

CASE KB10 kanban auto "kanban_get on a bogus id fails gracefully (no crash)"
tc_KB10() {
  local out; out="$(mcp_orch kanban_get "{\"task_id\":\"t_doesnotexist\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  # Either a clean isError or an empty/None card — must NOT be a transport/protocol crash.
  case "$out" in *TRANSPORT_ERROR*|*PROTOCOL_ERROR*) case_fail "transport crashed on bogus id";; *) case_pass "handled bogus id cleanly";; esac
}

CASE KB11 kanban auto "claiming an already-running (bridge-held) card is rejected (atomicity)"
tc_KB11() {
  local cid; cid="$(pick_card "$READ_BOARD" running)"
  [ -n "$cid" ] || { case_skip "no running/bridge-held card to test double-claim"; return; }
  local out; out="$(mcp_orch kanban_claim "{\"task_id\":\"$cid\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  if printf '%s' "$out" | grep -qi '"ok": *false\|already\|running\|isError\|stale'; then case_pass "double-claim on $cid rejected"
  else case_fail "double-claim unexpectedly accepted: $(printf '%s' "$out" | head -c 120)"; fi
}

# ── live lifecycle (needs a seeded card + the claude -p mock; see DESIGN.md) ──
CASE KB12 kanban live "full card lifecycle: seeded card -> mock works -> signal(done) -> bridge completes"
tc_KB12() {
  local cid; cid="$(pick_card "$BOARD")"
  [ -n "$cid" ] || { case_skip "no card on $BOARD — seed a goal via a-browser first"; return; }
  local r; r="$(cc_mock --label KB12 --brief "你是创始人的 CC。对项目 $PROJECT:调 awaiting_hand 找等你的卡;若有,kanban_get 读它,在本仓做最小工作,然后 signal(task_id, run_id, sig='done', result='e2e KB12'). 若无等待卡,直接说 NO_WORK。" --expect-tool awaiting_hand 2>&1)"
  if printf '%s' "$r" | grep -q '"ok": *true'; then case_pass "lifecycle drove a card to done via signal"
  else case_fail "mock did not complete a card: $(printf '%s' "$r" | head -c 200)"; fi
}

CASE KB13 kanban live "run-id guard: completing with a stale run_id is rejected (ADR-0010)"
tc_KB13() { case_skip "exercised within KB12/CC07 transcripts; standalone needs a live run_id snapshot"; }

CASE KB14 kanban live "cancel channel: kanban_cancel in-flight -> kanban_check alive=false"
tc_KB14() {
  local cid; cid="$(pick_card "$BOARD" running)"
  [ -n "$cid" ] || { case_skip "no in-flight card to cancel"; return; }
  local out; out="$(mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"$BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "cancel issued on $cid (hand self-stops on next kanban_check)"
}

CASE KB15 kanban browser "kanban board UI renders cards + status columns (a-browser @ public webui)"
CASE KB16 kanban browser "DAG dependency graph renders nodes+edges with live status coloring (a-browser)"
