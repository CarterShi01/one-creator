#!/usr/bin/env bash
# UserPromptSubmit hook — 学习回流【自动触发 + 判断把关】(#7,ADR 0021)。
#
# 从"开场一次性提醒"挪到"会话中**周期自动触发**一次回流判断":每隔 OC_REFLUX_NUDGE_INTERVAL(默认 1200s
# = 20min)注入一句"刚才有没有值得回流的?有就 reflux_deposit(判断把关:只上浮高价值),无则免"。
#   · **触发自动**(不靠模型记得 = 不漏,补"纯手动会漏"那端);
#   · **内容判断**(只上浮"会改变未来跨任务决策"的 = 不污染,守有界/联邦记忆);
#   照抄 Hermes 原生 background_review 的形态(自动但筛)。
# CC 约束:Stop hook 不能注入 additionalContext(只能 block,会打断)→ 用不打断的 UserPromptSubmit 周期 nudge。
#
# 回流经 brain-mcp 手面 reflux_deposit:写进**可移植**项目记忆(hermes-home/projects/<slug>/memory.md,git)
# + 排进每周 reflect 回放(喂活 Hermes 学习闭环);founder 可在周报里看回流了啥、随手 prune(自动≠失控)。
set -euo pipefail

# gate-B(#1):board 有活卡才自检,否则静默(= 原生 CC)。helper 由 projector 装到 hooks/lib/oc-gate.py。
_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

# 周期限流:每 OC_REFLUX_NUDGE_INTERVAL(默认 1200s)最多 nudge 一次,多数 prompt 一次文件读即返回、零打扰。
_TS="${HOME}/.oc-reflux-nudge-ts"
_IV="${OC_REFLUX_NUDGE_INTERVAL:-1200}"
_now="$(date +%s)"
_last="$(cat "$_TS" 2>/dev/null || echo 0)"
case "$_last" in (''|*[!0-9]*) _last=0;; esac
if [ "$(( _now - _last ))" -lt "$_IV" ]; then exit 0; fi
echo "$_now" > "$_TS" 2>/dev/null || true

cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "学习回流自检(OC, ADR 0021):本会话至此若产生了【会改变未来跨任务决策】的高价值结论 / 教训 / 用户偏好 / 可复用做法 → 调 mcp__brain-mcp__reflux_deposit(content=\"<一句话>\", role=\"<可选>\") 回流进可移植脑(判断把关:只上浮高价值;跨项目的全局事实归 MEMORY/USER、不走这条;无则免)。可复用『做法/流程』→ 沉淀成 skill。"
  }
}
JSON
