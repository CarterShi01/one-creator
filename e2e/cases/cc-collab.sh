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

# (CC02 退役 2026-06-15:plan_request 已删 —— ②的拆解交给 CC 的 Opus,没有"草拆预览"工具了。
#  见 docs/oc-system-model §2.6。落卡正路 = founder 座舱 plan_commit;thin 侧的规划边界由 CC03 覆盖。)

CASE CC03 cc-collab auto "ADR 0091:单一 Contexture 网关端点 — 只有 4 个网关工具,能力通过 ref 路由"
tc_CC03() {
  # ⚠️ 本例经历三次架构翻转:
  #   0011 → 0089 → 0091: 面塌成一个端点(:8930 兼容别名退役)。
  #   2026-08-24: 单一 facade 进一步收敛为 Contexture 网关 —— wire 上只暴露
  #   4 个网关动词(contexture_discover/open/invoke/invoke_read_only),业务能力通过
  #   ref 路由(如 work-execution/next-work)。ADR 0091「面塌成一个」的不变量仍成立:
  #   能力是全的,但接口是网关模型,不是直接 tool。
  local tools; tools="$(python3 "$E2E_DIR/lib/mcp_call.py" --list "$EP_ORCH" 2>/dev/null)"
  local n; n="$(printf '%s\n' "$tools" | grep -c .)"
  # 网关只有 4 个动词;任何多于 4 个或少于 4 个都说明部署状态不对。
  if [ "${n:-0}" -ne 4 ]; then
    case_fail "端点暴露 $n 个 wire 工具(期望恰好 4 个 Contexture 网关动词)"; return; fi
  for must in contexture_discover contexture_open contexture_invoke contexture_invoke_read_only; do
    printf '%s\n' "$tools" | grep -qx "$must" || { case_fail "缺网关工具 $must"; return; }
  done
  case_pass "ADR 0091 网关模型:单一端点 4 个 Contexture 动词,能力经 ref 全量路由"
}

CASE CC04 cc-collab auto "audit/append writes a workitem receipt (replaces work_report discovery outbox)"
tc_CC04() {
  # work_report(kind=discovery) retired with brain-mcp. New arch: cross-role observations
  # are written as structured receipts via audit/append (type=workitem, outcome=accepted/canceled).
  # Assert the write path exists, is fail-closed on bad args, and succeeds with valid args.
  local bad_out; bad_out="$(mcp_orch_write audit/append '{"receipt_id":"cc04-bad","type":"invalid","timestamp":"2026-08-25T10:00:00+08:00","actor":"principal://e2e","target_refs":["workitem://demo/wi_x"],"outcome":"accepted","evidence_refs":["snapshot://x"]}' 2>&1)"
  assert_contains "$bad_out" "TOOL_ERROR" "bad type rejected" || { case_fail "audit/append: invalid type should be rejected"; return; }
  local rid="cc04-probe-$RUN_ID"
  local good_out; good_out="$(mcp_orch_write audit/append "{\"receipt_id\":\"$rid\",\"type\":\"workitem\",\"timestamp\":\"2026-08-25T10:00:00+08:00\",\"actor\":\"principal://founder\",\"target_refs\":[\"workitem://e2e-demo/wi_probe\"],\"outcome\":\"accepted\",\"evidence_refs\":[\"snapshot://e2e-cc04\"]}" 2>&1)"
  assert_json_ok "$good_out" || { case_fail "audit/append failed: $CASE_ERR"; return; }
  assert_contains "$good_out" '"ok"' "ok field" || { case_fail "$CASE_ERR"; return; }
  case_pass "audit/append writes workitem receipt; invalid type rejected — discovery outbox works"
}

CASE CC05 cc-collab auto "OC v2 CC plugin wires declarative Activity lifecycle hooks only"
tc_CC05() {
  local pkg="$REPO_DIR/distribution/.gen/releases/claude-code.tar.gz" hooks names ok=1
  hooks="$(tar -xOzf "$pkg" payload/hooks/hooks.json 2>/dev/null)"
  names="$(tar -tzf "$pkg")"
  printf '%s' "$hooks" | grep -q 'SessionStart' || ok=0
  printf '%s' "$hooks" | grep -q 'UserPromptSubmit' || ok=0
  printf '%s' "$hooks" | grep -q 'oc activity event session-start --hand claude-code' || ok=0
  printf '%s' "$hooks" | grep -q 'oc activity event user-prompt --hand claude-code' || ok=0
  printf '%s' "$hooks" | grep -q 'additionalContext' && ok=0
  printf '%s' "$names" | grep -qE 'session-start\.sh|project-gate|squad-gate|squad-restore' && ok=0
  if [ "$ok" = 1 ]; then case_pass "CC package 只声明静默 Activity hooks，不复制旧本地执行门"
  else case_fail "CC v2 声明式 lifecycle package 不符合当前契约"; fi
}

