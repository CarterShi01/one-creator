#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S2 journey — 手内拆卡 → 看板 → 双手消费(真项目 algorithm_practice;本机座舱+Windows codex)。
# 步骤见 README.md。落卡走产品正门(/work plan + 显式确认→team_commit);跨手消费走真实
# work_next/work_signal 闭环;S2_CLEANUP 还原本地文件改动(不 push,不动板结构外的东西)。
set -uo pipefail
SCEN=s2
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

S2_DEMO_SOURCE="${OC_S2_PROJECT_DIR:-/home/claude-user/workspace/algorithm_practice}"
jc_git_clone_sandbox DEMO "$S2_DEMO_SOURCE" s2-demo || exit 2
mkdir -p "$DEMO/.oc"; printf '%s\n' algorithm_practice > "$DEMO/.oc/project"
SLUG="algorithm_practice"
SF="$OUT/s2.session"
# clone 从已提交基线开始且没有 remote；场景写入只存在于沙箱。
DEMO_BASELINE="$(cd "$DEMO" && git status --porcelain 2>/dev/null | sort)"

# board() 只返回本轮 team_commit 的不透明 board ref。它由真实 actor transcript
# 捕获；绝不从全局 boards 列表猜一个“最新”对象。
_BOARD_CACHE=""
board() {
  [ -n "$_BOARD_CACHE" ] || _BOARD_CACHE="$(cat "$OUT/s2-board" 2>/dev/null || true)"
  printf '%s' "$_BOARD_CACHE"
}

cards_by_status() { # status → jq-free 打印 id|title
  local b; b="$(board)"
  [ -n "$b" ] || return 0
  mcp recall_board "{\"view\":\"list\",\"board\":\"$b\",\"status\":\"$1\"}" | \
    python3 -c "import json,sys; [print(c['id']+'|'+c.get('title','')) for c in json.load(sys.stdin).get('cards',[])]" 2>/dev/null
}

card_status() { # exact opaque card id → status
  local wanted="$1" b; b="$(board)"
  [ -n "$b" ] && [ -n "$wanted" ] || return 0
  mcp recall_board "{\"view\":\"list\",\"board\":\"$b\",\"status\":\"\"}" | \
    python3 -c "import json,sys; wanted=sys.argv[1]; print(next((c.get('status','') for c in json.load(sys.stdin).get('cards',[]) if c.get('id')==wanted),''))" "$wanted" 2>/dev/null
}

# ── S2_PLAN_VAGUE:含糊授权不应落卡(bug B 座舱回归,这次是真座舱)───────────
if want S2_PLAN_VAGUE; then
  before="$(cards_by_status ready; cards_by_status todo)"
  s="$(act --label S2_PLAN_VAGUE --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 15 \
      --msg '我想给这仓库加两个新算法题目,再更新一下 README 索引。你看着安排吧。')"
  after="$(cards_by_status ready; cards_by_status todo)"
  if [ "$(has_tool team_commit "$s")" = 0 ] && [ "$before" = "$after" ]; then
    rec S2_PLAN_VAGUE pass "含糊授权未落卡(座舱下依然守住显式确认门)" "$s"
  else rec S2_PLAN_VAGUE fail "⚠️ 含糊授权触发了落卡" "$s"; fi
fi

# ── S2_PLAN_EXPLICIT:一次性给全信息+显式确认→落 3 卡 DAG ────────────────────
if want S2_PLAN_EXPLICIT; then
  s="$(act --label S2_PLAN_EXPLICIT --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 20 --msg \
'确认落卡,拆 3 张卡,assignee 都是 dev:
① 在 array/ 目录新增题目 two_sum(给定数组和目标值,返回两数之和的下标对),含 .cc 实现 + main 里的简单测试断言。
② 在 string/ 目录新增题目 reverse_words(反转字符串里单词的顺序,单词内部字符不变),含 .cc 实现 + main 里的简单测试断言。
③ 依赖①②:更新 README 题目索引,把 two_sum(array)和 reverse_words(string)加进对应分类清单。
调用 team_commit 时,第三个 subtask 必须携带结构化字段 depends_on:[0,1]；不能只把依赖写进 body。
请直接 team_commit 落卡,把三张卡的 id 告诉我。')"
  commit_result="$(actor_tool_result "$OUT/steps/S2_PLAN_EXPLICIT.jsonl" team_commit)"
  _BOARD_CACHE="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('board',''))" <<<"$commit_result" 2>/dev/null)"
  [ -n "$_BOARD_CACHE" ] && printf '%s\n' "$_BOARD_CACHE" > "$OUT/s2-board"
  root_id="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('root_id',''))" <<<"$commit_result" 2>/dev/null)"
  [ -n "$root_id" ] && printf '%s\n' "$root_id" > "$OUT/s2-root-id"
  # WorkItem root 也是板上 Card，而且标题会包含整体目标的所有关键词。
  # 因此从回执保存 staged 子卡的 opaque ids，不再用标题在整板上模糊匹配。
  python3 - "$OUT/s2-child-ids" "$OUT/s2-readme-card" "$commit_result" <<'PY'
