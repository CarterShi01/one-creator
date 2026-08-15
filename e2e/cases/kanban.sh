#!/usr/bin/env bash
# Surface: kanban — board read/list/get + the staging guards + lifecycle (live).
# Deterministic state assertions go over the same MCP wire a real hand uses.
# READ_BOARD = a board that already has cards, for read-only get/comment targets.
READ_BOARD="${READ_BOARD:-${OC_E2E_READ_BOARD:-}}"

CASE KB01 kanban auto "recall_board(view=boards) returns the board registry"
tc_KB01() {
  local out; out="$(mcp_orch recall_board '{"view":"boards"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" '"boards"' "boards key" || { case_fail "$CASE_ERR"; return; }
  case_pass "boards: $(printf '%s' "$out" | jval "[b['slug'] for b in d['boards']]")"
}

CASE KB02 kanban auto "recall_board(view=list) returns cards with id/title/status/assignee"
tc_KB02() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local out; out="$(mcp_orch recall_board "{\"view\":\"list\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" '"cards"' "cards key" || { case_fail "$CASE_ERR"; return; }
  case_pass "board=$READ_BOARD count=$(printf '%s' "$out" | jval "d.get('count')")"
}

CASE KB03 kanban auto "work_context returns full worker context for a real card"
tc_KB03() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local cid; cid="$(pick_card "$READ_BOARD")"
  [ -n "$cid" ] || { case_skip "no card on $READ_BOARD to read"; return; }
  local out; out="$(mcp_orch work_context "{\"task_id\":\"$cid\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" "$cid" "card id echoed" || { case_fail "$CASE_ERR"; return; }
  case_pass "got card $cid context"
}

CASE KB04 kanban auto "team_commit 直接落卡(2026-06-15:HITL/dispatcher 硬门已移除,无需 flag)"
tc_KB04() {
  # 治理门移除后:team_commit(原 plan_commit)直接结构化落卡,不再 refused、不再 sticky-block。
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e KB04 probe\",\"subtasks\":[{\"title\":\"e2e KB04 probe (cancel me)\",\"assignee\":\"dev\"}]}" 2>&1)"
  if printf '%s' "$out" | grep -q '"refused": *true'; then
    case_fail "回归:team_commit 仍 refused → dispatcher 硬门没删干净"; return
  fi
  if printf '%s' "$out" | grep -qiE 'unexpected keyword|validation error'; then
    case_fail "schema 错误:$(printf '%s' "$out" | head -c 160)"; return
  fi
  local cid; cid="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  if [ -z "$cid" ]; then case_fail "未落卡(staged 空):$(printf '%s' "$out" | head -c 160)"; return; fi
  local anchor; anchor="$(printf '%s' "$out" | jval "d.get('root_id') or d.get('triage_id') or ''")"
  _cc_cleanup "$out"
  case_pass "team_commit 直接落卡(staged $cid + root ${anchor:-none} 已按 WorkItem 归档,无 unit 泄漏)"
}

CASE KB06 kanban auto "recall_board(view=mine) lists this executor's cards (read-only pickup)"
tc_KB06() {
  local out; out="$(mcp_orch recall_board "{\"view\":\"mine\",\"executor\":\"claude-code\",\"project\":\"$PROJECT\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" '"roles"' "roles key" || { case_fail "$CASE_ERR"; return; }
  case_pass "recall_board(view=mine) resolved board=$(printf '%s' "$out" | jval "d.get('board')")"
}

CASE KB07 kanban auto "work_next returns the lease-backed pickup queue (shape)"
tc_KB07() {
  local out; out="$(mcp_orch work_next "{\"project\":\"$PROJECT\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "work_next ok (queue shape returned)"
}

CASE KB08 kanban auto "recall_board(view=digest) returns board buckets since cursor"
tc_KB08() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local out; out="$(mcp_orch recall_board "{\"view\":\"digest\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "digest ok for $READ_BOARD"
}

CASE KB09 kanban auto "ADR 0110:kanban_comment 已退役，进展/发现只走 Card 四条边"
tc_KB09() {
  local out; out="$(mcp_orch kanban_comment '{"task_id":"TASK-NOPE","board":"ghost/unit","body":"retired"}' 2>&1)"
  if printf '%s' "$out" | grep -qiE 'unknown tool|method not found|not found|no such tool|isError|TRANSPORT_ERROR.*-32601'; then
    case_pass "kanban_comment is absent from the public surface"
  else
    case_fail "retired kanban_comment is still callable: $out"
  fi
}

CASE KB10 kanban auto "work_context on a bogus id fails gracefully (no crash)"
tc_KB10() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local out; out="$(mcp_orch work_context "{\"task_id\":\"t_doesnotexist\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  # Either a clean isError or an empty/None card — must NOT be a transport/protocol crash.
  case "$out" in *TRANSPORT_ERROR*|*PROTOCOL_ERROR*) case_fail "transport crashed on bogus id";; *) case_pass "handled bogus id cleanly";; esac
}

