#!/usr/bin/env bash
# budget.sh — 操作预算(旅程 e2e 的第二类断言)。
#
# ## 它守的是「体验退化」,而功能测试对此完全失明
#
#   **操作预算 = 完成一件事,人必须做的「决定次数 + 输入次数」。**
#   不数点击(那是 UI 细节),数**认知动作** —— 每一次「我得想一下然后告诉系统」算一次;
#   读系统的输出不算。
#
# ADR 0093 的核心指标就是它(一件跨手的活:6+ → 2)。没有这类断言,
# 那张对比表只是一句宣言:**功能没坏但预算涨了,今天不会有任何东西红。**
#
# ## 怎么计
#
# 旅程脚本在每一次"需要人给输入/做决定"的地方显式 `budget_turn "<在做什么>"`。
# 这**必须是显式的**:自动推断(比如数 prompt 里的问号)会把"系统自己判断然后报出理由"
# 误记成一次决定,而那恰恰是 ADR 0093 想消灭的东西 —— 判据会被指标带跑偏。

_BUDGET_N=0
_BUDGET_STEPS=()
_BUDGET_MAX=0
_BUDGET_NAME=""

# budget_begin <旅程名> <上限>
budget_begin() {
  _BUDGET_NAME="$1"; _BUDGET_MAX="$2"
  _BUDGET_N=0; _BUDGET_STEPS=()
}

# budget_turn <在做什么> — 记一次人的认知动作。
budget_turn() {
  _BUDGET_N=$((_BUDGET_N + 1))
  _BUDGET_STEPS+=("$_BUDGET_N. $1")
}

# budget_assert — 超了就红,并打印**超在哪一步**(只说总数没法指导修改)。
budget_assert() {
  if [ "$_BUDGET_N" -gt "$_BUDGET_MAX" ]; then
    echo "操作预算超标:$_BUDGET_NAME 声明 $_BUDGET_MAX,实际 $_BUDGET_N"
    printf '  · %s\n' "${_BUDGET_STEPS[@]}"
    return 1
  fi
  echo "预算 $_BUDGET_N/$_BUDGET_MAX"
}

# budget_report — 无论过没过都打印,给人看趋势。
budget_report() {
  echo "== $_BUDGET_NAME 预算 $_BUDGET_N/$_BUDGET_MAX =="
  [ ${#_BUDGET_STEPS[@]} -gt 0 ] && printf '  · %s\n' "${_BUDGET_STEPS[@]}"
  return 0
}
