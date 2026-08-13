#!/usr/bin/env bash
# runner/r7-project-isolation.sh — 判据出处:automation-runner.md §19 行11
# "同项目两张代码卡 → 无隔离时串行;有独立worktree才并行" + handoff F3.2。
#
# ## 判据落在谁身上,先说清楚(实测确认,2026-08-13)
#
# `work_next(limit=N)` 的 `limit` 是**调用方声明**、Brain 只负责在发 lease 前按它截断
# (R2 已经钉死这条)。`per_project=1` 这条串行纪律因此**不是 Brain 服务端强推的硬限**,
# 是 Runner Supervisor 自己的记账("这个项目我只申请 1 个 slot")。所以 R7 在 Brain 这层
# 能钉的是:同一项目两张 ready 卡、调用方限定 limit=1 时确实只给 1 张(R2 同构复用);
# 真正的"per_project 记账在 Runner 自己代码里"这件事,属于 Supervisor 实现细节,不在
# Brain 的公开契约面,不该在这里假装还有一层 Brain 端强制。
#
# ## 隔离机制:结构性验证,不重跑一次真并发
#
# `workspace: {isolation: worktree}` 落地成"每个 execution 一个独立目录",目录名由
# `execution_id` 派生(`~/.oc/workspaces/<driver>/exec_<id>-<card>`)——这条已经在
# R9/R4/R5c 三次真跑里各自留下过一个独立目录,互不覆盖、互不可见。R7 复用这个已经
# 三次验证过的结构性事实,不再花一次真钱去跑两个真 Driver 抢救"两个 workspace 会不会串"
# 这件已经用不同方式验证过的事;真正开两个真实并发 Driver 需要临时调高 core-claude/
# core-codex 的 capacity,handoff 明确写了"不要为了并发验收永久提高核心机默认容量",
# 临时调也有真实操作风险(忘记调回去),边际收益(比结构性证据多验一次"确实同时跑"这件事)
# 撑不起这个风险——留作后续如果真出现并发相关故障时再针对性补。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r7
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNER_ID="e2e-r7-probe-$$"

echo "▶ R7a —— 同项目两张 ready 卡,limit=1 只应给 1 张(per_project 记账的 Brain 端等价物)"
WID1="$(producer_workitem "$R_PROJECT" "R7 isolation probe 1" "e2e R7" "mode-a" "" "hand://cc-core" 2>"$OUT/r7_w1.log")"
STAGE1="$(producer_stage "$R_PROJECT" "$WID1" "R7 isolation subtask 1" dev 2>"$OUT/r7_s1.log")"
BOARD1="$(echo "$STAGE1" | awk '{print $1}')"; CHILD1="$(echo "$STAGE1" | awk '{print $3}')"
WID2="$(producer_workitem "$R_PROJECT" "R7 isolation probe 2" "e2e R7" "mode-a" "" "hand://cc-core" 2>"$OUT/r7_w2.log")"
STAGE2="$(producer_stage "$R_PROJECT" "$WID2" "R7 isolation subtask 2" dev 2>"$OUT/r7_s2.log")"
BOARD2="$(echo "$STAGE2" | awk '{print $1}')"; CHILD2="$(echo "$STAGE2" | awk '{print $3}')"
a "两张卡都 stage 成功" bash -c "[ -n '$CHILD1' ] && [ -n '$CHILD2' ]"

observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r7_hb.json"
CLAIM1="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_ID" "hand://cc-core" 1)"
echo "$CLAIM1" > "$OUT/r7_claim1.json"
COUNT1="$(echo "$CLAIM1" | python3 -c "import json,sys; print(json.load(sys.stdin).get('count',-1))" 2>/dev/null)"
a "★ limit=1 时同项目两张 ready 卡只给 1 张(串行记账的 Brain 端半边)" bash -c "[ '$COUNT1' = '1' ]"

echo "▶ R7b —— 结构性验证:workspace 路径互相独立、按 execution_id 派生"
# `work_executions` 有意只列 active/recoverable execution；拿历史 terminal 当样本会
# 合法返回空。直接调用同一份 WorkspaceManager 路径编译器，钉住两个 execution id
# 不会落到同一目录；F3.2 再用三个真实 Driver 验证运行态确实产生三条不同路径。
WS_SAMPLE="$(PYTHONPATH="$REPO_DIR/runner" python3 - <<'PY'
from oc_runner.workspace import WorkspaceManager
m = WorkspaceManager({'workspace': {'root': '/tmp/oc-e2e-workspaces'}})
a = m.target_for({'execution_id': 'exec_r7_a', 'id': 'TASK-2'})
b = m.target_for({'execution_id': 'exec_r7_b', 'id': 'TASK-2'})
print(1 if a != b and 'exec_r7_a' in a and 'exec_r7_b' in b else 0, a, b)
PY
)"
WS_OK="$(echo "$WS_SAMPLE" | awk '{print $1}')"
echo "  样本:$WS_SAMPLE"
a "★★ workspace 路径确实按 execution_id 派生(隔离机制结构性成立,不是共享目录)" \
  bash -c "[ '$WS_OK' = '1' ]"

rec R7 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "limit=1 截断=$COUNT1;workspace 隔离样本=$WS_SAMPLE。真并发(两个真 Driver 同时跑)未在本轮执行——理由见脚本头部。"

echo "▶ 收尾"
RUN_ID1="$(echo "$CLAIM1" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['board']=='$BOARD1': print(c['run_id']); break
" 2>/dev/null)"
[ -n "$RUN_ID1" ] && observe_complete "$CHILD1" "$RUN_ID1" "$RUNNER_ID" "$BOARD1" "$R_PROJECT" done >/dev/null 2>&1
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
runner_cleanup_board "$BOARD1" "R7 探针清场"
runner_cleanup_board "$BOARD2" "R7 探针清场"

printf '\n== R7 同项目并发隔离: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
