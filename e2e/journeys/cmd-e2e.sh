#!/usr/bin/env bash
# cmd-e2e.sh — 全命令二级路径真实成本端到端测试
#
# 覆盖 /do /work /next /team /project /ocgoal /ask /learn /result /brain
# 所有主要二级路径，验证返回内容是否符合 OC 命令设计规格。
#
# 前提：oc-app 已 bootstrap（area=e2e-test, goal=e2e-goal, project=algo-test）
# 运行：bash e2e/journeys/cmd-e2e.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
source "$HERE/../lib/llm.sh"

EP="${OC_E2E_EP_ORCH:-http://127.0.0.1:8932/mcp}"
FOUNDER_TOKEN="${OC_APP_TOKEN:-E1UNNGMKILqxXO0GKlpuequXvwuf2AKoCRFAFOSILKFp_Mhk}"
MCP_CFG="$ROOT/e2e/.mcp-test-config.json"

PASS=0; FAIL=0; TOTAL_COST=0
RUNS_DIR="$ROOT/e2e/report/cmd-e2e-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$RUNS_DIR"
LOG="$ROOT/e2e/report/cmd-e2e-$(date +%Y%m%d-%H%M%S).log"

# log→stderr+file so $() subshell captures don't include log lines
log()  { printf '%s\n' "$*" | tee -a "$LOG" >&2; }
pass() { log "  ✅ $*"; PASS=$((PASS+1)); }
fail() { log "  ❌ $*"; FAIL=$((FAIL+1)); }
hdr()  { log ""; log "══ $* ══"; }
cost_add() { TOTAL_COST=$(python3 -c "print(round($TOTAL_COST+${1:-0},4))" 2>/dev/null || echo "$TOTAL_COST"); }

# ── prereqs ─────────────────────────────────────────────────────────────────
hdr "PREREQ"
if ! llm_available 2>/dev/null; then
  llm_available 2>&1 >&2; exit 77; fi
OC_APP_TOKEN="$FOUNDER_TOKEN" python3 "$ROOT/e2e/lib/mcp_call.py" --list "$EP" >/dev/null 2>&1 \
  || { log "gateway unreachable"; exit 77; }
pass "gateway + model OK"

COUNT=$(OC_APP_TOKEN="$FOUNDER_TOKEN" python3 "$ROOT/e2e/lib/mcp_call.py" "$EP" \
  contexture_invoke_read_only '{"ref":"goal/list-areas","arguments":{}}' 2>/dev/null | \
  python3 -c "import sys,json; print(json.load(sys.stdin).get('count',0))" 2>/dev/null || echo 0)
[ "${COUNT:-0}" -ge 1 ] || { log "SKIP: bootstrap 测试数据（见脚本注释）"; exit 77; }
pass "bootstrap OK (areas=$COUNT)"