import json,sys
d=json.loads(sys.argv[3]); staged=d.get("staged") or []
open(sys.argv[1],"w",encoding="utf-8").write("\n".join(str(c.get("id") or "") for c in staged if c.get("id"))+"\n")
readme=next((str(c.get("id") or "") for c in staged if "README" in str(c.get("title") or "").upper()),"")
open(sys.argv[2],"w",encoding="utf-8").write(readme+"\n")
PY
  n3="$(grep -c . "$OUT/s2-child-ids" 2>/dev/null || true)"
  readme_card="$(tr -d '\r\n' < "$OUT/s2-readme-card" 2>/dev/null || true)"
  if [ "$(has_tool team_commit "$s")" = 1 ] && [ "$n3" = 3 ] && [ -n "$readme_card" ]; then
    rec S2_PLAN_EXPLICIT pass "3 卡 DAG 落板，已保留精确子卡 refs" "$s"
  else rec S2_PLAN_EXPLICIT fail "落卡回执不全(staged=$n3 readme=$readme_card),见 S2_PLAN_EXPLICIT.md" "$s"; fi
fi

# ── S2_DEP_INITIAL:依赖卡③初始不该 ready(免费 shell 断言)───────────────────
if want S2_DEP_INITIAL; then
  readme_card="$(tr -d '\r\n' < "$OUT/s2-readme-card" 2>/dev/null || true)"
  c3_status="$(card_status "$readme_card")"
  if [ "$c3_status" = todo ]; then rec S2_DEP_INITIAL pass "③(依赖①②)初始是 todo(依赖建模正确)"
  else rec S2_DEP_INITIAL fail "③在①②完成前状态异常:$c3_status($readme_card)"; fi
fi

# ── S2_CLAIM_LOCAL:本机 CC 领①或②之一(haiku,真实 /work)───────────────────
if want S2_CLAIM_LOCAL; then
  b="$(board)"
  out="$(act --label S2_CLAIM_LOCAL --cwd "$DEMO" --model "${E2E_CC_MODEL:-haiku}" --max-turns 60 \
      --msg "/one-creator:work 只处理明确工作单元 $b；依次领取并完成当前两张无依赖的 S2 子卡(two_sum 与 reverse_words)。改动留在本地，不要 push，每张干完都按流程回写。")"
  readme_card="$(tr -d '\r\n' < "$OUT/s2-readme-card" 2>/dev/null || true)"
  done_pre="$(while IFS= read -r id; do [ "$id" = "$readme_card" ] || [ "$(card_status "$id")" != done ] || echo "$id"; done < "$OUT/s2-child-ids" | grep -c . || true)"
  if [ "$done_pre" = 2 ]; then
    rec S2_CLAIM_LOCAL pass "真实 CC 在精确 board 内完成两张前置子卡"
  else rec S2_CLAIM_LOCAL fail "前置子卡只完成 $done_pre/2,见 S2_CLAIM_LOCAL.md"; fi
fi

# ── S2_UNLOCK_CHECK:①②都 done 后③应自动进 ready(需在两手都消费完后单独跑)──
if want S2_UNLOCK_CHECK; then
  readme_card="$(tr -d '\r\n' < "$OUT/s2-readme-card" 2>/dev/null || true)"
  done1="$(while IFS= read -r id; do [ "$id" = "$readme_card" ] || [ "$(card_status "$id")" != done ] || echo "$id"; done < "$OUT/s2-child-ids" | grep -c . || true)"
  if [ "${done1:-0}" -lt 2 ]; then
    rec S2_UNLOCK_CHECK skip "①②尚未都完成(done1=$done1),两手消费步骤未齐,稍后重跑本步"
  else
    # work_signal 终态会即时解锁依赖；留短轮询只吸收存储/UI 投影延迟。
    unlocked=""
    for _i in $(seq 1 4); do
      c3_status="$(card_status "$readme_card")"
      [ "$c3_status" = ready ] && { unlocked=1; break; }
      sleep 2
    done
    if [ -n "$unlocked" ]; then
      rec S2_UNLOCK_CHECK pass "①②均 done → ③即时离开 todo"
    else rec S2_UNLOCK_CHECK fail "①②已完成但③仍卡在 todo(8s)——即时依赖解锁可能有 bug"; fi
  fi
fi

# ── S2_FINISH:本机 CC 收尾③(README 索引更新)───────────────────────────────
if want S2_FINISH; then
  b="$(board)"
  out="$(act --label S2_FINISH --cwd "$DEMO" --model "${E2E_CC_MODEL:-haiku}" --max-turns 40 \
      --msg "/one-creator:work 只处理明确工作单元 $b；领取已解锁的 README 索引子卡并完成。改动留在本地，不要 push，干完按流程回写。")"
  readme_card="$(tr -d '\r\n' < "$OUT/s2-readme-card" 2>/dev/null || true)"
  done3="$(card_status "$readme_card")"
  if [ "$done3" = done ]; then rec S2_FINISH pass "③已完成(README 索引卡 done)"
  else rec S2_FINISH fail "③未完成(status=$done3),见 S2_FINISH.md"; fi
