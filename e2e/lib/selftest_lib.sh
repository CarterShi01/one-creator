#!/usr/bin/env bash
# selftest_lib.sh — 三个旅程 lib 的自测。
#
# **一条断言库如果自己没被验过会不会红,它守不住任何东西。**
# 这个仓库吃过好几次"假绿"的亏(断言写死了它要守的那个东西、测试形状≠生产形状),
# 所以这里每条都**正反各验一次**:该绿时绿,该红时红。
#
# 纯离线:不连脑、不起容器。Run:  bash e2e/lib/selftest_lib.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PASS=0; FAIL=0
ok()   { PASS=$((PASS+1)); printf '✅ %s\n' "$1"; }
bad()  { FAIL=$((FAIL+1)); printf '❌ %s  — %s\n' "$1" "${2:-}"; }
# want_ok <名字> <命令…>   want_no <名字> <命令…>
want_ok() { local n="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$n"; else bad "$n" "本该过却红了"; fi; }
want_no() { local n="$1"; shift; if "$@" >/dev/null 2>&1; then bad "$n" "本该红却过了"; else ok "$n"; fi; }

export OC_TOOL_AUDIT_LOG="$(mktemp -d)/calls.jsonl"
source "$HERE/calls.sh"
source "$HERE/budget.sh"
source "$HERE/noise.sh"

# 造一段调用序列(直接写 jsonl,不需要跑脑)
seed() {
  : > "$OC_TOOL_AUDIT_LOG"
  local t
  for t in "$@"; do
    printf '{"ts":"2026-08-06T00:00:00","tool":"%s","principal":"carter","hand":"cc","ok":true,"ms":1}\n' \
      "$t" >> "$OC_TOOL_AUDIT_LOG"
  done
}

echo "== calls.sh =="
seed work_changes work_pending work_respond
want_ok "expect:调过的都认" calls_expect work_changes work_pending work_respond
want_no "expect:没调过的要红" calls_expect work_changes team_commit
want_ok "forbid:没调过的禁忌 → 过" calls_forbid agent_run_approve kanban_unblock
seed work_changes work_pending agent_run_approve
want_no "★ forbid:绕开唯一真相 → 红" calls_forbid agent_run_approve
seed work_changes work_pending work_respond
want_ok "order:对账先于正文 → 过" calls_order work_changes work_pending
seed work_pending work_changes
want_no "★ order:顺序反了 → 红" calls_order work_changes work_pending
seed work_next
want_no "order:被比较的一方没调过 → 红(不是静默过)" calls_order work_changes work_next
seed team_surface team_surface team_surface
[ "$(calls_count team_surface)" = "3" ] && ok "count:重复调用数得出来(context 污染只有计数看得见)" \
  || bad "count" "拿到 $(calls_count team_surface)"

echo
echo "== budget.sh =="
budget_begin "样本" 2; budget_turn "说一句"; budget_turn "回车"
want_ok "预算刚好用完 → 过" budget_assert
budget_begin "样本" 2; budget_turn "说一句"; budget_turn "改一轮"; budget_turn "回车"
want_no "★ 预算超了 → 红(功能没坏但体验退化)" budget_assert
budget_begin "样本" 3; budget_turn "只用了一次"
want_ok "低于上限 → 过" budget_assert

echo
echo "== noise.sh =="
want_ok "干净响应 → 过" noise_assert_clean '{"awaiting":[{"id":"t_1","board":"wi_mine"}]}'
want_no "★ 噪声 principal 漏进来 → 红(I1)" noise_assert_clean "{\"by\":\"$OC_NOISE_PRINCIPAL\"}"
want_no "★ 噪声项目漏进来 → 红(I3)" noise_assert_clean "{\"project\":\"$OC_NOISE_PROJECT\"}"

echo
printf 'journey lib selftest: %s 过 · %s 败\n' "$PASS" "$FAIL"
rm -rf "$(dirname "$OC_TOOL_AUDIT_LOG")"
[ "$FAIL" -eq 0 ]
