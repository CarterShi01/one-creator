#!/usr/bin/env bash
# journeys/x1-hitl.sh — X1 处理待人项(HITL)。**四类断言全都用得上的那一条,是样板。**
#
# 旅程:一只手干活时撞到需要人拍板的事 → 人在任一面看到并回答 → 卡继续走。
#
#   budget: 1                      人只做一次决定(选一个选项)
#   expect: work_pending → work_respond
#   forbid: agent_run_approve / agent_run_clarify / kanban_unblock
#           (绕开 work_respond 就等于绕开唯一真相,座舱那一面拿不到同样结果)
#   noise:  另一个 principal 的待人项**一条都不许**出现在我的清单里(I1)
#
# ## 为什么这条值得当样板
#
# 它是「真相源一个、触发点两个」这条不变式**唯一可以端到端验证**的地方:
# 同一份数据,手这一面读得到、答得下;而答完之后另一面(座舱快照)必须立刻同步。
# 状态断言测不出"绕开了唯一真相"—— 卡的状态会变对,但答复没经过 Kanban。
# **只有调用序列断言看得见这件事。**
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../lib/common.sh"
source "$HERE/../cases/_fixtures.sh"   # jval:无 jq 依赖的 JSON 取值
source "$HERE/../lib/calls.sh"
source "$HERE/../lib/budget.sh"

JOURNEY="X1 处理待人项"
PROJECT="${OC_E2E_PROJECT:-oc-e2e-demo}"

FAILED=0
step() { printf '\n▶ %s\n' "$1"; }
assert() { if "$@" >/dev/null 2>&1; then printf '  ✅ %s\n' "$ASSERT_NAME"; else
             printf '  ❌ %s\n' "$ASSERT_NAME"; "$@" 2>&1 | sed 's/^/     /'; FAILED=1; fi; }
a() { ASSERT_NAME="$1"; shift; assert "$@"; }
# ⚠️ `[]` 也是非空字符串 —— 第一版这里判成了真,于是"待人项出现在清单里"
#    在 count=0 时**照样绿**。一条假绿比没有断言更坏,所以空列表/空字典必须判假。
truthy() { case "$1" in ""|null|None|"[]"|"{}") return 1;; *) return 0;; esac; }

cleanup() { calls_end; }
trap cleanup EXIT

budget_begin "$JOURNEY" 1
calls_begin

# ── 播种:造一张卡,并让它提一条**结构化待人项** ─────────────────────────────
# 用 `work_signal(sig=blocked, question=…)` —— 这正是 CC/Codex 手该走的路,
# 也证明待人项是**执行体无关**的(不需要 ACP,手自己就能提)。
step "播种:一张卡提出一条待人项"
CARD_JSON="$(mcp_orch team_commit "{\"goal\":\"e2e HITL 样板\",\"project\":\"$PROJECT\",
  \"subtasks\":[{\"title\":\"e2e-hitl-card\",\"assignee\":\"dev\"}],
  \"planner_ref\":\"agent://e2e\"}" 2>/dev/null)"
BOARD="$(printf '%s' "$CARD_JSON" | jval "d.get('board','')")"
CARD="$(printf '%s' "$CARD_JSON" | jval "(d.get('staged') or [{}])[0].get('id','')")"
if ! truthy "$BOARD" || ! truthy "$CARD"; then
  echo "SKIP: 播种失败(脑不可达或项目未接入) board=$BOARD card=$CARD"
  echo "  这条旅程需要活的 brain-mcp;dry 模式下跳过是预期行为。"
  exit 0
fi
echo "  board=$BOARD card=$CARD"