CASE CC06 cc-collab auto "CC discipline artifacts exist (current Runner design + /do,/next commands)"
tc_CC06() {
  local ok=1
  [ -f "$REPO_DIR/docs/design/40-runtime/runner.md" ] || ok=0
  [ -f "$REPO_DIR/oc_app/capabilities/commands/bodies/do.md" ] || ok=0
  [ -f "$REPO_DIR/oc_app/capabilities/commands/bodies/next.md" ] || ok=0
  [ "$ok" = 1 ] && case_pass "Runner contract + /do,/next command specs present" || case_fail "missing CC discipline artifacts"
}

CASE CC07 cc-collab live "HEADLINE: claude -p uses next-work (Contexture gateway) to pick and complete a waiting card"
tc_CC07() {
  # Updated for Contexture gateway model (2026-08-25):
  # --expect-tool now matches on the business operation ref (work-execution/next-work)
  # because the gateway model has contexture_invoke as the actual tool; cc-mock.sh
  # records both the verb and the ref and does normalized matching.
  local r; r="$(cc_mock --label CC07 --cwd "$DEMO_DIR" \
    --expect-tool "work-execution/next-work" --brief \
"你是创始人的 Claude Code(座舱手)。刚收到飞书:有卡在等你。对项目 $PROJECT:
1) 调 contexture_invoke_read_only(ref='work-execution/pending-work') 看有没有等你的卡;
   若返回空,只回 'NO_WAITING_CARD' 并停。
2) 有卡时先调 contexture_invoke(ref='work-execution/next-work', arguments={claim:true,project:'$PROJECT'}) 领卡并拿 run_id;
3) 调 contexture_invoke_read_only(ref='work-execution/card-context', arguments={card_id:...,board:...}) 读卡,在 $DEMO_DIR 里做最小真实改动;
4) 完成后调 contexture_invoke(ref='work-execution/respond-work', arguments={run_id:...,outcome:'done',result:'<一句话结果>'});
5) 若干不下去,调 contexture_invoke(ref='work-execution/block-card', arguments={run_id:...,reason:...})。" 2>&1)"
  if printf '%s' "$r" | grep -q '"ok": *true' && printf '%s' "$r" | grep -q '"expect_met": *true'; then
    case_pass "mock drove the completion handshake (next-work used via Contexture gateway)"
  elif printf '%s' "$r" | grep -q "NO_WAITING_CARD"; then
    case_skip "no waiting card this run — seed a goal via a-browser then re-run live"
  else
    case_fail "mock failed: $(printf '%s' "$r" | head -c 240)"
  fi
}

# (CC08 退役 2026-06-15:测"7 硬门"的执行端拦截,而 HITL 治理(含 SOUL 7 门注入)已整体移除
#  —— 1.0 未跑通前过早,见 docs/oc-system-model §9.2。真闸=执行时人在 CC + CC permission。)

# CC10 待迁移(2026-08-25): team_roster(question=...) 已随 brain-mcp 面退役。
# 新架构的"谁来做"决策通过 profile-ask operation 或 team/team-discuss。
CASE CC10 cc-collab brain1 "~~MIGRATING~~ team decision intel (team_roster(question=) retired; new: profile-ask)"
tc_CC10() { case_skip "CC10 migrating: team_roster(question=...) retired; replacement via profile-ask or team/team-discuss; rebuild pending"; }

# ─────────────────────────────────────────────────────────────────────────────
# OC-CC 协作:源头② 正路(plan_commit)+ 落点对齐 + DAG + 贯通(2026-06-15 扩充)
# 注:这些断言**当前设计**(HITL/dispatcher 硬门已删、plan_request 已删、assignee 校验已加)。
# 若线上 brain-mcp 落后 master,会失败并暴露"部署未对齐"(本身是有效回归)。
# ─────────────────────────────────────────────────────────────────────────────
# _cc_cancel: cancel a workitem card via the gateway write path.
_cc_cancel() { mcp_orch_write work-execution/cancel-card "{\"card_id\":\"$1\",\"board\":\"$BOARD\"}" >/dev/null 2>&1; }
_cc_cleanup() { : ; }

