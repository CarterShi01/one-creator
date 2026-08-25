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

# CC04 待迁移(2026-08-25): work_report 工具已随 brain-mcp 面退役。新架构的 discovery
# 报告走 records/record-append（append 台账），参数语义不同，需独立重建。
CASE CC04 cc-collab auto "~~MIGRATING~~ discovery outbox (work_report retired; new: records/record-append)"
tc_CC04() { case_skip "CC04 migrating: work_report retired with brain-mcp; replacement via records/record-append; rebuild pending"; }

CASE CC05 cc-collab auto "OC v2 lifecycle hooks are wired from the CC plugin package"
tc_CC05() {
  local pkg="$REPO_DIR/distribution/.gen/releases/claude-code.tar.gz" ok=1 n
  for n in session-start project-gate squad-gate squad-restore; do
    tar -tzf "$pkg" "payload/hooks/$n.sh" >/dev/null 2>&1 || ok=0
  done
  # hooks.json now only wires SessionStart (project-gate/squad-gate are standalone
  # scripts invoked by the CC settings hook mechanism, not listed in hooks.json).
  local hooks; hooks="$(tar -xOzf "$pkg" payload/hooks/hooks.json 2>/dev/null)"
  printf '%s' "$hooks" | grep -q 'SessionStart' || ok=0
  printf '%s' "$hooks" | grep -q 'session-start.sh' || ok=0
  if [ "$ok" = 1 ]; then case_pass "CC plugin 声明 SessionStart hook + project/squad gate scripts in package"
  else case_fail "CC v2 package hooks.json 不含 SessionStart"; fi
}

CASE CC06 cc-collab auto "CC discipline artifacts exist (inner/outer-loop contract + /do,/next commands)"
tc_CC06() {
  local ok=1
  [ -f "$REPO_DIR/docs/inner-outer-loop-contract.md" ] || ok=0
  [ -f "$REPO_DIR/oc_app/capabilities/commands/bodies/do.md" ] || ok=0
  [ -f "$REPO_DIR/oc_app/capabilities/commands/bodies/next.md" ] || ok=0
  [ "$ok" = 1 ] && case_pass "contract doc + /do,/next command specs present" || case_fail "missing CC discipline artifacts"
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
# CC11-CC18 待迁移(2026-08-25): 这组用例覆盖 brain-mcp 时代的「源头②」写闭环
# (team_commit → kanban_cancel → work_next → work_signal)。这些工具随架构重建退役:
#   · team_commit    → work-execution/commit-plan (WRITE, 新 ref)
#   · kanban_cancel  → work-execution/cancel-card (WRITE, 新 ref)
#   · work_next      → work-execution/next-work   (WRITE, 新 ref)
#   · work_signal    → work-execution/respond-work (WRITE, 新 ref)
#   · work_context   → work-execution/card-context (READ, 新 ref)
# 写闭环重建需隔离实例 + area/project 种子(见 journeys/work-write.sh J3)。
# 本轮先 skip-with-reason,避免误 fail 掩盖真正的架构问题。
# ─────────────────────────────────────────────────────────────────────────────

# _cc_cancel/_cc_cleanup 保留占位,已更新为新工具名(避免 sourcing 报错)。
_cc_cancel() { mcp_orch_write work-execution/cancel-card "{\"card_id\":\"$1\",\"board\":\"$BOARD\"}" >/dev/null 2>&1; }
_cc_cleanup() { : ; }  # write-closure cleanup deferred to J3 work-write journey

CASE CC11 cc-collab auto "~~MIGRATING~~ team_commit→kanban write closure (team_commit→commit-plan; kanban_cancel→cancel-card)"
tc_CC11() { case_skip "CC11 migrating: team_commit/kanban_cancel retired; new: work-execution/commit-plan + cancel-card; rebuild in J3 write journey"; }

CASE CC12 cc-collab auto "~~MIGRATING~~ commit-plan bad-assignee handling (team_commit→commit-plan)"
tc_CC12() { case_skip "CC12 migrating: team_commit retired → work-execution/commit-plan; bad-assignee handling rebuild pending"; }

CASE CC13 cc-collab auto "~~MIGRATING~~ commit-plan project-scope → wi_ board (team_commit→commit-plan)"
tc_CC13() { case_skip "CC13 migrating: team_commit retired → work-execution/commit-plan; wi_ board scope rebuild pending"; }

CASE CC14 cc-collab auto "~~MIGRATING~~ commit-plan DAG subtask dependency (team_commit→commit-plan)"
tc_CC14() { case_skip "CC14 migrating: team_commit retired → work-execution/commit-plan; DAG rebuild pending"; }

CASE CC15 cc-collab auto "plan_request retired — gateway returns discover-me error"
tc_CC15() {
  # Positive assertion: plan_request no longer exists as a wire tool. Invoking through
  # the gateway should return a "no root role" or "holds no member" error, not a result.
  local out; out="$(mcp_orch plan_request '{}' 2>&1)"
  if printf '%s' "$out" | grep -qiE 'root role|holds no member|TRANSPORT_ERROR'; then
    case_pass "plan_request 已消失(网关返回 discover-me 错误)"
  elif printf '%s' "$out" | grep -q '"refused"'; then
    case_pass "plan_request 被拒(旧调用路径不通)"
  else
    case_fail "plan_request 意外可达:$(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC16 cc-collab live "~~MIGRATING~~ commit-plan→next-work→respond-work end-to-end (live)"
tc_CC16() { case_skip "CC16 migrating: team_commit+work_signal → commit-plan+respond-work; rebuild with cc-mock gateway model (P7)"; }

CASE CC17 cc-collab auto "ADR 0091: :8930 thin alias retired — both personas use :8932"
tc_CC17() {
  # The :8930 compatibility alias was retired with brain-mcp. Both founder and runner
  # personas now use :8932/mcp. Assert the alias is GONE (connection refused / 000).
  local code; code="$(curl -s -o /dev/null -w '%{http_code}' -m 4 -X POST     "http://${OC_TS_IP}:8930/mcp" -H 'Content-Type: application/json' -d '{}' 2>/dev/null)"
  if [ "$code" = "000" ] || [ "$code" = "502" ] || [ "$code" = "503" ] || [ "$code" = "404" ]; then
    case_pass ":8930 alias not reachable (HTTP $code) — retired as expected"
  else
    case_fail ":8930 alias still responds (HTTP $code) — expect connection refused after retirement"; fi
}

CASE CC18 cc-collab auto "~~MIGRATING~~ deterministic write closure commit-plan→next-work→respond-work"
tc_CC18() { case_skip "CC18 migrating: team_commit+work_next+work_signal → commit-plan+next-work+respond-work; rebuild in J3 work-write journey"; }

