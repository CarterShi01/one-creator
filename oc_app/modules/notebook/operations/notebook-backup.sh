#!/usr/bin/env bash
# notebook-backup.sh — 同步 OC_NOTEBOOK_DIR ↔ CarterShi01/oc-notebook-bus(host 侧,SSH)。
#
# Notebook Module 拥有 Vault 的同步机制；ops/deploy/reconcile_host_cron.py 只负责在
# OC host 注册运行周期。三方工作副本:此服务器(机器写:notion-import / wiki-fold)、
# Mac Obsidian(人写)、GitHub(oc-notebook-bus)枢纽。commit 本地 → pull --rebase 拉
# 远端/Obsidian → push；冲突干净 abort 报警，绝不静默覆盖。
#
# 在 host 跑(host 有 git@github SSH 认证)。手动:
# OC_NOTEBOOK_DIR=/absolute/vault bash oc_app/modules/notebook/operations/notebook-backup.sh
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
NB="${OC_NOTEBOOK_DIR:-$ROOT/../oc-notebook-vault}"
case "$NB" in /*) ;; *) NB="$ROOT/$NB" ;; esac
[ ! -L "$NB" ] || { echo "[nb-backup] $NB 不能是符号链接"; exit 1; }
cd "$NB" || { echo "[nb-backup] 无 $NB"; exit 1; }
[ -d .git ] || { echo "[nb-backup] $NB 不是 git 仓"; exit 1; }

# cron 与人工触发可能撞在一起；同一 Vault 同时只允许一个 git 会话。
command -v flock >/dev/null 2>&1 || { echo "[nb-backup] 缺少 flock"; exit 1; }
exec 9>".git/oc-backup.lock"
flock -n 9 || exit 0

ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ID=(-c user.name="notebook-manager" -c user.email="notebook@one-creator.local")
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=accept-new"
export GIT_TERMINAL_PROMPT=0
remote="${OC_NOTEBOOK_REMOTE:-origin}"
branch="$(git symbolic-ref --quiet --short HEAD)" || {
  echo "[nb-backup] ⚠️ 当前为 detached HEAD,无法同步远端分支。"; exit 1;
}

git "${ID[@]}" add -A
git diff --cached --quiet || git "${ID[@]}" commit -q -m "backup: $ts" || true

# 先拉(Mac Obsidian 等的改动)再推；冲突就 abort，不覆盖。
if ! git "${ID[@]}" pull --rebase --autostash -q "$remote" "$branch" 2>/dev/null; then
  git rebase --abort 2>/dev/null || true
  echo "[nb-backup] ⚠️ rebase 冲突,已 abort — 需人工解决,本轮未 push。"; exit 1
fi
git "${ID[@]}" push -q "$remote" "HEAD:$branch" || { echo "[nb-backup] ⚠️ push 失败(检查 SSH / 网络)。"; exit 1; }

# commit 时间只能说明「最后一次内容变化」，不能证明「最后一次远端同步」。当 notebook
# 很久没有新内容时，拿 commit 时间做 backup-age 会在每轮 pull/push 都成功的情况下持续
# 误报过期。只有远端分支确实等于本地 HEAD 后才写回执，供 Infra doctor 计算同步新鲜度。
head="$(git rev-parse HEAD)" || { echo "[nb-backup] ⚠️ 无法读取本地 HEAD。"; exit 1; }
remote_head="$(git ls-remote "$remote" "refs/heads/$branch" 2>/dev/null | awk 'NR == 1 { print $1 }')"
if [ -z "$remote_head" ] || [ "$remote_head" != "$head" ]; then
  echo "[nb-backup] ⚠️ 远端 $branch 未验证为本地 HEAD,本轮不写成功回执。"; exit 1
fi

receipt="$NB/.git/oc-backup-last-success.json"
python3 - "$receipt" "$branch" "$head" <<'PY'
import json
import os
import sys
import time

path, branch, head = sys.argv[1:]
now = time.time()
payload = {
    "schema": 1,
    "branch": branch,
    "head": head,
    "remote_verified_at": now,
    "remote_verified_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
}
tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8") as stream:
    json.dump(payload, stream, ensure_ascii=False, sort_keys=True)
    stream.write("\n")
os.replace(tmp, path)
PY