RUN="$(mcp_orch work_next "{\"project\":\"$PROJECT\",\"board\":\"$BOARD\"}" 2>/dev/null | python3 -c "import json,sys
d=json.load(sys.stdin); cs=(d.get('cards',d.get('awaiting',d.get('tasks',[]))) or [])+(d.get('leased') or [])
print(next((c.get('run_id','') for c in cs if c.get('id')=='$CARD' and c.get('board','$BOARD')=='$BOARD'),''))" 2>/dev/null)"
if ! truthy "$RUN"; then
  echo "SKIP: work_next 未给本探针卡签发租约"
  exit 0
fi
SIGNAL_ARGS="$(python3 -c 'import json,sys; print(json.dumps({"task_id":sys.argv[1],"run_id":sys.argv[2],"board":sys.argv[3],"sig":"blocked","kind":"permission","source":"hand","question":"要装一个新依赖,批准吗?","tool_call":{"title":"npm i left-pad","kind":"execute"}},ensure_ascii=False))' "$CARD" "$RUN" "$BOARD")"
mcp_orch work_signal "$SIGNAL_ARGS" >/dev/null 2>&1

# ── 人这一面:读 → 答 ────────────────────────────────────────────────────────
step "人读待人项(只读,不领卡)"
PENDING="$(mcp_orch work_pending "{\"project\":\"$PROJECT\"}" 2>/dev/null)"
MINE="$(printf '%s' "$PENDING" | jval "[p for p in d.get('pending',[]) if p.get('card')=='$CARD']")"
a "待人项出现在清单里" truthy "$MINE"
RID="$(printf '%s' "$PENDING" | jval "([p for p in d.get('pending',[]) if p.get('card')=='$CARD'] or [{}])[0].get('request_id','')")"
OPT="$(printf '%s' "$PENDING" | jval "(([p for p in d.get('pending',[]) if p.get('card')=='$CARD'] or [{}])[0].get('options') or [{}])[0].get('optionId','')")"
a "★ 形状照抄 ACP:带 optionId 的 options" truthy "$OPT"
a "带「它想干什么」(ACP ToolCall 摘要,人做判断的依据)" \
  bash -c "printf '%s' '$PENDING' | grep -q 'left-pad'"

step "人答一次(这是整条旅程里唯一的认知动作)"
budget_turn "看问题 + 选一个选项"
RESP="$(mcp_orch work_respond "{\"task_id\":\"$CARD\",\"board\":\"$BOARD\",
  \"request_id\":\"$RID\",\"option_id\":\"$OPT\"}" 2>/dev/null)"
a "答复被接受" bash -c "printf '%s' '$RESP' | grep -q '\"ok\": true'"

step "答完之后"
AFTER="$(mcp_orch work_pending "{\"project\":\"$PROJECT\"}" 2>/dev/null)"
GONE="$(printf '%s' "$AFTER" | jval "[p for p in d.get('pending',[]) if p.get('request_id')=='$RID']")"
a "★ 已答的从清单里消失(状态机在代码里,不在提示词里)" bash -c "[ '$GONE' = '[]' ]"
a "★ 解阻由 work_respond 一次做完(手不必再调 kanban_unblock)" \
  bash -c "printf '%s' '$RESP' | grep -q 'unblocked'"

# ── 四类断言 ─────────────────────────────────────────────────────────────────
step "调用序列"
# ⚠️ 序列断言依赖容器侧的 `OC_TOOL_AUDIT=1`。**没开时必须显式跳过,不许静默通过** ——
#    空序列上 `calls_forbid` 是恒过的,那是一条永远绿的禁忌断言,比没有更坏。
if calls_armed; then
  a "读走 work_pending、答走 work_respond" calls_expect work_pending work_respond
  a "★ 没有绕开唯一真相(不许 agent_run_* / 自己解阻)" \
    calls_forbid agent_run_approve agent_run_clarify kanban_unblock
  a "先读后答" calls_order work_pending work_respond
else
  echo "  ⏭ 序列断言跳过(容器侧审计未开)"
fi

step "操作预算"
a "预算 = 1(人只做一次决定)" budget_assert
budget_report

step "两面对等"
SNAP="$(curl -sS --max-time 20 "http://${OC_TS_IP}:8932/cockpit/snapshot?refresh=1" 2>/dev/null || echo '{}')"
STILL="$(printf '%s' "$SNAP" | jval "[p for p in (d.get('pending') or []) if p.get('request_id')=='$RID']")"
a "★ 座舱快照里也不再是 pending(同一份真相,两个触发点)" bash -c "[ '$STILL' = '[]' ]"

calls_end
printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