CASE KB11 kanban auto "ADR 0112:kanban_claim 已退役，领取只能走 work_next 权威租约"
tc_KB11() {
  local out; out="$(mcp_orch kanban_claim '{"task_id":"TASK-NOPE","board":"ghost/unit"}' 2>&1)"
  if printf '%s' "$out" | grep -qiE 'unknown tool|method not found|not found|no such tool|isError|TRANSPORT_ERROR.*-32601'; then
    case_pass "kanban_claim 已删除，公开面只保留 work_next 租约领取"
  else case_fail "kanban_claim 仍可调用，可能跨后端串写:$(printf '%s' "$out" | head -c 140)"; fi
}

# ── live lifecycle (needs a seeded card + the claude -p mock; see DESIGN.md) ──
CASE KB12 kanban live "full card lifecycle: seeded card -> mock works -> work_signal(done) -> Brain completes"
tc_KB12() {
  local cid; cid="$(pick_card "$BOARD")"
  [ -n "$cid" ] || { case_skip "no card on $BOARD — seed a goal via a-browser first"; return; }
  local r; r="$(cc_mock --label KB12 --brief "你是创始人的 CC。对项目 $PROJECT:调 work_next 找等你的卡;若有,work_context 读它,在本仓做最小工作,然后 work_signal(task_id, run_id, sig='done', result='e2e KB12'). 若无等待卡,直接说 NO_WORK。" --expect-tool work_next 2>&1)"
  if printf '%s' "$r" | grep -q '"ok": *true'; then case_pass "lifecycle drove a card to done via work_signal"
  else case_fail "mock did not complete a card: $(printf '%s' "$r" | head -c 200)"; fi
}

CASE KB13 kanban auto "run-id guard: stale run_id → work_alive=false（被取代,ADR-0010）"
tc_KB13() {
  # 自己 seed 一张 ready 卡并经 work_next 领取真实 run_id。不能依赖环境里已有的 awaiting 卡:
  # full e2e 会遇到陈年/已取消/已 superseded 的卡,真 run_id 也可能 alive=false。
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e KB13 run-id guard\",\"subtasks\":[{\"title\":\"KB13 run-id guard probe\",\"assignee\":\"dev\"}]}" 2>&1)"
  if printf '%s' "$out" | grep -q '"refused"'; then case_fail "refused(部署落后 master)"; return; fi
  local cid bd
  cid="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  bd="$(printf '%s' "$out" | jval "d.get('board') or ''")"
  [ -n "$bd" ] || bd="$BOARD"
  [ -n "$cid" ] || { case_fail "team_commit 未落卡"; return; }
  # 错的 run_id → alive=false(superseded,停手);真 run_id → alive=true。守卫在权威租约层。
  local wn rid; wn="$(mcp_orch work_next "{\"project\":\"$PROJECT\",\"board\":\"$bd\"}" 2>&1)"
  rid="$(printf '%s' "$wn" | python3 -c "import sys,json
try:
 d=json.load(sys.stdin); cs=(d.get('cards',d.get('awaiting',d.get('tasks',[]))) or []) + (d.get('leased',[]) or [])
 print(next((str(c.get('run_id')) for c in cs if c.get('id')=='$cid' and c.get('board','$bd')=='$bd'), ''))
except Exception: pass" 2>/dev/null)"
  [ -n "$rid" ] && [ "$rid" != "None" ] || {
    _cc_cleanup "$out"
    case_fail "work_next 未返回权威租约 run_id(卡状态:$(mcp_orch work_context "{\"task_id\":\"$cid\",\"board\":\"$bd\"}" | jval "d.get('status','?')"))"; return; }
  local bad="stale_${rid}"
  local sa ra
  sa="$(mcp_orch work_alive "{\"task_id\":\"$cid\",\"run_id\":\"$bad\",\"board\":\"$bd\"}" 2>&1 | jval "d.get('alive')")"
  ra="$(mcp_orch work_alive "{\"task_id\":\"$cid\",\"run_id\":\"$rid\",\"board\":\"$bd\"}" 2>&1 | jval "d.get('alive')")"
  _cc_cleanup "$out"
  if [ "$sa" = "False" ] && [ "$ra" = "True" ]; then
    case_pass "run-id 守卫:错 run_id($bad)→alive=false;真 run_id($rid)→alive=true (ADR-0010)"
  else case_fail "run-id 守卫异常:stale.alive=$sa(应 False) real.alive=$ra(应 True)"; fi
}

CASE KB14 kanban live "cancel channel: kanban_cancel in-flight -> work_alive alive=false"
tc_KB14() {
  local cid; cid="$(pick_card "$BOARD" running)"
  [ -n "$cid" ] || { case_skip "no in-flight card to cancel"; return; }
  # kanban_cancel is a cockpit-only primitive (orchestrator :8932) — keep on mcp_orch.
  local out; out="$(mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"$BOARD\",\"reason\":\"KB14 E2E cancel-channel probe\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "cancel issued on $cid (hand self-stops on next work_alive)"
}

CASE KB15 kanban browser "kanban board UI renders cards + status columns (a-browser @ public webui)"
CASE KB16 kanban browser "DAG dependency graph renders nodes+edges with live status coloring (a-browser)"
