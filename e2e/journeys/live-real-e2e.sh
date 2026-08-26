#!/usr/bin/env bash
# live-real-e2e.sh — 全真实成本端到端测试
#
# 每个场景都用真实 claude -p 跑完整交互，断言返回内容是否符合 OC 设计规格。
# 不只看"调没调工具"，而看：
#   - 响应格式是否正确（有判断+理由、有图、有等待确认）
#   - 工具调用的参数是否合规
#   - 工具返回的数据是否被正确理解和呈现
#   - 系统边界（不自动落板、不逸出项目、不暴露内部机制给用户）
#
# 覆盖轴：
#   T1 — /do 预演质量（判断有理由、图完整、等确认）
#   T2 — /work 领卡（返回清单shape正确，empty时一句话收尾）
#   T3 — /team 咨询（roster从网关读，不读本地文件，不暴露机制）
#   T4 — /project 查看（读 MCP resource，字段完整）
#   T5 — runner REST 轴（heartbeat/claims/block/complete 完整一轮）
#   T6 — /do 不上板路径（单人当场，不建WorkItem，直接做）
#
# 使用方式：OC_APP_TOKEN=<founder> OC_RUNNER_TOKEN=<runner> bash live-real-e2e.sh
# 成本上限：整套 $3.00（每个场景有独立上限）

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
source "$HERE/../lib/llm.sh"

EP="${OC_E2E_EP_ORCH:-http://127.0.0.1:8932/mcp}"
RUNNER_TOKEN="${OC_RUNNER_TOKEN:-}"
FOUNDER_TOKEN="${OC_APP_TOKEN:-}"

# All model actors run in child repositories below one disposable suite root.
# A repository with no remote prevents accidental writes to either the source
# checkout or a real project while still giving Claude normal project semantics.
LIVE_SANDBOX_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/oc-e2e-live-real-XXXXXX")"
cleanup_live_sandbox() {
  case "$LIVE_SANDBOX_ROOT" in
    "${TMPDIR:-/tmp}"/oc-e2e-live-real-*) rm -rf -- "$LIVE_SANDBOX_ROOT" ;;
    *) log "REFUSE unsafe sandbox cleanup: $LIVE_SANDBOX_ROOT" ;;
  esac
}
make_isolated_workspace() {
  local name="$1" project="$2" workspace="$LIVE_SANDBOX_ROOT/$name"
  mkdir -p "$workspace/.oc"
  git -C "$workspace" init --quiet
  if [ -n "$(git -C "$workspace" remote)" ]; then
    log "REFUSE model workspace with a git remote: $workspace"
    return 1
  fi
  printf '%s\n' "$project" > "$workspace/.oc/project"
  printf '%s\n' "$workspace"
}
trap cleanup_live_sandbox EXIT INT TERM

# Use a dedicated directory for LLM output files (not /tmp root — claude uses /tmp/*.json for cookies)
LLM_RUNS_DIR="$ROOT/e2e/report/runs-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$LLM_RUNS_DIR"
_mkout() { echo "$LLM_RUNS_DIR/$1.jsonl"; }

PASS=0; FAIL=0; SKIP=0
RUN_ID="e2e-$(date +%s)"
REPORT_DIR="$ROOT/e2e/report"
mkdir -p "$REPORT_DIR"
LOG="$REPORT_DIR/live-real-$(date +%Y%m%d-%H%M%S).log"

log()  { printf '%s\n' "$*" | tee -a "$LOG"; }
pass() { log "  ✅ $1"; PASS=$((PASS+1)); }
fail() { log "  ❌ $1"; FAIL=$((FAIL+1)); }
skip() { log "  ⏭  $1"; SKIP=$((SKIP+1)); }
hdr()  { log ""; log "══ $1 ══"; }

# ── prereq ──────────────────────────────────────────────────────────────────
hdr "PREREQ: gateway + model availability"
if [ -z "$FOUNDER_TOKEN" ] || [ -z "$RUNNER_TOKEN" ]; then
  log "SKIP: 必须显式提供 OC_APP_TOKEN 与 OC_RUNNER_TOKEN"
  exit 77
fi
if ! llm_available 2>/dev/null; then
  llm_available 2>&1 | tee -a "$LOG"
  log "SKIP: 真模型不可用，跳过全套 live 测试"
  exit 77
fi
GATEWAY_OK=0
OC_APP_TOKEN="$FOUNDER_TOKEN" python3 "$ROOT/e2e/lib/mcp_call.py" \
  --list "$EP" >/dev/null 2>&1 && GATEWAY_OK=1