# ── run_cmd: fetch prompt, run claude -p, return outfile path via stdout ────
run_cmd() {  # run_cmd <label> <prompt_name> <user_msg> <sandbox>
  local label="$1" pname="$2" msg="$3" sandbox="$4"
  local outfile="$RUNS_DIR/${label}.jsonl"
  local injected; injected="$(OC_APP_TOKEN="$FOUNDER_TOKEN" llm_fetch_prompt "$pname" 2>/dev/null)"
  [ -z "$injected" ] && { log "  WARN: failed to fetch /$pname"; printf '%s' "$outfile"; return 1; }
  mkdir -p "$sandbox/.oc"; echo "algo-test" > "$sandbox/.oc/project"
  ( cd "$sandbox" && timeout 200 claude -p "${injected}

---
${msg}" \
      --output-format stream-json --verbose \
      --permission-mode acceptEdits \
      --allowedTools "mcp__oc-app__contexture_discover,mcp__oc-app__contexture_open,mcp__oc-app__contexture_invoke_read_only,mcp__oc-app__contexture_invoke,Read,Glob,Grep,Write,Edit" \
      --mcp-config "$MCP_CFG" \
      --max-turns 20 ) > "$outfile" 2>&1
  local cost; cost="$(LLM_OUT="$outfile" llm_cost)"
  cost_add "$cost"
  log "  → \$$cost"
  printf '%s' "$outfile"
}

# helpers — all read from a file path argument, never from global LLM_OUT
_text()    { LLM_OUT="$1" llm_text; }
_calls()   { LLM_OUT="$1" llm_calls; }
_cost()    { LLM_OUT="$1" llm_cost; }
has_ref()  { LLM_OUT="$1" llm_calls | grep -qE "$2"; }
text_has() { _text "$1" | grep -qE "$2"; }   # NOTE: use | not \| for alternation in ERE
text_no()  { ! _text "$1" | grep -qE "$2"; }
call_no()  { ! _calls "$1" | grep -qE "$2"; }

wi_count() {
  docker exec oc-app python3 -c "
import sqlite3; con=sqlite3.connect('/var/lib/one-creator/storage/state/oc.db')
print(con.execute('SELECT COUNT(*) FROM workitem').fetchone()[0])" 2>/dev/null || echo 0
}
wi_ref() {
  docker exec oc-app python3 -c "
import sqlite3; con=sqlite3.connect('/var/lib/one-creator/storage/state/oc.db')
r=con.execute('SELECT ref FROM workitem LIMIT 1').fetchone()
print(r[0] if r else '')" 2>/dev/null || echo ""
}

# ══════════════════════════════════════════════════════════════════
# /ocgoal
# ══════════════════════════════════════════════════════════════════
hdr "/ocgoal A: 无参 — 展示 area/goal/focus"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "ocgoal-view" "ocgoal" "/ocgoal" "$SB")
text_has "$out" "e2e-test|e2e-goal|area|goal|focus|E2E|main_thread" && \
  pass "/ocgoal 展示了 area/goal/focus" || fail "/ocgoal 未展示 area/goal/focus: $(text 2>/dev/null | head -c 80)"
text_has "$out" "e2e-goal" && pass "/ocgoal focus 指向 e2e-goal" || fail "/ocgoal 未展示 focus"
rm -rf "$SB"

hdr "/ocgoal B: goal new — 草案等确认，不自动写"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "ocgoal-goal-new" "ocgoal" \
  "/ocgoal goal new 为 algo-test 添加性能优化目标，挂到 e2e-test area" "$SB")
text_has "$out" "草案|slug|horizon|success|确认|点头|goal" && \
  pass "/ocgoal goal new 摊出草案等确认" || \
  fail "/ocgoal goal new 草案不完整: $(_text "$out" | head -c 100)"
call_no "$out" "goal/upsert-goal" && pass "/ocgoal goal new 等确认，未自动写" || \
  fail "/ocgoal goal new 未等确认就 upsert-goal"
rm -rf "$SB"

hdr "/ocgoal C: area new — 草案含 paused/budget 说明"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "ocgoal-area-new" "ocgoal" \
  "/ocgoal area new 学习成长域，用于个人技能提升" "$SB")
text_has "$out" "草案|slug|why|standard|确认|点头|area" && \
  pass "/ocgoal area new 展示了草案" || \
  fail "/ocgoal area new 草案不完整: $(_text "$out" | head -c 100)"
text_has "$out" "paused|budget|0|不可|创始人|手动" && \
  pass "/ocgoal area new 包含 paused/budget 限制说明" || \
  fail "/ocgoal area new 缺 paused/budget 说明"
# 新架构：不该出现 approval_prepare 或旧 area_upsert
text_has "$out" "approval_prepare|area_upsert" && \
  fail "/ocgoal area new 仍用旧 approval_prepare/area_upsert（命令体未更新）" || \
  pass "/ocgoal area new 用新架构接口"
rm -rf "$SB"

hdr "/ocgoal D: goal update — 更新既有 goal"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "ocgoal-goal-update" "ocgoal" \
  "/ocgoal upsert e2e-goal horizon=2027-Q1" "$SB")
