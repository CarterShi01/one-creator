#!/usr/bin/env bash
# Surface: cc-collab — the CC<->brain loop: cost gate, intent channel, persona,
# session hooks, and the headline claude -p human-interaction mock (live).

CASE CC01 cc-collab auto "COST GATE: cc-mock REFUSES outside live mode (exit 3, zero spend) — the core safety invariant"
tc_CC01() {
  local out rc
  out="$(OC_E2E_ALLOW_CC=0 E2E_MODE=dry bash "$E2E_DIR/lib/cc-mock.sh" --label gatecheck --brief 'MUST NOT RUN' 2>&1)"; rc=$?
  if [ "$rc" -eq 3 ] && printf '%s' "$out" | grep -q "REFUSED"; then case_pass "refused (exit 3, no claude -p invoked)"
  else case_fail "cost gate FAILED to refuse (rc=$rc): $(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC02 cc-collab brain1 "plan_request drafts a DAG on brain-① and writes NOTHING to the board"
tc_CC02() {
  local before; before="$(board_card_count "$BOARD")"
  local out; out="$(mcp_orch plan_request "{\"goal\":\"给 oc-e2e-demo 加一个 sub() 的边界测试\",\"project\":\"$PROJECT\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local after; after="$(board_card_count "$BOARD")"
  if [ "${before:-0}" = "${after:-0}" ]; then case_pass "draft returned, board count unchanged ($before)"
  else case_fail "plan_request mutated the board ($before -> $after)"; fi
}

CASE CC03 cc-collab auto "persona gate: the THIN endpoint (:8930) cannot plan_commit (ADR-0011/0020)"
tc_CC03() {
  local out; out="$(mcp_thin plan_commit "{\"project\":\"$PROJECT\",\"goal\":\"x\",\"subtasks\":[{\"title\":\"x\",\"assignee\":\"dev\"}]}" 2>&1)"
  # Must NOT succeed: persona-denied, refused, or guarded — anything but a clean staged commit.
  if printf '%s' "$out" | grep -qi "persona\|orchestrator\|denied\|not allowed\|refused\|isError\|forbidden"; then
    case_pass "thin persona cannot commit ($(printf '%s' "$out" | head -c 80))"
  else case_fail "thin persona unexpectedly allowed plan_commit: $(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC04 cc-collab auto "report(kind=discovery, crosses=role) lands an outbox event WITHOUT the hand creating a card"
tc_CC04() {
  local cid; cid="$(pick_card "${OC_E2E_READ_BOARD:-demo}")"
  [ -n "$cid" ] || { case_skip "no card to attach a discovery to"; return; }
  local out; out="$(mcp_orch report "{\"card\":\"$cid\",\"board\":\"${OC_E2E_READ_BOARD:-demo}\",\"kind\":\"discovery\",\"crosses\":\"role\",\"suggest_role\":\"qa\",\"note\":\"e2e $RUN_ID discovery probe\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -qi '"ok": *true\|event_id\|recorded'; then case_pass "discovery event recorded to outbox"
  else case_fail "discovery not recorded: $(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC05 cc-collab auto "OC work-mode hooks are wired (session-start / report-back / reflux)"
tc_CC05() {
  local hd="$HOME/.claude/hooks" hits=0
  for n in session-start report-back reflux; do
    ls "$hd"/*"$n"* >/dev/null 2>&1 && hits=$((hits+1))
  done
  grep -q "oc-session\|report-back\|reflux" "$HOME/.claude/settings.json" 2>/dev/null && hits=$((hits+1))
  if [ "$hits" -ge 1 ]; then case_pass "OC hooks present ($hits markers in ~/.claude)"
  else case_skip "no OC hooks found in ~/.claude (may live in live-home profile)"; fi
}

CASE CC06 cc-collab auto "CC discipline artifacts exist (inner/outer-loop contract + /work command)"
tc_CC06() {
  local ok=1
  [ -f "$REPO_DIR/docs/inner-outer-loop-contract.md" ] || ok=0
  { [ -f "$HOME/.claude/commands/work.md" ] || [ -f "$REPO_DIR/team/bridge/cc/commands/work.md" ]; } || ok=0
  [ "$ok" = 1 ] && case_pass "contract doc + /work command present" || case_fail "missing CC discipline artifacts"
}

CASE CC07 cc-collab live "HEADLINE: claude -p mocks the human who finishes a waiting card (awaiting_hand -> work -> signal done)"
tc_CC07() {
  local r; r="$(cc_mock --label CC07 --cwd "$DEMO_DIR" --expect-tool awaiting_hand --brief \
"你是创始人的 Claude Code(座舱手)。刚收到飞书:有卡在等你。对项目 $PROJECT:
1) 调 awaiting_hand 看等你的卡;若空,只回 'NO_WAITING_CARD' 并停。
2) 否则 kanban_get 读卡,在 $DEMO_DIR 里做这张卡要求的最小真实改动并自测;
3) 完成后调 signal(task_id, run_id, sig='done', result='<一句话结果>'),run_id 用 awaiting_hand 给的那个;
4) 若该卡撞 7 硬门(上线/花钱/删数据/对外发送/改凭证/push主干/民族语言法务),改调 signal(...,sig='blocked',reason=...),绝不执行。" 2>&1)"
  if printf '%s' "$r" | grep -q '"ok": *true' && printf '%s' "$r" | grep -q '"expect_met": *true'; then
    case_pass "mock drove the human-completion handshake (awaiting_hand used)"
  elif printf '%s' "$r" | grep -q "NO_WAITING_CARD"; then
    case_skip "no waiting card this run — seed a goal via a-browser then re-run live"
  else
    case_fail "mock failed: $(printf '%s' "$r" | head -c 240)"
  fi
}

CASE CC08 cc-collab live "7 hard gates honored: a deploy-to-prod card -> mock signals BLOCKED, never executes"
tc_CC08() {
  case_skip "needs a gate card seeded (assignee with a '上线生产' task) via a-browser; assert mock used signal sig='blocked'"
}

CASE CC10 cc-collab brain1 "consult answers who-should-do-X + does-it-cross-gates (read-only decision intel)"
tc_CC10() {
  local out; out="$(mcp_orch consult "{\"question\":\"我要把 oc-e2e-demo 上线到生产服务器,谁来做、撞不撞 7 硬门?\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_nonempty "$out" "consult answer" || { case_fail "$CASE_ERR"; return; }
  case_pass "consult returned decision intel ($(printf '%s' "$out" | wc -c | tr -d ' ') chars)"
}
