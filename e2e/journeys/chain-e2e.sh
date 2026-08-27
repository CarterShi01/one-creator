#!/usr/bin/env bash
# chain-e2e.sh — 全链路端到端测试（真实成本）
#
# 验证从建活到完成的完整 OC 工作循环：
#   Phase 0: 确认已有 workitem + 外部执行卡（card #23，external-bridge）
#   Phase 1: next-work 领卡（MCP gateway，claim=true）
#   Phase 2: 执行完成卡（complete-card）
#   Phase 3: /next 看到结果（LLM，$0.1~0.2）
#   Phase 4: /result 逐条判定关注点（LLM，$0.1~0.2）
#   Phase 5: /learn 沉淀经验（LLM，$0.05~0.1）
#
# 总成本：~$0.5
# 需要：oc-app 已 bootstrap + chain 测试数据（card #23 with external-bridge）
#
# 运行：OC_APP_TOKEN=<founder> bash e2e/journeys/chain-e2e.sh

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
source "$HERE/../lib/llm.sh"

EP="${OC_E2E_EP_ORCH:-http://127.0.0.1:8932/mcp}"
FOUNDER_TOKEN="${OC_APP_TOKEN:-E1UNNGMKILqxXO0GKlpuequXvwuf2AKoCRFAFOSILKFp_Mhk}"
MCP_CFG="$ROOT/e2e/.mcp-test-config.json"

PASS=0; FAIL=0; TOTAL_COST=0
RUNS_DIR="$ROOT/e2e/report/chain-e2e-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$RUNS_DIR"
LOG="$ROOT/e2e/report/chain-e2e-$(date +%Y%m%d-%H%M%S).log"

log()  { printf '%s\n' "$*" | tee -a "$LOG" >&2; }
pass() { log "  ✅ $*"; PASS=$((PASS+1)); }
fail() { log "  ❌ $*"; FAIL=$((FAIL+1)); }
hdr()  { log ""; log "══ $* ══"; }
cost_add() { TOTAL_COST=$(python3 -c "print(round($TOTAL_COST+${1:-0},4))" 2>/dev/null || echo "$TOTAL_COST"); }

mcp_r() { OC_APP_TOKEN="$FOUNDER_TOKEN" python3 "$ROOT/e2e/lib/mcp_call.py" "$EP" contexture_invoke_read_only "$1" 2>&1; }
mcp_w() { OC_APP_TOKEN="$FOUNDER_TOKEN" python3 "$ROOT/e2e/lib/mcp_call.py" "$EP" contexture_invoke "$1" 2>&1; }