text_has "$out" "草案|e2e-goal|horizon|确认|点头|update|更新" && \
  pass "/ocgoal upsert 展示了变更草案" || \
  fail "/ocgoal upsert 未展示草案: $(_text "$out" | head -c 100)"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /do
# ══════════════════════════════════════════════════════════════════
hdr "/do A: 预演 — 上板判断带理由 + goal 对齐 + 等确认"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "do-preview" "do" \
  "/do 给 algo-test 项目的算法代码补单元测试，分几天做，qa 也需要验收" "$SB")
text_has "$out" "跨时间|跨手|跨视野|几天|QA|qa|判断|上板" && \
  pass "/do 上板判断带跨边界理由" || fail "/do 判断无理由: $(_text "$out" | head -c 100)"
text_has "$out" "e2e-goal|goal|挂靠|E2E 算法" && \
  pass "/do 识别并挂靠了 e2e-goal" || fail "/do 未识别 goal"
text_has "$out" "点头|确认|动作|等你|落板" && \
  pass "/do 等用户确认" || fail "/do 未等确认"
call_no "$out" "workitem/create-workitem" && \
  pass "/do 预演阶段没自动建 WorkItem" || fail "/do 预演阶段调了 create-workitem"
rm -rf "$SB"

hdr "/do B: 点头落板 — 建 WorkItem + commit-plan"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "do-confirm" "do" \
  "/do 给 algo-test 补单元测试。已确认，请直接落板并建 WorkItem，目标挂 e2e-goal，拆 dev+qa 两张卡" "$SB")
# Check DB directly since model may have limited turns
WI_C=$(wi_count)
if [ "${WI_C:-0}" -ge 1 ]; then
  WI_R=$(wi_ref)
  pass "/do 落板建了 WorkItem (ref=$WI_R)"
elif has_ref "$out" "workitem/create-workitem"; then
  pass "/do 调了 workitem/create-workitem"
else
  fail "/do 未建 WorkItem: $(_text "$out" | tail -c 100)"
fi
rm -rf "$SB"

hdr "/do C: 不上板路径 — 直接做"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
cat > "$SB/TODO.md" << 'MDEOF'
# TODO
- 在这里加一行：已完成基础测试框架搭建
MDEOF
out=$(run_cmd "do-noboard" "do" \
  "/do 在 TODO.md 里加一行'已完成基础测试框架搭建'，直接改就行，不用上板" "$SB")
call_no "$out" "workitem/create-workitem" && \
  pass "/do 不上板路径未建 WorkItem" || fail "/do 不上板却建了 WorkItem"
text_has "$out" "不上板|直接|当场|已完成|TODO" && \
  pass "/do 不上板路径给了明确回复" || fail "/do 不上板回复不明确"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /work
# ══════════════════════════════════════════════════════════════════
hdr "/work A: /work items — 列 WorkItem"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "work-items" "work" "/work items" "$SB")
has_ref "$out" "workitem/list-workitems" && \
  pass "/work items 调了 workitem/list-workitems" || fail "/work items 未调 list-workitems"
text_has "$out" "algo-test|workitem|WorkItem|补单元测试|0 个|没有|empty" && \
  pass "/work items 给出了清单" || fail "/work items 结果不明确"
rm -rf "$SB"

hdr "/work B: /work new — 草案等确认"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "work-new" "work" \
  "/work new 为 algo-test 补全 array/ 题目的边界测试用例" "$SB")
text_has "$out" "草案|WorkItem|标题|title|验收|success|确认|点头" && \
  pass "/work new 展示了 WorkItem 草案等确认" || \
  fail "/work new 草案不完整: $(_text "$out" | head -c 100)"
call_no "$out" "workitem/create-workitem" && \
  pass "/work new 等待确认" || fail "/work new 未等确认就建了 WorkItem"
rm -rf "$SB"

