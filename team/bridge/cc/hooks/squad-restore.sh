#!/usr/bin/env bash
# SessionStart hook — squad 缓存刷新(ADR 0038)。
# 按 cwd→slug 从脑(brain-mcp squad_get)拉本项目 squad → 刷新本地 squad 缓存,
# 供 PreToolUse 门(squad_gate.py)live 读。全加载下角色都在,本钩子**不搬 agent 文件**。
# 脑不可达 → 保留旧缓存。fail-safe,绝不阻断会话。projector 装到 ~/.claude/hooks/oc-squad-restore.sh。
set -uo pipefail

_SYNC="${HOME}/.claude/hooks/lib/squad-sync.py"
[ -f "$_SYNC" ] || exit 0
command -v python3 >/dev/null 2>&1 || exit 0

# 只刷新缓存(无文件搬动);短超时,脑不在也不拖慢启动。stderr 丢弃,绝不报错出去。
timeout 6 python3 "$_SYNC" sync >/dev/null 2>&1 || true
exit 0