run_cmd() {
  local label="$1" pname="$2" msg="$3" sandbox="$4"
  local outfile="$RUNS_DIR/${label}.jsonl"
  local injected; injected="$(OC_APP_TOKEN="$FOUNDER_TOKEN" llm_fetch_prompt "$pname" 2>/dev/null)"
  [ -z "$injected" ] && { log "  WARN: failed to fetch /$pname"; printf '%s' "$outfile"; return 1; }
  mkdir -p "$sandbox/.oc"; echo "algo-test" > "$sandbox/.oc/project"
  ( cd "$sandbox" && timeout 180 claude -p "${injected}

---
${msg}" \
      --output-format stream-json --verbose \
      --permission-mode acceptEdits \
      --allowedTools "mcp__oc-app__contexture_discover,mcp__oc-app__contexture_open,mcp__oc-app__contexture_invoke_read_only,mcp__oc-app__contexture_invoke,Read,Glob,Grep,Write,Edit" \
      --mcp-config "$MCP_CFG" --max-turns 15 ) > "$outfile" 2>&1
  local cost; cost="$(LLM_OUT="$outfile" llm_cost)"
  cost_add "$cost"
  log "  → \$$cost"
  printf '%s' "$outfile"
}
has_ref()  { LLM_OUT="$1" llm_calls | grep -qE "$2"; }
text_has() { LLM_OUT="$1" llm_text  | grep -qE "$2"; }

# ── prereq ──────────────────────────────────────────────────────────────────
hdr "PREREQ"
if ! llm_available 2>/dev/null; then
  llm_available 2>&1 >&2; exit 77; fi
OC_APP_TOKEN="$FOUNDER_TOKEN" python3 "$ROOT/e2e/lib/mcp_call.py" --list "$EP" >/dev/null 2>&1 \
  || { log "gateway unreachable"; exit 77; }
pass "gateway + model OK"

# ── Phase 0: 确认链路数据就绪 ────────────────────────────────────────────
hdr "Phase 0: 确认链路数据"
WI_REF="workitem://algo-test/wi_7c25a94e05105032ac8370efb786b5f2"
BOARD="algo-test/wi_7c25a94e05105032ac8370efb786b5f2-array-chain-e2e"
CHAIN_CARD="24"  # external-bridge card

# Check workitem is active
WI_STATUS=$(mcp_r "{\"ref\":\"workitem/get-workitem\",\"arguments\":{\"workitem_ref\":\"$WI_REF\"}}" | \
  python3 -c "import sys,json; print(json.load(sys.stdin).get('status','?'))" 2>/dev/null)
[ "$WI_STATUS" = "active" ] && pass "workitem active ($WI_STATUS)" || \
  { fail "workitem not active: $WI_STATUS"; exit 1; }

# Check chain card is ready
CARD_STATUS=$(mcp_r "{\"ref\":\"work-execution/card-observation\",\"arguments\":{\"card_id\":\"$CHAIN_CARD\",\"board\":\"$BOARD\"}}" | \
  python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('card',{}).get('status','?'))" 2>/dev/null)
[ "$CARD_STATUS" = "ready" ] && pass "chain card #$CHAIN_CARD is ready" || \
  { fail "chain card #$CHAIN_CARD status: $CARD_STATUS (expected ready)"; exit 1; }

# Check next-work sees it
NW_COUNT=$(mcp_w "{\"ref\":\"work-execution/next-work\",\"arguments\":{\"claim\":false}}" | \
  python3 -c "import sys,json; print(json.load(sys.stdin).get('count',0))" 2>/dev/null)
[ "${NW_COUNT:-0}" -ge 1 ] && pass "next-work sees $NW_COUNT ready card(s)" || \
  { fail "next-work sees no ready cards (chain test data missing?)"; exit 1; }

# ── Phase 1: 领卡 (claim) ────────────────────────────────────────────────
hdr "Phase 1: next-work claim=true → 取 run_id"
CLAIM_OUT=$(mcp_w "{\"ref\":\"work-execution/next-work\",\"arguments\":{\"claim\":true,\"limit\":1}}" 2>&1)
CARD_ID=$(printf '%s' "$CLAIM_OUT" | python3 -c "
import sys,json; d=json.load(sys.stdin)
cards=d.get('cards',d.get('awaiting',[]))
print(cards[0].get('id','') if cards else '')
" 2>/dev/null)
RUN_ID=$(printf '%s' "$CLAIM_OUT" | python3 -c "
import sys,json; d=json.load(sys.stdin)
cards=d.get('cards',d.get('awaiting',[]))
print(cards[0].get('run_id','') if cards else '')
" 2>/dev/null)
CARD_BOARD=$(printf '%s' "$CLAIM_OUT" | python3 -c "
import sys,json; d=json.load(sys.stdin)
cards=d.get('cards',d.get('awaiting',[]))
print(cards[0].get('board','') if cards else '')
" 2>/dev/null)

[ -n "$CARD_ID" ] && pass "claimed card #$CARD_ID" || fail "failed to claim card"
[ -n "$RUN_ID" ]  && pass "got run_id: ${RUN_ID:0:16}..." || fail "no run_id in claim response"
log "  CARD_ID=$CARD_ID  RUN_ID=${RUN_ID:0:20}...  BOARD=$CARD_BOARD"

# ── Phase 2: 读卡上下文 ──────────────────────────────────────────────────
hdr "Phase 2: card-context → 读卡详情"
CTX=$(mcp_r "{\"ref\":\"work-execution/card-context\",\"arguments\":{\"card_id\":\"$CARD_ID\",\"board\":\"$CARD_BOARD\"}}" 2>&1)
CTX_OK=$(printf '%s' "$CTX" | python3 -c "import sys,json; d=json.load(sys.stdin); print('ok' if 'card' in d or 'title' in d else 'fail')" 2>/dev/null)
[ "$CTX_OK" = "ok" ] && pass "card-context 返回了卡详情" || fail "card-context 失败: $(printf '%s' "$CTX" | head -c 80)"

# ── Phase 3: complete-card ────────────────────────────────────────────────
hdr "Phase 3: complete-card → 完成卡"
if [ -n "$CARD_ID" ] && [ -n "$RUN_ID" ] && [ -n "$CARD_BOARD" ]; then
  COMPLETE_OUT=$(mcp_w "{\"ref\":\"work-execution/complete-card\",\"arguments\":{
    \"card_id\":\"$CARD_ID\",
    \"run_id\":\"$RUN_ID\",
    \"runner_id\":\"interactive\",
    \"board\":\"$CARD_BOARD\",
    \"result\":\"已完成：盘点 array/ 下 5 道算法题，GTest via FetchContent 方案可行，CMakeLists.txt 已验证\",
    \"summary\":\"算法模块盘点完成，测试框架选型确认\"
  }}" 2>&1)
  COMPLETE_OK=$(printf '%s' "$COMPLETE_OUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('ok',''))" 2>/dev/null)
  [ "$COMPLETE_OK" = "True" ] || [ "$COMPLETE_OK" = "true" ] && \
    pass "complete-card ok=True，卡已完成" || \
    fail "complete-card failed: $(printf '%s' "$COMPLETE_OUT" | head -c 120)"

  # Verify card is now done
  DONE_STATUS=$(mcp_r "{\"ref\":\"work-execution/card-observation\",\"arguments\":{\"card_id\":\"$CARD_ID\",\"board\":\"$CARD_BOARD\"}}" | \
    python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('card',{}).get('status','?'))" 2>/dev/null)
  [ "$DONE_STATUS" = "done" ] && pass "卡状态变为 done ✓" || \
    fail "卡状态未变为 done: $DONE_STATUS"
else
  fail "Phase 3 skipped: no card_id/run_id/board from claim"
fi

# ── Phase 4: /next 看到结果 (LLM) ────────────────────────────────────────
hdr "Phase 4: /next — 看到卡已完成，inbox 状态"
SB="$(mktemp -d /tmp/oc-chain-XXXXXX)"
out_next=$(run_cmd "chain-next" "next" \
  "/next 刚刚有一张卡执行完了，帮我看看当前状态，有没有需要我处理的事项" "$SB")

has_ref "$out_next" "work-execution/pending-work|workitem/list-workitems|work-execution/work-changes" && \
  pass "/next 查了 inbox 工具" || fail "/next 未查 inbox 工具"
text_has "$out_next" "没有|暂无|完成|done|algo-test|workitem|卡|已|card" && \
  pass "/next 给出了清晰的状态回复" || fail "/next 回复不明确"
rm -rf "$SB"

# ── Phase 5: /result 逐条判定 (LLM) ──────────────────────────────────────
hdr "Phase 5: /result — 按 concerns 逐条判定"
SB="$(mktemp -d /tmp/oc-chain-XXXXXX)"
out_result=$(run_cmd "chain-result" "result" \
  "/result $WI_REF 这件活现在做了一部分，帮我看看已完成的卡对关注点的影响" "$SB")

has_ref "$out_result" "workitem/get-workitem|work-execution/card-context|work-execution/card-observation|work-execution/board-summary" && \
  pass "/result 调了 workitem 和 card 工具" || fail "/result 未调正确工具"
text_has "$out_result" "met|shifted|broken|new|✓|✗|⚠|关注点|concerns|判定|ctest|单元测试|GTest|QA" && \
  pass "/result 展示了关注点判定框架" || fail "/result 缺关注点判定: $(LLM_OUT="$out_result" llm_text | head -c 100)"
LLM_OUT="$out_result" llm_calls | grep -qE "workitem/create-workitem|work-execution/commit-plan" && \
  fail "/result 不该落新卡" || pass "/result 只读+写台账"
rm -rf "$SB"

# ── Phase 6: /learn 沉淀 (LLM) ───────────────────────────────────────────
hdr "Phase 6: /learn — 沉淀这次执行链路的经验"
SB="$(mktemp -d /tmp/oc-chain-XXXXXX)"
out_learn=$(run_cmd "chain-learn" "learn" \
  "/learn 刚跑完一张盘点卡，发现 GTest via FetchContent 是最简单的 CMake 集成方案，不需要系统预装，且支持 ctest --test-dir build" "$SB")

text_has "$out_learn" "落点|project-memory|分流|沉淀|★停|停下来|确认|点头|GTest|CMake|FetchContent" && \
  pass "/learn 展示了分流判断并等确认" || fail "/learn 缺分流判断: $(LLM_OUT="$out_learn" llm_text | head -c 100)"
LLM_OUT="$out_learn" llm_calls | grep -qE "memory/append|team/ops/create-draft" && \
  fail "/learn 未等确认就写入" || pass "/learn 等确认，未自动写入"
rm -rf "$SB"

# ── Summary ──────────────────────────────────────────────────────────────
hdr "SUMMARY"
log ""
log "  PASS=$PASS  FAIL=$FAIL  TOTAL=$(( PASS + FAIL ))"
log "  总成本: \$$TOTAL_COST"
log "  报告目录: $RUNS_DIR"
log ""
if [ "$FAIL" = 0 ]; then
  log "🟢 全链路通过 — 从领卡到 /result 汇报完整闭环"
  exit 0
else
  log "🔴 $FAIL 项失败"
  exit 1
fi
