#!/usr/bin/env bash
# SessionStart hook — squad 恢复(ADR 0038/0039)。
# 按 cwd→slug 从脑(brain-mcp squad_get)拉本项目 squad → 物化角色到可见位 ~/.claude/agents/。
# session 断/换机重开 → squad 自动回来(中心化 payoff)。脑不可达 → 用本地缓存降级。
# **自门控**:squad-sync 在"未配置 squad 且无缓存"时 no-op(迁移期保持现状,不剪 all-enabled);
# 非 OC 目录解析出的 slug 也只是 no-op。故无需 oc-gate;fail-safe,绝不阻断会话。
# projector 装到 ~/.claude/hooks/oc-squad-restore.sh。
set -uo pipefail

_SYNC="${HOME}/.claude/hooks/lib/squad-sync.py"
[ -f "$_SYNC" ] || exit 0
command -v python3 >/dev/null 2>&1 || exit 0

# 物化是副作用(改 ~/.claude/agents/);短超时,脑不在也不拖慢启动。stderr 丢弃,绝不报错出去。
timeout 6 python3 "$_SYNC" sync >/dev/null 2>&1 || true
exit 0