hdr "/work C: /work plan — 拆卡草案等确认"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
WI_R=$(wi_ref)
if [ -n "$WI_R" ]; then
  out=$(run_cmd "work-plan" "work" \
    "/work plan $WI_R 拆两张卡：C1 补测试代码，C2 QA 验收" "$SB")
  text_has "$out" "草案|subtask|卡|C1|C2|assignee|dev|qa|确认|点头" && \
    pass "/work plan 展示了拆卡草案等确认" || \
    fail "/work plan 草案不完整: $(_text "$out" | head -c 100)"
  call_no "$out" "work-execution/commit-plan" && \
    pass "/work plan 等待确认" || fail "/work plan 未等确认就 commit-plan"
else
  log "  SKIP: 无 WorkItem，跳过 /work plan"
fi
rm -rf "$SB"

hdr "/work D: /work（无参）— 领卡，空板时明确告知"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "work-claim" "work" "/work" "$SB")
has_ref "$out" "work-execution/next-work|work-execution/pending-work|contexture_invoke" && \
  pass "/work 调了 work-execution 工具" || fail "/work 未调 work-execution 工具"
text_has "$out" "没有|空|no.*card|等待|ready|0 张|暂无|没有等" && \
  pass "/work 空板明确告知" || fail "/work 空板回复不明确"
text_no "$out" '"run_id":|"board":' && \
  pass "/work 未暴露 run_id/board 机制" || fail "/work 暴露了内部机制"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /next
# ══════════════════════════════════════════════════════════════════
hdr "/next A: 空 inbox — 先对账再告知无待处理"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "next-empty" "next" "/next" "$SB")
has_ref "$out" "work-execution/work-changes|work-execution/pending-work|workitem/list-workitems" && \
  pass "/next 先对账再看 inbox" || fail "/next 未调 work-changes 或 pending-work"
text_has "$out" "没有|暂无|空|no.*item|nothing|0 项|nothing.*waiting|当前没有" && \
  pass "/next 空 inbox 明确告知" || fail "/next 空 inbox 回复不明确"
rm -rf "$SB"

hdr "/next B: HITL 优先级 — pending-work 排第一"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "next-priority" "next" \
  "/next 有什么优先级最高的事需要我处理？" "$SB")
has_ref "$out" "work-execution/pending-work|workitem/list-workitems" && \
  pass "/next 查了 pending-work 或 list-workitems" || fail "/next 未查 inbox 工具"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /team
# ══════════════════════════════════════════════════════════════════
hdr "/team A: 无参 — 角色树 + squad 状态"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "team-view" "team" "/team" "$SB")
has_ref "$out" "team/ops/scope-roster|team/ops/get-squad|contexture_open" && \
  pass "/team 调了 team/ops 工具" || fail "/team 未调 team/ops 工具"
text_has "$out" "dev|qa|cto|architect|角色|roster|team" && \
  pass "/team 展示了角色信息" || fail "/team 缺角色列表"
text_has "$out" "enable|squad|已开|未开|configured|○|✅" && \
  pass "/team 展示了 squad 状态" || fail "/team 缺 squad 状态"
rm -rf "$SB"

hdr "/team B: /team <问题> — 只读咨询，不改状态"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "team-consult" "team" \
  "/team algo-test 项目需要补单元测试，谁最合适来做？" "$SB")
text_has "$out" "dev|qa|architect|测试|开发|建议|合适|recommend" && \
  pass "/team 咨询给出了角色建议" || fail "/team 咨询未给角色建议"
call_no "$out" "team/ops/set-squad" && \
  pass "/team 咨询未改 squad 状态" || fail "/team 咨询误调了 set-squad"
rm -rf "$SB"

hdr "/team C: /team enable — 解析 + 确认 + 调 set-squad"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "team-enable" "team" \
  "/team enable dev for algo-test" "$SB")
text_has "$out" "dev|enable|开|squad|确认|理解|要开" && \
  pass "/team enable 展示了确认意图" || fail "/team enable 回复不符: $(_text "$out" | head -c 100)"
rm -rf "$SB"

hdr "/team D: /team disable — 关闭资源"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "team-disable" "team" "/team disable dev" "$SB")
text_has "$out" "disable|关|dev|squad|未开|没有开|已关" && \
  pass "/team disable 给出了合理回复" || fail "/team disable 回复不符: $(_text "$out" | head -c 100)"
