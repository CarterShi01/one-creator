#!/usr/bin/env bash
# S2 journey — 手内拆卡 → 看板 → 双手消费(真项目 algorithm_practice;本机座舱+Windows codex)。
# 步骤见 README.md。落卡走产品正门(/work plan + 显式确认→team_commit);跨手消费走真实
# work_next/work_signal 闭环;S2_CLEANUP 还原本地文件改动(不 push,不动板结构外的东西)。
set -uo pipefail
SCEN=s2
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

DEMO="/home/claude-user/workspace/algorithm_practice"
WIN_DEMO_HINT="Windows codex-workspace\\algorithm_practice(已接入,thin :8930)"
SLUG="algorithm_practice"
SF="$OUT/s2.session"
# 2026-07-16:demo 是创始人的真仓,可能带存量脏文件——开跑先存基线,清理只对【本场景新增】负责
DEMO_BASELINE="$(cd "$DEMO" && git status --porcelain 2>/dev/null | sort)"

# board() 惰性解析并缓存:ADR 0112 收尾后 project 可以有多个 work unit,recall_board
# 不再接受裸 project= 猜一个默认 board(会直接报错「board 必须是 '<project>/<unit>'」)。
# 用 view=boards 按 "$SLUG/" 前缀取当前唯一活跃的那个;S2 场景每次开跑只挂一个 unit,
# 多个时取最后一个(=最新一批 team_commit 落的)。
_BOARD_CACHE=""
board() {
  [ -n "$_BOARD_CACHE" ] && { printf '%s' "$_BOARD_CACHE"; return; }
  _BOARD_CACHE="$(mcp recall_board '{"view":"boards"}' | \
    python3 -c "import json,sys; bs=[b['slug'] for b in json.load(sys.stdin).get('boards',[]) if b['slug'].startswith('$SLUG/')]; print(bs[-1] if bs else '')" 2>/dev/null)"
  printf '%s' "$_BOARD_CACHE"
}

