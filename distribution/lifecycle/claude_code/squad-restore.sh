#!/usr/bin/env bash
# SessionStart hook — squad 缓存刷新(ADR 0038)。
# 按 cwd→slug 从 OC App get-squad 拉本项目 Team runtime selection → 刷新本地缓存,
# 供 PreToolUse 门(squad_gate.py)live 读。全加载下角色都在,本钩子**不搬 agent 文件**。
# 脑不可达 → 保留旧缓存。fail-safe,绝不阻断会话。本文件属于 plugin，
# helper 从 plugin 自身目录解析，不依赖旧全局 hooks 投影。
set -uo pipefail

SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_SYNC="$SCRIPT_ROOT/lib/squad-sync.py"
[ -f "$_SYNC" ] || exit 0
command -v python3 >/dev/null 2>&1 || exit 0

# 只刷新缓存(无文件搬动);短超时,脑不在也不拖慢启动。stderr 丢弃,绝不报错出去。
timeout 6 python3 "$_SYNC" sync >/dev/null 2>&1 || true
exit 0
