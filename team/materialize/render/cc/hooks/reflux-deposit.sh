#!/usr/bin/env bash
# UserPromptSubmit hook — 学习回流【自动触发 + 判断把关】(#7,ADR 0021)。
#
# 从"开场一次性提醒"挪到"会话中**周期自动触发**一次回流判断":每隔 OC_REFLUX_NUDGE_INTERVAL(默认 1200s
# = 20min)注入一句"刚才有没有值得回流的?有就 learn_deposit(判断把关:只上浮高价值),无则免"。
#   · **触发自动**(不靠模型记得 = 不漏,补"纯手动会漏"那端);
#   · **内容判断**(只上浮"会改变未来跨任务决策"的 = 不污染,守有界/联邦记忆);
#   照抄 Hermes 原生 background_review 的形态(自动但筛)。
# CC 约束:Stop hook 不能注入 additionalContext(只能 block,会打断)→ 用不打断的 UserPromptSubmit 周期 nudge。
#
# 回流经 brain-mcp 手面 learn_deposit:写进**可移植**项目记忆(hermes-home/projects/<slug>/memory.md,git)
# + 排进每周 reflect 回放(喂活 Hermes 学习闭环);founder 可在周报里看回流了啥、随手 prune(自动≠失控)。
set -euo pipefail

# 闸:在【任何 OC 项目】里就提醒(不只领卡时)——日常非卡也把有价值的顺手上报。
# OC_GATE_ANY_PROJECT=1 = 广播模式(board 可达即激活,不要求有活卡);非 OC 目录仍静默(= 原生 CC)。
_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  OC_GATE_ANY_PROJECT=1 python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

# 周期限流:每 OC_REFLUX_NUDGE_INTERVAL(默认 1200s)最多 nudge 一次,多数 prompt 一次文件读即返回、零打扰。
_OCDIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/oc"   # 手全局戳收进 CC 配置目录 oc/(不散在 $HOME 根;容器手 CLAUDE_CONFIG_DIR 也对)
_TS="${_OCDIR}/reflux-nudge-ts"
_IV="${OC_REFLUX_NUDGE_INTERVAL:-1200}"
_now="$(date +%s)"
_last="$(cat "$_TS" 2>/dev/null || echo 0)"
case "$_last" in (''|*[!0-9]*) _last=0;; esac
if [ "$(( _now - _last ))" -lt "$_IV" ]; then exit 0; fi
mkdir -p "$_OCDIR" 2>/dev/null || true
echo "$_now" > "$_TS" 2>/dev/null || true

cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "自动学习提醒(OC):本会话至此若踩到【会改变未来做法】的坑、或摸出可复用流程 → 调 mcp__brain-mcp__learn_deposit(content=\"<一句话>\", role=\"<可选>\") 顺手记一句(只上浮高价值;跨项目的全局事实归 MEMORY/USER、不走这条;无则免)。攒一周由 Hermes 提炼成候选 skill。想当场把整段 session 蒸馏成一条正式 skill 进资源中心,用 /learn。"
  }
}
JSON