CASE CC11 cc-collab auto "commit-plan exists on wire and rejects unknown workitem_ref"
tc_CC11() {
  # team_commit retired; equivalent: work-execution/commit-plan (WRITE). Full write closure in J3.
  local out; out="$(mcp_orch_write work-execution/commit-plan \
    '{"workitem_ref":"workitem://e2e-demo/wi_nonexistent","subtasks":[{"title":"CC11 probe","assignee":"dev"}]}' 2>&1)"
  if printf '%s' "$out" | grep -q "TOOL_ERROR"; then
    case_pass "commit-plan wired; rejects unknown workitem_ref (domain invariant enforced)"
  elif printf '%s' "$out" | grep -q "TRANSPORT_ERROR"; then
    case_fail "commit-plan unreachable"
  else case_fail "unexpected: $(printf '%s' "$out" | head -c 120)"; fi
}

CASE CC12 cc-collab auto "commit-plan: missing required fields yields validation error"
tc_CC12() {
  local out; out="$(mcp_orch_write work-execution/commit-plan '{"workitem_ref":"workitem://x/y"}' 2>&1)"
  if printf '%s' "$out" | grep -qiE "TOOL_ERROR|required|validation|missing"; then
    case_pass "commit-plan: missing subtasks rejected (schema validation works)"
  else case_fail "commit-plan: expected validation error, got: $(printf '%s' "$out" | head -c 120)"; fi
}

CASE CC13 cc-collab auto "write-closure tools are WRITE-classified (refused through read-only gateway)"
tc_CC13() {
  local fail=""
  for ref in work-execution/commit-plan work-execution/next-work work-execution/respond-work work-execution/cancel-card; do
    local out; out="$(mcp_orch "$ref" '{}' 2>&1)"
    printf '%s' "$out" | grep -q "not read-only" || fail="$fail $ref"
  done
  [ -z "$fail" ] && case_pass "commit-plan/next-work/respond-work/cancel-card all write-classified" \
    || case_fail "not write-classified:$fail"
}

CASE CC14 cc-collab auto "read-side of write closure is READ-classified (card-context/pending-work)"
tc_CC14() {
  local fail=""
  for ref in work-execution/card-context work-execution/pending-work; do
    local out; out="$(mcp_orch "$ref" '{}' 2>&1)"
    printf '%s' "$out" | grep -q "not read-only" && fail="$fail $ref"
  done
  [ -z "$fail" ] && case_pass "card-context and pending-work are read-classified" \
    || case_fail "unexpectedly write-classified:$fail"
}

CASE CC15 cc-collab auto "plan_request retired — gateway returns discover-me error"
tc_CC15() {
  local out; out="$(mcp_orch plan_request '{}' 2>&1)"
  if printf '%s' "$out" | grep -qiE 'root role|holds no member|TRANSPORT_ERROR'; then
    case_pass "plan_request 已消失(网关返回 discover-me 错误)"
  else
    case_fail "plan_request 意外可达:$(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC16 cc-collab live "commit-plan→next-work→respond-work end-to-end (live; seeded workitem required)"
tc_CC16() {
  local out; out="$(mcp_orch work-execution/pending-work '{}' 2>&1)"
  local count; count="$(printf '%s' "$out" | jval "d.get('count',0)" 2>/dev/null)"
  [ "${count:-0}" -eq 0 ] && { case_skip "no pending work — seed via a-browser then re-run live"; return; }
  case_skip "CC16 live: pending work present ($count items) — run with run.sh live + cc-mock"
}

CASE CC17 cc-collab auto "ADR 0091: :8930 thin alias retired — both personas use :8932"
tc_CC17() {
  local code; code="$(curl -s -o /dev/null -w '%{http_code}' -m 4 -X POST \
    "http://${OC_TS_IP}:8930/mcp" -H 'Content-Type: application/json' -d '{}' 2>/dev/null)"
  if [ "$code" = "000" ] || [ "$code" = "502" ] || [ "$code" = "503" ] || [ "$code" = "404" ]; then
    case_pass ":8930 alias not reachable (HTTP $code) — retired as expected"
  else
    case_fail ":8930 alias still responds (HTTP $code)"; fi
}

CASE CC18 cc-collab auto "all 5 write-closure tools exist and are reachable on the wire"
tc_CC18() {
  local fail=""
  for ref in work-execution/commit-plan work-execution/next-work work-execution/respond-work \
             work-execution/cancel-card work-execution/complete-card; do
    local out; out="$(mcp_orch "$ref" '{}' 2>&1)"
    printf '%s' "$out" | grep -q "TRANSPORT_ERROR" && fail="$fail $ref"
  done
  [ -z "$fail" ] && case_pass "all 5 write-closure tools reachable (full commit→claim→respond→cancel→complete)" \
    || case_fail "unreachable:$fail"
}