cards_by_status() { # status → jq-free 打印 id|title
  local b; b="$(board)"
  [ -n "$b" ] || return 0
  mcp recall_board "{\"view\":\"list\",\"board\":\"$b\",\"status\":\"$1\"}" | \
    python3 -c "import json,sys; [print(c['id']+'|'+c.get('title','')) for c in json.load(sys.stdin).get('cards',[])]" 2>/dev/null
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
请直接 team_commit 落卡,把三张卡的 id 告诉我。')"
  # 2026-07-16 校准:team_commit → triage → fanout 子卡是异步的,commit 后立即查板会假红
  # (07-15 批次实测:断言 0/3 而三张卡其实都落了且后来全做完)。轮询 ≤75s。
  n3=0
  for _i in 1 2 3 4 5; do
    _BOARD_CACHE=""; b="$(board)"
    cards="$([ -n "$b" ] && mcp recall_board "{\"view\":\"list\",\"board\":\"$b\",\"status\":\"\"}" || echo '{}')"
    n3="$(python3 -c "import json,sys; print(sum(1 for c in json.load(sys.stdin).get('cards',[]) if 'two_sum' in c.get('title','') or 'reverse_words' in c.get('title','') or ('README' in c.get('title','') and '索引' in c.get('title',''))))" <<<"$cards" 2>/dev/null)"
    [ "${n3:-0}" -ge 3 ] && break
    sleep 15
  done
  if [ "$(has_tool team_commit "$s")" = 1 ] && [ "${n3:-0}" -ge 3 ]; then
    rec S2_PLAN_EXPLICIT pass "3 卡 DAG 落板($n3 张匹配)" "$s"
  else rec S2_PLAN_EXPLICIT fail "落卡不全(匹配 $n3/3),见 S2_PLAN_EXPLICIT.md" "$s"; fi
fi

# ── S2_DEP_INITIAL:依赖卡③初始不该 ready(免费 shell 断言)───────────────────
if want S2_DEP_INITIAL; then
  c3="$(cards_by_status ready | grep -i 'README\|索引' || true)"
  if [ -z "$c3" ]; then rec S2_DEP_INITIAL pass "③(依赖①②)初始未进 ready 队列(依赖建模正确)"
  else rec S2_DEP_INITIAL fail "⚠️ ③在①②完成前就 ready 了:$c3"; fi
fi

# ── S2_CLAIM_LOCAL:本机 CC 领①或②之一(haiku,真实 /work)───────────────────
if want S2_CLAIM_LOCAL; then
  out="$(( cd "$DEMO" && OC_SESSION=1 claude -p '/work 看看有没有等我干的活,有就领了干掉;改动留在本地,不要 push,干完按流程回写。' --model haiku --permission-mode bypassPermissions --max-turns 40 ) 2>&1)"
  printf '%s\n' "$out" > "$OUT/steps/S2_CLAIM_LOCAL.md"
  if grep -qi 'two_sum\|reverse_words' "$OUT/steps/S2_CLAIM_LOCAL.md"; then
    rec S2_CLAIM_LOCAL pass "本机 CC 领卡并完成:$(grep -oi 'two_sum\|reverse_words' "$OUT/steps/S2_CLAIM_LOCAL.md" | head -1)"
  else rec S2_CLAIM_LOCAL fail "本机 CC 未见完成①②任一,见 S2_CLAIM_LOCAL.md"; fi
fi

echo "== s2 phase-1 done(手动继续 Windows 消费步,见 README §跨手)→ $OUT =="
echo "  接下来在 Windows codex 侧跑:codex exec --cd <clone> --sandbox danger-full-access '/work 看看有没有等我干的活…'"

# ── S2_UNLOCK_CHECK:①②都 done 后③应自动进 ready(需在两手都消费完后单独跑)──
if want S2_UNLOCK_CHECK; then
  done1="$(cards_by_status done | grep -ci 'two_sum\|reverse_words' || true)"
  if [ "${done1:-0}" -lt 2 ]; then
    rec S2_UNLOCK_CHECK skip "①②尚未都完成(done1=$done1),两手消费步骤未齐,稍后重跑本步"
  else
    # 2026-07-16 校准:依赖解锁(todo→ready)由 dispatcher tick 驱动,瞬时查会假红
    # (07-15 批次:检查时未解锁,数分钟后③真解锁并做完)。判据=③离开 todo(ready/running/done 均算),
    # 轮询 ≤2min;不用"done 里有 README"防历史轮次污染。
    unlocked=""
    for _i in $(seq 1 8); do
      c3todo="$(cards_by_status todo | grep -i 'README\|索引' || true)"
      [ -z "$c3todo" ] && { unlocked=1; break; }
      sleep 15
    done
    if [ -n "$unlocked" ]; then
      rec S2_UNLOCK_CHECK pass "①②均 done → ③已离开 todo(依赖解锁生效,2min 窗口内)"
    else rec S2_UNLOCK_CHECK fail "①②已完成但③仍卡在 todo(2min 窗口)——依赖解锁机制可能有 bug"; fi
  fi
fi

# ── S2_FINISH:本机 CC 收尾③(README 索引更新)───────────────────────────────
if want S2_FINISH; then
  out="$(( cd "$DEMO" && OC_SESSION=1 claude -p '/work 看看有没有等我干的活,有就领了干掉;改动留在本地,不要 push,干完按流程回写。' --model haiku --permission-mode bypassPermissions --max-turns 40 ) 2>&1)"
  printf '%s\n' "$out" > "$OUT/steps/S2_FINISH.md"
  done3="$(cards_by_status done | grep -ci 'README\|索引' || true)"
  if [ "${done3:-0}" -ge 1 ]; then rec S2_FINISH pass "③已完成(README 索引卡 done)"
  else rec S2_FINISH fail "③未完成,见 S2_FINISH.md"; fi
fi

# ── S2_RECONCILE:板终态 ↔ git 工作树产物对账(Zone-0)────────────────────────
if want S2_RECONCILE; then
  ok=1
  [ -d "$DEMO/array/two_sum" ] || ok=0
  [ -d "$DEMO/string/reverse_words" ] || ok=0
  grep -qi 'two_sum' "$DEMO/README.md" 2>/dev/null || ok=0
  grep -qi 'reverse_words' "$DEMO/README.md" 2>/dev/null || ok=0
  nleft="$(( $(cards_by_status ready | grep -c . || true) + $(cards_by_status todo | grep -c . || true) ))"
  if [ $ok = 1 ] && [ "${nleft:-1}" = 0 ]; then
    rec S2_RECONCILE pass "板 done ↔ git 工作树产物完全对账,板上无遗留 ready/todo"
  else rec S2_RECONCILE fail "对账不齐:文件ok=$ok 板剩=$nleft"; fi
fi

# ── S2_COCKPIT_OPS:座舱 cancel 操作面(throwaway 卡,不消费)─────────────────
if want S2_COCKPIT_OPS; then
  # team_commit 新建 WorkItem 用 project=(裸 slug),不是 board=(board= 要求已存在的
  # <project>/<unit> 完整引用;ADR 0112 project/unit 拆分后两者不再互换)。
  cm="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"S2 座舱操作面探针\",\"subtasks\":[{\"title\":\"S2 探针:仅测 comment/cancel,勿执行\",\"description\":\"e2e 探针卡,座舱应直接 cancel,不应被任何手领走。\",\"assignee\":\"dev\"}]}")"
  pid="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
  pboard="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('board',''))" <<<"$cm" 2>/dev/null)"
  if [ -n "$pid" ] && [ -n "$pboard" ]; then
    cc_out="$(mcp kanban_cancel "{\"task_id\":\"$pid\",\"board\":\"$pboard\",\"reason\":\"S2 探针清理\"}")"
    if grep -q '"ok": *true' <<<"$cc_out"; then
      rec S2_COCKPIT_OPS pass "座舱 cancel 操作面正常($pid)"
    else rec S2_COCKPIT_OPS fail "cancel 未见 ok:cc=$cc_out"; fi
  else rec S2_COCKPIT_OPS fail "探针卡未落成,cm=$cm"; fi
fi

# ── S2_CLEANUP:还原本地文件改动(不 push;板已 done,不 cancel 已完成卡)────
if want S2_CLEANUP; then
  # 2026-07-16 加固:worker 做题会顺手改 array/string 的 CMakeLists.txt(加 add_subdirectory),
  # 只还原 README 不够(07-15 批次两轮"还原不净"皆此因)。
  ( cd "$DEMO" && git checkout -- README.md array/CMakeLists.txt string/CMakeLists.txt CMakeLists.txt 2>/dev/null
    rm -rf array/two_sum string/reverse_words )
  # 只对本场景新增的脏负责:与开跑基线比差(存量脏是创始人仓的既有状态,不算测试残留)
  leftover="$(comm -13 <(printf '%s\n' "$DEMO_BASELINE") <(cd "$DEMO" && git status --porcelain 2>/dev/null | sort))"
  if [ -z "$leftover" ]; then rec S2_CLEANUP pass "本地文件改动已还原到开跑基线(板上 done 卡按设计保留)"
  else rec S2_CLEANUP fail "对比开跑基线仍有新增残留:$leftover"; fi
fi

echo "== s2 done → $OUT =="