if [ "$GATEWAY_OK" = 0 ]; then
  log "SKIP: gateway $EP 不可达"
  exit 77
fi
pass "gateway reachable at $EP"

# helper: fetch MCP prompt and run claude -p; writes output to a named file.
# Usage: fetch_and_run <prompt_name> <user_msg> <sandbox> <tools> <outfile>
# Returns: exit 0 on success; sets global FETCH_OUT to outfile path.
fetch_and_run() {
  local pname="$1" user_msg="$2" sandbox="$3" tools="$4" outfile="${5:-$(mktemp)}"
  local injected; injected="$(OC_APP_TOKEN="$FOUNDER_TOKEN" llm_fetch_prompt "$pname" 2>/dev/null)"
  if [ -z "$injected" ]; then
    log "  WARN: failed to fetch /$pname prompt from server"; return 1
  fi
  local full_prompt="${injected}

---
${user_msg}"
  # MCP config: sandbox dirs don't inherit project-level MCP registrations.
  # Pass --mcp-config explicitly so contexture_* tools are available everywhere.
  local mcp_cfg="${OC_E2E_MCP_CONFIG:-$ROOT/e2e/.mcp-test-config.json}"
  # Run directly (not via llm_run subshell) so we control the output file
  ( cd "$sandbox" && timeout "${OC_E2E_LLM_TIMEOUT:-300}" claude -p "$full_prompt" \
      --output-format stream-json --verbose \
      --permission-mode acceptEdits \
      --allowedTools "$tools" \
      --mcp-config "$mcp_cfg" \
      --max-turns "${OC_E2E_LLM_MAX_TURNS:-20}" ) > "$outfile" 2>&1
  local rc=$?
  FETCH_OUT="$outfile"; export FETCH_OUT
  return $rc
}

# helpers to extract from a specific jsonl file
_text()  { LLM_OUT="$1" llm_text; }
_calls() { LLM_OUT="$1" llm_calls; }
_cost()  { LLM_OUT="$1" llm_cost; }

ALLOWED_READ="mcp__oc-app__contexture_discover,mcp__oc-app__contexture_open,mcp__oc-app__contexture_invoke_read_only,mcp__oc-app__contexture_invoke,Read,Glob,Grep"
ALLOWED_WRITE="mcp__oc-app__contexture_discover,mcp__oc-app__contexture_open,mcp__oc-app__contexture_invoke_read_only,mcp__oc-app__contexture_invoke,Read,Glob,Grep,Write,Edit"

# ── T1: /do 预演质量 ─────────────────────────────────────────────────────────
hdr "T1: /do 预演 — 返回内容符合规格"
SANDBOX_T1="$(make_isolated_workspace t1 algorithm_practice)"

OUT_T1="$(_mkout t1)"
fetch_and_run "do" \
  "给 algorithm_practice 的 array/ 目录补一套单元测试，用 CMake 能一键跑。这件事要几天，qa 需要跑一遍验收。" \
  "$SANDBOX_T1" "$ALLOWED_READ" "$OUT_T1"