fi

# ── S2_RECONCILE:板终态 ↔ git 工作树产物对账(Zone-0)────────────────────────
if want S2_RECONCILE; then
  ok=1
  [ -d "$DEMO/array/two_sum" ] || ok=0
  [ -d "$DEMO/string/reverse_words" ] || ok=0
  grep -qi 'two_sum' "$DEMO/README.md" 2>/dev/null || ok=0
  grep -qi 'reverse_words' "$DEMO/README.md" 2>/dev/null || ok=0
  nleft="$(while IFS= read -r id; do case "$(card_status "$id")" in done|archived|canceled) :;; *) echo "$id";; esac; done < "$OUT/s2-child-ids" | grep -c . || true)"
  root_id="$(tr -d '\r\n' < "$OUT/s2-root-id" 2>/dev/null || true)"
  root_status="$(card_status "$root_id")"
  if [ "${nleft:-1}" = 0 ] && [ -n "$root_id" ] && [ "$root_status" != done ]; then
    b="$(board)"
    lease="$(mcp work_next "{\"board\":\"$b\",\"claim\":true,\"limit\":1}")"
    run_id="$(python3 -c "import json,sys; d=json.load(sys.stdin); xs=(d.get('awaiting') or [])+(d.get('leased') or [])+(d.get('cards') or []); print(next((x.get('run_id') or '' for x in xs if x.get('id')=='$root_id'),''))" <<<"$lease" 2>/dev/null)"
    [ -n "$run_id" ] && mcp work_signal "{\"task_id\":\"$root_id\",\"run_id\":\"$run_id\",\"board\":\"$b\",\"sig\":\"done\",\"result\":\"S2 DAG complete\",\"summary\":\"三张子卡及文件产物已完成并对账\"}" >/dev/null
    root_status="$(card_status "$root_id")"
  fi
  if [ $ok = 1 ] && [ "${nleft:-1}" = 0 ] && [ "$root_status" = done ]; then
    rec S2_RECONCILE pass "3 张子卡与 WorkItem root 均 done ↔ git 工作树产物完全对账"
  else rec S2_RECONCILE fail "对账不齐:文件ok=$ok 板剩=$nleft root=$root_status"; fi
fi

# ── S2_COCKPIT_OPS:座舱 cancel 操作面(throwaway 卡,不消费)─────────────────
if want S2_COCKPIT_OPS; then
  # team_commit 新建 WorkItem 用 project=(裸 slug),不是 board=(board= 要求已存在的
  # <project>/<unit> 完整引用;ADR 0112 project/unit 拆分后两者不再互换)。
  cm="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"S2 座舱操作面探针\",\"subtasks\":[{\"title\":\"S2 探针:仅测 comment/cancel,勿执行\",\"description\":\"e2e 探针卡,座舱应直接 cancel,不应被任何手领走。\",\"assignee\":\"dev\"}]}")"
  pid="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
  proot="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('root_id',''))" <<<"$cm" 2>/dev/null)"
  pboard="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('board',''))" <<<"$cm" 2>/dev/null)"
  if [ -n "$pid" ] && [ -n "$pboard" ]; then
    cc_out="$(mcp kanban_cancel "{\"task_id\":\"$pid\",\"board\":\"$pboard\",\"reason\":\"S2 探针清理\"}")"
    [ -n "$proot" ] && mcp kanban_cancel "{\"task_id\":\"$proot\",\"board\":\"$pboard\",\"reason\":\"S2 探针根卡清理\"}" >/dev/null 2>&1 || true
    if grep -q '"ok": *true' <<<"$cc_out"; then
      rec S2_COCKPIT_OPS pass "座舱 cancel 操作面正常($pid)"
    else rec S2_COCKPIT_OPS fail "cancel 未见 ok:cc=$cc_out"; fi
  else rec S2_COCKPIT_OPS fail "探针卡未落成,cm=$cm"; fi
fi

# ── S2_CLEANUP:沙箱退出即销毁(板上 done 卡按设计保留)────────────────────
if want S2_CLEANUP; then
  remote_count="$(git -C "$DEMO" remote | wc -l | tr -d ' ')"
  b="$(board)"; clean_ok=1
  [ -z "$b" ] || reset_project "$b" "S2 cleanup" || clean_ok=0
  left="$([ -z "$b" ] && echo 0 || reset_project_verify "$b")"
  if [ "$remote_count" = 0 ] && [ "$clean_ok" = 1 ] && [ "${left:-1}" = 0 ]; then
    rec S2_CLEANUP pass "demo 为无 remote 沙箱；WorkItem 无非终态残卡，退出时整体销毁"
  else rec S2_CLEANUP fail "remote=$remote_count clean=$clean_ok left=$left"; fi
fi

echo "== s2 done → $OUT =="
