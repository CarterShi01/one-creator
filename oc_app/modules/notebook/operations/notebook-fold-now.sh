#!/usr/bin/env bash
# notebook-fold-now.sh — 手动触发一次 notebook fold(host 侧,无需 docker / sudo)。
#
# 背景:这个 Max 账号不能专供容器(host 还要交互用),OAuth refresh token 轮换会
# 让容器里的 copy creds ~每天过期 → 全自动 cron 跑不稳。所以走半自动:
#   想 fold 时,跑这一条 → 先用 host 当前 live creds 刷新 notebook-manager 手,再 fold。
# 见 docs/notebook-learning-loop.md §8.2、大脑记忆 hand-claude-code-auth-via-cred-copy。
#
# 复用受管 Hermes Provider Home `scripts/notebook-fold.sh` 的全部守卫
# (vault 未初始化 / log 不足 → 静默跳过；401 → 报错跳过)。

set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HH="$(PYTHONPATH="$ROOT" python3 -c 'import storage; storage.root(required=True); print(storage.provider_home("hermes").path)')"
CC="$HH/profiles/notebook-manager/claude-code"
SRC="${HOME}/.claude/.credentials.json"

# 1. 刷新 creds:把 host 当前 live session 的 creds 拷给 notebook-manager 手
if [ -f "$SRC" ]; then
  cp "$SRC" "$CC/.credentials.json" && chmod 600 "$CC/.credentials.json"
  echo "[fold-now] 已从 host 刷新 notebook-manager 手的 creds。"
else
  echo "[fold-now] ⚠️ 找不到 $SRC(host 未登录 claude?)。沿用现有 creds(可能已过期 → 会 401)。"
fi

# 2. 跑 fold(复用 cron 脚本;notebook 已迁出 → NOTEBOOK_DIR 指 host 上的 one-creator/notebook)
NOTEBOOK_DIR="$ROOT/notebook" HERMES_HOME="$HH" bash "$HH/scripts/notebook-fold.sh"