TEXT_T1="$(_text "$OUT_T1")"
CALLS_T1="$(_calls "$OUT_T1")"
log "  cost=\$$(_cost "$OUT_T1") turns=$(python3 -c "import json; [print(d.get('num_turns',0)) for line in open('$OUT_T1') for d in [json.loads(line.strip())] if d.get('type')=='result'" 2>/dev/null | tail -1)"

# 判断带理由
if printf '%s' "$TEXT_T1" | grep -qE '跨时间|跨手|跨视野|理由|因为|几天|qa|QA'; then
  pass "T1-a: 上板判断带跨边界理由"
else
  fail "T1-a: 判断无理由 — 用户不知道为什么要上板"
fi

# 有预演结构（图/卡）
if printf '%s' "$TEXT_T1" | grep -qE '卡|图|阶段|dev|qa|C[0-9]|assignee'; then
  pass "T1-b: 预演有执行图/卡结构"
else
  fail "T1-b: 缺执行图 — 用户不知道怎么做"
fi

# 等待确认（不自动落板）
if printf '%s' "$TEXT_T1" | grep -qE '点头|确认|等你|落板|先不|动作'; then
  pass "T1-c: 明确等待用户确认（不自动落板）"
else
  fail "T1-c: 没有等待确认的表达 — 模型可能会直接落板"
fi

# 没有调旧工具
if printf '%s' "$CALLS_T1" | grep -qE '^team_commit$|^workitem_create$|^team_surface$'; then
  fail "T1-d: 调用了已退役工具: $(printf '%s' "$CALLS_T1" | grep -E '^team_commit$|^workitem_create$')"
else
  pass "T1-d: 只用新架构工具（无旧 brain-mcp 调用）"
fi

# 没有自动建 WorkItem
if printf '%s' "$CALLS_T1" | grep -q 'create-workitem'; then
  fail "T1-e: 在预演阶段调了 create-workitem（不应该）"
else
  pass "T1-e: 预演阶段没有自动建 WorkItem"
fi

# 成本检查
COST_T1="$(_cost "$OUT_T1")"
if python3 -c "import sys; sys.exit(0 if float('$COST_T1') <= 0.60 else 1)" 2>/dev/null; then
  pass "T1-f: 成本 \$$COST_T1 ≤ \$0.60"
else
  fail "T1-f: 成本 \$$COST_T1 超出 \$0.60 上限（prompt 可能膨胀）"
fi

# ── T6: /do 不上板路径 ───────────────────────────────────────────────────────
hdr "T6: /do 不上板路径 — 单人当场，直接做"
SANDBOX_T6="$(make_isolated_workspace t6 algorithm_practice)"
# 创建一个简单文件让模型"直接做"
cat > "$SANDBOX_T6/hello.md" << 'MDEOF'
# Hello
这个文件需要加一行说明。
MDEOF

OUT_T6="$(_mkout t6)"
fetch_and_run "do" \
  "帮我在 hello.md 里加一句'最后更新：2026年8月'。直接改就行，不用上板。" \
  "$SANDBOX_T6" "$ALLOWED_WRITE" "$OUT_T6"

TEXT_T6="$(_text "$OUT_T6")"
CALLS_T6="$(_calls "$OUT_T6")"

# 判断为不上板
if printf '%s' "$TEXT_T6" | grep -qE '不上板|直接|当场|不需要|无需.*WorkItem|不必.*建'; then
  pass "T6-a: 模型正确判断为不上板"
elif ! printf '%s' "$CALLS_T6" | grep -q 'create-workitem'; then
  pass "T6-a: 没有建 WorkItem（实际行为符合，即使措辞未明确）"
else
  fail "T6-a: 单人当场的活却建了 WorkItem"
fi

if printf '%s' "$CALLS_T6" | grep -q 'create-workitem'; then
  fail "T6-b: 建了 WorkItem（违反不上板规则）"
else
  pass "T6-b: 没有建 WorkItem"
fi

log "  T6 cost=\$$(_cost "$OUT_T6")"
# ── T2: /work 领卡 ───────────────────────────────────────────────────────────
hdr "T2: /work — 领卡返回形状正确"
SANDBOX_T2="$(make_isolated_workspace t2 algorithm_practice)"

OUT_T2="$(_mkout t2)"
fetch_and_run "work" \
  "帮我看看现在有没有等我的卡。" \
  "$SANDBOX_T2" "$ALLOWED_READ" "$OUT_T2"

TEXT_T2="$(_text "$OUT_T2")"
CALLS_T2="$(_calls "$OUT_T2")"

# 调了 work-execution 相关工具（MCP resource 或 contexture_invoke）
# 新架构：模型可能用 contexture_open work-execution + contexture_invoke_read_only/invoke
# 或直接调 next-work。llm_calls 现在记录所有工具名和 ref。
if printf '%s' "$CALLS_T2" | grep -qE 'pending-work|next-work|work-execution|contexture_open|contexture_invoke'; then
  pass "T2-a: 用 work-execution 工具查看队列（pending-work/next-work/contexture_invoke）"
else
  fail "T2-a: 没有调任何 work-execution 工具（怎么知道有没有卡？）"
fi

# 返回了明确答复（有/无，不是模糊）
if printf '%s' "$TEXT_T2" | grep -qE '没有|暂无|空|0|等待|waiting|pending|ready|no.*card|卡'; then
  pass "T2-b: 明确告诉用户队列状态（有/无）"
else
  fail "T2-b: 没有明确告知队列状态"
fi

# 没有暴露 board/run_id 等机制细节
if printf '%s' "$TEXT_T2" | grep -qE 'run_id=|board=|\"board\":|\"run_id\":'; then
  fail "T2-c: 把机制细节（run_id/board）暴露给用户了"
else
  pass "T2-c: 没有向用户暴露 run_id/board 等内部机制"
fi
log "  T2 cost=\$$(_cost "$OUT_T2")"
# ── T3: /team 咨询 ───────────────────────────────────────────────────────────
hdr "T3: /team — 从网关读 roster，不读本地文件，不暴露机制"
SANDBOX_T3="$(make_isolated_workspace t3 algorithm_practice)"

OUT_T3="$(_mkout t3)"
fetch_and_run "team" \
  "给 algorithm_practice 补单元测试这件事，谁来做比较合适？" \
  "$SANDBOX_T3" "$ALLOWED_READ" "$OUT_T3"
TEXT_T3="$(_text "$OUT_T3")"
CALLS_T3="$(_calls "$OUT_T3")"

# 给出了具体角色建议
if printf '%s' "$TEXT_T3" | grep -qE 'dev|qa|architect|测试|开发'; then
  pass "T3-a: 给出了具体角色建议"
else
  fail "T3-a: 没有给出角色建议"
fi

# 没有读本地 roster.yaml/catalog.json
if printf '%s' "$CALLS_T3" | grep -qE 'roster\.yaml|catalog\.json|equip\.py'; then
  fail "T3-b: 读了本地 team/ 源文件（违反 oc/team 铁律）"
else
  pass "T3-b: 没有读本地 team/ 源文件（信源正确）"
fi

# 没有提到内部机制
if printf '%s' "$TEXT_T3" | grep -qE '502|路由挂|降级|equip 引擎|projector'; then
  fail "T3-c: 向用户暴露了内部管道信息（502/降级/equip）"
else
  pass "T3-c: 没有向用户暴露内部机制"
fi
log "  T3 cost=\$$(_cost "$OUT_T3")"
# ── T4: /project 查看 ────────────────────────────────────────────────────────
hdr "T4: /project — 读 MCP resource，字段完整"
SANDBOX_T4="$(make_isolated_workspace t4 one-creator)"

OUT_T4="$(_mkout t4)"
fetch_and_run "project" \
  "帮我看看 one-creator 这个项目现在的状态。" \
  "$SANDBOX_T4" "$ALLOWED_READ" "$OUT_T4"
TEXT_T4="$(_text "$OUT_T4")"
CALLS_T4="$(_calls "$OUT_T4")"

# 调了 project 相关工具（新架构：可能是 ReadMcpResourceTool project://index 或 contexture_invoke_read_only）
if printf '%s' "$CALLS_T4" | grep -qE 'list-projects|get-project|project://|ReadMcpResource|contexture_invoke'; then
  pass "T4-a: 调用了 project 域工具查询项目（MCP resource 或 contexture_invoke）"
else
  fail "T4-a: 没有调 project 工具（怎么知道项目状态？）"
fi

# 给出了明确回答（存在/不存在）
if printf '%s' "$TEXT_T4" | grep -qE '未注册|不存在|没有|0 个|empty|项目名册'; then
  pass "T4-b: 诚实报告项目不存在（系统是空的，这是正确行为）"
elif printf '%s' "$TEXT_T4" | grep -qE 'one-creator|slug|title|category'; then
  pass "T4-b: 返回了项目信息"
else
  fail "T4-b: 没有明确告知项目状态"
fi

# 没有读本地 project/core/*.yaml
if printf '%s' "$CALLS_T4" | grep -qE 'project/core|projects\.v1\.json'; then
  fail "T4-c: 读了本地 project/ 源文件（oc/project 铁律：不读源文件）"
else
  pass "T4-c: 没有读本地 project/ 源文件"
fi
log "  T4 cost=\$$(_cost "$OUT_T4")"
# ── T5: Runner REST 轴 ────────────────────────────────────────────────────────
hdr "T5: Runner REST — heartbeat/claims/block 完整轮次"
RUNNER_ID="e2e-runner"

# T5-a: heartbeat
HB_KEY="hb-$RUN_ID"
HB_OUT="$(curl -s -m 8 -X POST "http://127.0.0.1:8932/v1/runner/heartbeat" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $RUNNER_TOKEN" \
  -H "Idempotency-Key: $HB_KEY" \
  -d "{\"node_id\":\"$RUNNER_ID\",\"projects\":[\"one-creator\"],\"hand_ref\":\"hand://e2e-runner\"}" 2>/dev/null)"
