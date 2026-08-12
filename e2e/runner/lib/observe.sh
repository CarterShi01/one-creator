#!/usr/bin/env bash
# e2e/runner/lib/observe.sh — 只读轮询 Card/Execution/Node 终态,断言用。全 Zone-0。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNNER_DIR="$(cd "$HERE/.." && pwd)"
E2E_DIR="$(cd "$RUNNER_DIR/.." && pwd)"
# shellcheck disable=SC1091
source "$E2E_DIR/lib/common.sh"

# observe_card_status <board> <card_id> — 回显该卡当前 status(查不到回空)。
observe_card_status() {
  local board="$1" card_id="$2"
  mcp_orch recall_board "$(python3 -c "import json,sys;print(json.dumps({'view':'list','board':sys.argv[1],'status':''}))" "$board")" 2>/dev/null \
    | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
for c in d.get('cards',[]):
    if c.get('id')=='$card_id':
        print(c.get('status',''))
        break
" 2>/dev/null
}

# observe_wait_status <board> <card_id> <want-status-regex> <timeout_s> [poll_s]
# 轮询直到 status 匹配(grep -E),或超时。命中打印最终 status 并 return 0;超时 return 1。
observe_wait_status() {
  local board="$1" card_id="$2" want="$3" timeout="${4:-120}" poll="${5:-5}"
  local waited=0 st
  while [ "$waited" -lt "$timeout" ]; do
    st="$(observe_card_status "$board" "$card_id")"
    if echo "$st" | grep -qE "$want"; then echo "$st"; return 0; fi
    sleep "$poll"; waited=$((waited + poll))
  done
  echo "$st"; return 1
}

# observe_execution <project> <board> <card_id> — 读取这张卡的 durable execution。
# claim 是 lease/execution 事实，Backlog Card 在 Driver 执行期间仍可能投影为 ready；因此
# “Runner 是否已经自主领取”不能靠 Card status 推断。
observe_execution() {
  local project="$1" board="$2" card_id="$3"
  mcp_orch work_execution_get "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[3], 'project':sys.argv[1], 'board':sys.argv[2]}))
" "$project" "$board" "$card_id")" 2>/dev/null
}

# observe_wait_execution <project> <board> <card_id> <state-regex> <timeout_s> [poll_s]
# 命中时回显完整 work_execution_get JSON，供调用方继续断言 runner/executor/workspace。
observe_wait_execution() {
  local project="$1" board="$2" card_id="$3" want="$4"
  local timeout="${5:-120}" poll="${6:-5}" waited=0 raw state
  while [ "$waited" -lt "$timeout" ]; do
    raw="$(observe_execution "$project" "$board" "$card_id")"
    state="$(echo "$raw" | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print(((d.get('execution') or {}).get('state') or ''))
" 2>/dev/null)"
    if echo "$state" | grep -qE "$want"; then echo "$raw"; return 0; fi
    sleep "$poll"; waited=$((waited + poll))
  done
  echo "$raw"; return 1
}

# observe_nodes — 回显 work_runner_nodes 的原始 JSON。
observe_nodes() { mcp_orch work_runner_nodes '{}' 2>/dev/null; }

# observe_heartbeat <runner_id> <executor> <hand_ref> <project> [capacity] [active] [health]
# R1-R3/R11 的伪 Runner 也必须走生产 placement 的 presence 门，不能再靠一个任意
# runner_id 直接领卡。90s 后心跳自然过期；脚本收尾会再报 blocked/capacity=0。
observe_heartbeat() {
  local runner_id="$1" executor="$2" hand_ref="$3" project="$4"
  local capacity="${5:-1}" active="${6:-0}" health="${7:-ok}"
  mcp_orch work_runner_heartbeat "$(python3 -c "
import json,sys
print(json.dumps({'runner_id':sys.argv[1], 'driver':'e2e-probe',
                  'executor':sys.argv[2], 'hand_ref':sys.argv[3],
                  'projects':[sys.argv[4]], 'capacity':int(sys.argv[5]),
                  'active':int(sys.argv[6]), 'health':sys.argv[7]}))
" "$runner_id" "$executor" "$hand_ref" "$project" "$capacity" "$active" "$health")" 2>/dev/null
}

# observe_node_online <runner_id> — 该 node 是否 online(0/1)。
observe_node_online() {
  local rid="$1"
  observe_nodes | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print(1 if any(n.get('runner_id')=='$rid' and n.get('online') for n in d.get('nodes',[])) else 0)
" 2>/dev/null
}

# observe_executions <runner_id> — 回显 work_executions(runner_id) 原始 JSON。
observe_executions() {
  local rid="$1"
  mcp_orch work_executions "$(python3 -c "import json,sys;print(json.dumps({'runner_id':sys.argv[1]}))" "$rid")" 2>/dev/null
}

# observe_claim <project> <executor> <runner_id> <hand_ref> <limit> — 直接调 work_next(automated=true),
# 回显原始 JSON(R1/R2/R3 用它模拟"我就是一个 Runner Node 在领活")。
observe_claim() {
  local project="$1" executor="$2" runner_id="$3" hand_ref="$4" limit="${5:-10}"
  mcp_orch work_next "$(python3 -c "
import json,sys
print(json.dumps({'project':sys.argv[1],'executor':sys.argv[2],'automated':True,
                   'runner_id':sys.argv[3],'hand_ref':sys.argv[4],'limit':int(sys.argv[5])}))
" "$project" "$executor" "$runner_id" "$hand_ref" "$limit")" 2>/dev/null
}

# observe_claim_board ... <board> [claim=true] — exact-board variant, avoids old E2E
# cards in the same project perturbing a placement assertion.
observe_claim_board() {
  local project="$1" executor="$2" runner_id="$3" hand_ref="$4" limit="$5" board="$6"
  local claim="${7:-true}"
  mcp_orch work_next "$(python3 -c "
import json,sys
print(json.dumps({'project':sys.argv[1], 'board':sys.argv[6],
                  'executor':sys.argv[2], 'automated':True,
                  'runner_id':sys.argv[3], 'hand_ref':sys.argv[4],
                  'limit':int(sys.argv[5]), 'claim':sys.argv[7].lower()=='true'}))
" "$project" "$executor" "$runner_id" "$hand_ref" "$limit" "$board" "$claim")" 2>/dev/null
}

# observe_complete <task_id> <run_id> <runner_id> <board> <project> [sig=done]
# ★ runner_id 必填——不传会被 fencing 拒成 "run superseded"(实测坑,见 producer.sh 头部注释)。
observe_complete() {
  local task_id="$1" run_id="$2" runner_id="$3" board="$4" project="$5" sig="${6:-done}"
  mcp_orch work_signal "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[1],'run_id':int(sys.argv[2]),'sig':sys.argv[6],
                   'result':'e2e Runner 轴探针','summary':'纯探针,无需下游动作',
                   'runner_id':sys.argv[3],'board':sys.argv[4],'project':sys.argv[5]}))
" "$task_id" "$run_id" "$runner_id" "$board" "$project" "$sig")" 2>/dev/null
}

# observe_cancel <task_id> <board> <reason>
observe_cancel() {
  local task_id="$1" board="$2" reason="${3:-e2e Runner 轴清场}"
  mcp_orch kanban_cancel "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[1],'board':sys.argv[2],'reason':sys.argv[3]}))
" "$task_id" "$board" "$reason")" 2>/dev/null
}