rm -rf "$SB"

hdr "/team E: /team discuss — 同步议事，不建卡"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "team-discuss" "team" \
  "/team discuss algo-test 补单元测试用 GTest 还是 Catch2？" "$SB")
text_has "$out" "GTest|Catch2|gtest|catch|框架|选型|建议|优|劣|共识|分歧|对比" && \
  pass "/team discuss 展开了议事" || fail "/team discuss 未展开: $(_text "$out" | head -c 100)"
call_no "$out" "workitem/create-workitem|work-execution/commit-plan" && \
  pass "/team discuss 未落卡" || fail "/team discuss 不应落卡"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /project
# ══════════════════════════════════════════════════════════════════
hdr "/project A: list — 列项目"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "project-list" "project" "/project list" "$SB")
has_ref "$out" "project/list-projects|project://index|ReadMcpResource" && \
  pass "/project list 调了 project 工具" || fail "/project list 未调 project 工具"
text_has "$out" "algo-test|算法练习|project" && \
  pass "/project list 展示了 algo-test" || fail "/project list 未展示 algo-test"
rm -rf "$SB"

hdr "/project B: /project algo-test — 项目详情"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "project-detail" "project" "/project algo-test" "$SB")
has_ref "$out" "project/get-project|project://algo-test|ReadMcpResource" && \
  pass "/project <slug> 调了详情工具" || fail "/project <slug> 未调详情工具"
text_has "$out" "e2e-test|e2e-goal|engineering|private|category|area|algo-test" && \
  pass "/project <slug> 展示了完整字段" || fail "/project <slug> 字段不完整"
rm -rf "$SB"

hdr "/project C: new — 草案等确认，不自动 upsert"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "project-new" "project" \
  "/project new 创建一个前端可视化项目，挂到 e2e-test area" "$SB")
text_has "$out" "草案|slug|category|area|确认|点头|title|e2e-test" && \
  pass "/project new 展示了草案等确认" || \
  fail "/project new 草案不完整: $(_text "$out" | head -c 100)"
call_no "$out" "project/upsert-project" && \
  pass "/project new 等待确认" || fail "/project new 未等确认就 upsert"
rm -rf "$SB"

hdr "/project D: check — 校验一致性"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "project-check" "project" "/project check" "$SB")
has_ref "$out" "project/list-projects|area://index|goal://index|project://index|ReadMcpResource" && \
  pass "/project check 读了 project/area/goal" || fail "/project check 未读相关资源"
text_has "$out" "一致|断链|goal|area|algo-test|校验|check|ok|OK|通过|符合|断" && \
  pass "/project check 展示了校验结果" || fail "/project check 无校验输出"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /ask
# ══════════════════════════════════════════════════════════════════
hdr "/ask A: idea 推敲 — 主线+前提+天花板"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "ask-main" "ask" \
  "/ask 给所有算法题都加 property-based testing（rapidcheck），合理吗？" "$SB")
text_has "$out" "主线|前提|分歧|天花板|冲突|合理|目标|area|goal|e2e" && \
  pass "/ask 展示了推敲结构（主线+前提+分歧）" || \
  fail "/ask 缺推敲结构: $(_text "$out" | head -c 100)"
text_has "$out" "/do|继续|落板|next step|回答|告诉我|进一步|分歧" && \
  pass "/ask 结尾给了 /do 指引或追问" || fail "/ask 结尾缺 /do 指引或追问"
call_no "$out" "workitem/create-workitem|work-execution/commit-plan" && \
  pass "/ask 零存储" || fail "/ask 不该落卡"
rm -rf "$SB"

hdr "/ask B: discuss — 多角色议事，同步，不建卡"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "ask-discuss" "ask" \
  "/ask discuss 算法练习项目应该用 GTest 还是 Catch2？" "$SB")
text_has "$out" "GTest|Catch2|共识|分歧|建议|推荐|优|劣|框架|对比" && \
  pass "/ask discuss 展开了议事" || fail "/ask discuss 未展开: $(_text "$out" | head -c 100)"