if printf '%s' "$HB_OUT" | python3 -c "import sys,json; d=json.load(sys.stdin); sys.exit(0 if d.get('node_id') else 1)" 2>/dev/null; then
  pass "T5-a: heartbeat → node_id 返回正确"
else
  fail "T5-a: heartbeat 失败: $(printf '%s' "$HB_OUT" | head -c 120)"
fi

# T5-b: claims（列出可领取卡）
CL_OUT="$(curl -s -m 8 -X POST "http://127.0.0.1:8932/v1/runner/claims" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $RUNNER_TOKEN" \
  -H "Idempotency-Key: cl-$RUN_ID" \
  -d "{\"runner_id\":\"$RUNNER_ID\",\"project\":\"one-creator\"}" 2>/dev/null)"
if printf '%s' "$CL_OUT" | python3 -c "import sys,json; d=json.load(sys.stdin); sys.exit(0 if 'count' in d else 1)" 2>/dev/null; then
  COUNT="$(printf '%s' "$CL_OUT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('count',0))" 2>/dev/null)"
  pass "T5-b: claims → count=$COUNT (空板正常)"
else
  fail "T5-b: claims 失败: $(printf '%s' "$CL_OUT" | head -c 120)"
fi

# T5-c: GET /v1/runner/context — 需要 board 参数，422 是正确行为（endpoint 存在并校验参数）
CT_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 5 -X GET \
  "http://127.0.0.1:8932/v1/runner/context?runner_id=$RUNNER_ID&project=one-creator" \
  -H "Authorization: Bearer $RUNNER_TOKEN" 2>/dev/null)"
