#!/usr/bin/env bash
# notebook-backup.sh — 同步 one-creator/notebook ↔ CarterShi01/notebook-manager(host 侧,SSH)。
#
# notebook 已从 hermes-home 迁出,成为独立项目 repo,不再搭 hermes-home 备份车 → 自己同步。
# 三方工作副本:此服务器(host,机器写:notion-import / 未来 wiki-fold)+ Mac Obsidian(人写),
# GitHub(notebook-manager)当枢纽。commit 本地 → pull --rebase 拉远端/Obsidian → push;
# 冲突干净 abort 报警,绝不静默覆盖(同 hermes-home/scripts/backup.sh 的纪律)。
#
# 在 host 跑(host 有 git@github SSH 认证)。手动:bash external/notebook/notebook-backup.sh
# 自动:host crontab(如 */15 * * * *)或等学习回路上线时挂。stdout 约定:正常静默,出错才打印。
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NB="$ROOT/notebook"
cd "$NB" || { echo "[nb-backup] 无 $NB"; exit 1; }
[ -d .git ] || { echo "[nb-backup] $NB 不是 git 仓"; exit 1; }

ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ID=(-c user.name="notebook-manager" -c user.email="notebook@one-creator.local")
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=accept-new"

git "${ID[@]}" add -A
git diff --cached --quiet || git "${ID[@]}" commit -q -m "backup: $ts" || true

# 先拉(Mac Obsidian 等的改动)再推;冲突就 abort,不覆盖
if ! git "${ID[@]}" pull --rebase --autostash -q origin master 2>/dev/null; then
  git rebase --abort 2>/dev/null || true
  echo "[nb-backup] ⚠️ rebase 冲突,已 abort — 需人工解决,本轮未 push。"; exit 1
fi
git "${ID[@]}" push -q origin HEAD || { echo "[nb-backup] ⚠️ push 失败(检查 SSH / 网络)。"; exit 1; }
