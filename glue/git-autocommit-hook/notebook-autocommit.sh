#!/usr/bin/env bash
# One-Creator glue — notebook auto-commit
#
# 把 notebook/(source of truth)的每次变化自动提交到它自己的 git 仓库,
# 实现「每次 run 后记忆/决策/runlog 版本化、可迁移」。
#
# 这是 §11 glue/ 里唯一自写的胶水之一。设计成零额外依赖:
#   - 默认:轮询(polling)模式,只用 git,任何机器都能跑。
#   - 若装了 inotify-tools(Linux)/ fswatch(macOS),自动用事件驱动更省电。
#
# 用法(在宿主机上,one-creator/ 根目录):
#   ./glue/git-autocommit-hook/notebook-autocommit.sh           # 前台
#   ./glue/git-autocommit-hook/notebook-autocommit.sh &         # 后台
#   INTERVAL=5 NOTEBOOK_DIR=./notebook ./glue/git-autocommit-hook/notebook-autocommit.sh
set -euo pipefail

# 默认盯 Hermes 的真实 home(./hermes-home);去掉 notebook 抽象后,直接备份 home。
NOTEBOOK_DIR="${NOTEBOOK_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../hermes-home" && pwd)}"
INTERVAL="${INTERVAL:-10}"   # 轮询/防抖秒数

cd "$NOTEBOOK_DIR"

# notebook/ 必须是它自己的 git 仓库(与外层 one-creator 仓库分离)。
if [ ! -d .git ]; then
  echo "[autocommit] 初始化 notebook git 仓库于 $NOTEBOOK_DIR"
  git init -q
  git branch -M main 2>/dev/null || true
  git add -A
  git -c user.name="one-creator" -c user.email="autocommit@one-creator.local" \
      commit -q -m "chore(notebook): seed" || true
fi

# 有 origin 就 best-effort 推送(VPS 不稳 → 异地备份)。失败不影响本地提交,下次改动重试。
push_if_remote() {
  git remote get-url origin >/dev/null 2>&1 || return 0
  if git push -q origin HEAD 2>/dev/null; then
    echo "[autocommit] pushed -> origin"
  else
    echo "[autocommit] push 失败(网络/认证?下次改动会重试)"
  fi
}

commit_if_dirty() {
  if [ -n "$(git status --porcelain)" ]; then
    git add -A
    # 用 UTC ISO 时间戳作消息;避免依赖宿主 locale。
    local ts; ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    git -c user.name="one-creator" -c user.email="autocommit@one-creator.local" \
        commit -q -m "notebook: autocommit $ts"
    echo "[autocommit] committed @ $ts"
    push_if_remote
  fi
}

echo "[autocommit] 监视 $NOTEBOOK_DIR (INTERVAL=${INTERVAL}s) — Ctrl-C 退出"
commit_if_dirty

if command -v inotifywait >/dev/null 2>&1; then
  echo "[autocommit] 模式:inotify(事件驱动)"
  while true; do
    inotifywait -qq -r -e modify,create,delete,move \
      --exclude '/\.git/' "$NOTEBOOK_DIR" || true
    sleep "$INTERVAL"          # 防抖:聚合一阵子的连续写
    commit_if_dirty
  done
elif command -v fswatch >/dev/null 2>&1; then
  echo "[autocommit] 模式:fswatch(事件驱动)"
  fswatch -o -e '\.git' "$NOTEBOOK_DIR" | while read -r _; do
    sleep "$INTERVAL"
    commit_if_dirty
  done
else
  echo "[autocommit] 模式:polling(每 ${INTERVAL}s)"
  while true; do
    sleep "$INTERVAL"
    commit_if_dirty
  done
fi