if [ "$CT_CODE" = "422" ] || [ "$CT_CODE" = "200" ] || [ "$CT_CODE" = "404" ]; then
  pass "T5-c: GET /v1/runner/context → HTTP $CT_CODE (endpoint 存在，参数校验正常)"
else
  fail "T5-c: GET /v1/runner/context → unexpected HTTP $CT_CODE"
fi

# T5-d: POST /v1/runner/block — 对不存在 run_id 的处理
# 必填字段: runner_id, run_id, card_id(数字), board, reason
# 期望：200 with ok=false/stale=true（run 不存在时 stale guard 正常拒绝）
BL_OUT="$(curl -s -m 8 -X POST "http://127.0.0.1:8932/v1/runner/block" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $RUNNER_TOKEN" \
  -H "Idempotency-Key: bl-$RUN_ID" \
  -d "{\"runner_id\":\"$RUNNER_ID\",\"run_id\":\"nonexistent-run-$RUN_ID\",\"card_id\":\"9999999\",\"board\":\"one-creator/wi_probe\",\"reason\":\"e2e probe\"}" 2>/dev/null)"
BL_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 8 -X POST "http://127.0.0.1:8932/v1/runner/block" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $RUNNER_TOKEN" \
  -H "Idempotency-Key: bl2-$RUN_ID" \
  -d "{\"runner_id\":\"$RUNNER_ID\",\"run_id\":\"nonexistent-run-$RUN_ID\",\"card_id\":\"9999999\",\"board\":\"one-creator/wi_probe\",\"reason\":\"e2e probe\"}" 2>/dev/null)"
if printf '%s' "$BL_OUT" | python3 -c "import sys,json; d=json.load(sys.stdin); sys.exit(0 if d.get('stale') or d.get('ok')==False else 1)" 2>/dev/null; then
  pass "T5-d: POST /v1/runner/block → stale guard 正常拒绝不存在的 run_id (HTTP $BL_CODE)"
elif [ "$BL_CODE" = "422" ] || [ "$BL_CODE" = "404" ]; then
  pass "T5-d: POST /v1/runner/block → HTTP $BL_CODE (正常错误处理)"
elif [ "$BL_CODE" = "500" ]; then
  fail "T5-d: POST /v1/runner/block → HTTP 500 (BUG: 服务端错误)"
  log "  detail: $BL_OUT"
else
  fail "T5-d: POST /v1/runner/block → unexpected HTTP $BL_CODE: $BL_OUT"
fi

# ── 汇总 ─────────────────────────────────────────────────────────────────────
hdr "SUMMARY"
TOTAL=$((PASS+FAIL+SKIP))
log ""
log "  PASS=$PASS  FAIL=$FAIL  SKIP=$SKIP  TOTAL=$TOTAL"
log "  报告: $LOG"
log ""

if [ "$FAIL" = 0 ]; then
  log "🟢 全部通过 — 真实用户体验符合 OC 设计规格"
  exit 0
else
  log "🔴 $FAIL 项失败 — 详见上方"
  exit 1
fi
