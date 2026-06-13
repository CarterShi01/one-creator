#!/usr/bin/env bash
# oc-reflux · Stop hook (ADR 0021 学习回流的自动 hook)。
#
# 嘴在手上(ADR 0020)时,CC 这段交互学到的"会改变未来跨任务决策"的高价值结论,默认只留在本地
# session、随会话蒸发。本 hook 在 CC 每次想结束会话时**提示一次**:把这类结论用 brain-mcp 的
# reflux_deposit 回流进**可移植的脑记忆**(hermes-home/projects/<slug>/memory.md,git 备份)。
# 由 CC 自己判断有没有值得存的(hook 只负责"逼它想一次"),无则直接结束。
#
# 防无限循环:Stop hook 的 block 会让 CC 续跑一轮;那一轮再次 Stop 时输入带 stop_hook_active=true,
# 此时直接放行 → 保证每会话只提示一次(纯 grep,无 jq 依赖,跨 CC 版本稳)。
#
# 契约(claude-code Stop hook):stdin=JSON(含 stop_hook_active);stdout 输出
#   {"decision":"block","reason":...} = 拦下结束、把 reason 喂回 CC 续跑;exit 0 空输出 = 放行结束。
set -euo pipefail

input="$(cat)"

# 已是「被本 hook block 后的续跑轮」→ 放行,避免循环。
if printf '%s' "$input" | grep -Eq '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then
  exit 0
fi

# 否则:拦一次,提示 CC 回流本次高价值学习(它自己判断要不要存)。
cat <<'JSON'
{"decision":"block","reason":"【ADR 0021 学习回流 · 每会话仅此一次】结束前先想一下:本次是否产生了会改变未来跨任务决策的高价值结论 / 教训 / 用户偏好 / 可复用做法?若有,调用 mcp__brain-mcp__reflux_deposit(content=\"<一句话结论>\", title=\"<可选>\") 把它回流进可移植的脑记忆(别让学习只留在本地 session;只上浮结论、细节留原处)。可复用的『做法/流程』则考虑沉淀成 skill。若本次确无此类结论,无需调用,直接结束即可。"}
JSON