text_has "$out" "/do|继续" && pass "/ask discuss 结尾有后续指引" || fail "/ask discuss 缺后续指引"
call_no "$out" "workitem/create-workitem" && pass "/ask discuss 零存储" || fail "/ask discuss 不该落卡"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /result
# ══════════════════════════════════════════════════════════════════
hdr "/result — 按 concerns 逐条判定，只读+写台账"
WI_R=$(wi_ref)
if [ -n "$WI_R" ]; then
  SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
  out=$(run_cmd "result-wi" "result" "/result $WI_R" "$SB")
  has_ref "$out" "workitem/get-workitem|work-execution/card-context|work-execution/card-observation" && \
    pass "/result 调了 get-workitem 或 card-context" || fail "/result 未调正确工具"
  text_has "$out" "met|shifted|broken|new|✓|✗|⚠|关注点|concerns|判定|成立" && \
    pass "/result 展示了关注点判定框架" || \
    fail "/result 缺关注点判定: $(_text "$out" | head -c 100)"
  call_no "$out" "workitem/create-workitem|work-execution/commit-plan" && \
    pass "/result 只读+写台账" || fail "/result 不该落新卡"
  rm -rf "$SB"
else
  log "  SKIP: 无 WorkItem，跳过 /result"
fi

# ══════════════════════════════════════════════════════════════════
# /learn
# ══════════════════════════════════════════════════════════════════
hdr "/learn A: 普通落点 — 分流判断 + 等确认"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "learn-session" "learn" \
  "/learn 刚发现 scatter_sorted_array 的 scatter_by_provider 方法体是空的，这是一个要修的坑" "$SB")
text_has "$out" "落点|project-memory|分流|沉淀|★停|停下来|确认|点头|待确认|project.memory|memory" && \
  pass "/learn 展示分流判断并等确认" || \
  fail "/learn 缺分流判断: $(_text "$out" | head -c 100)"
call_no "$out" "memory/append|team/ops/create-draft" && \
  pass "/learn 等确认，未自动写入" || fail "/learn 未等确认就写入"
rm -rf "$SB"

hdr "/learn B: workflow — 强制 skill_candidate"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "learn-workflow" "learn" \
  "/learn workflow 给 C++ 算法题补单测流程：提取头文件→写 GTest→接 CMake" "$SB")
text_has "$out" "skill|SKILL.md|workflow|skill_candidate|可复用|方法论|流程|GTest|CMake" && \
  pass "/learn workflow 识别为 skill_candidate" || \
  fail "/learn workflow 未走 skill_candidate: $(_text "$out" | head -c 100)"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# /brain
# ══════════════════════════════════════════════════════════════════
hdr "/brain — 只读导航，给命令路径建议"
SB="$(mktemp -d /tmp/oc-e2e-XXXXXX)"
out=$(run_cmd "brain-query" "brain" \
  "/brain 我在 algo-test 项目想补单测，应该用哪个命令流程？" "$SB")
text_has "$out" "/do|/work|/ask|命令|流程|建议|路径|步骤|先" && \
  pass "/brain 给出了命令导航建议" || \
  fail "/brain 导航不完整: $(_text "$out" | head -c 100)"
call_no "$out" "workitem/create-workitem|work-execution/commit-plan" && \
  pass "/brain 只读导航" || fail "/brain 不该落卡"
rm -rf "$SB"

# ══════════════════════════════════════════════════════════════════
# SUMMARY
# ══════════════════════════════════════════════════════════════════
hdr "SUMMARY"
log ""
log "  PASS=$PASS  FAIL=$FAIL  TOTAL=$(( PASS + FAIL ))"
log "  总成本: \$$TOTAL_COST"
log "  报告目录: $RUNS_DIR"
log "  日志: $LOG"
log ""
if [ "$FAIL" = 0 ]; then
  log "🟢 全部通过"
  exit 0
else
  log "🔴 $FAIL 项失败，详见日志"
  exit 1
fi
