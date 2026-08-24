#!/usr/bin/env bash
# notebook-backup.sh — 同步 one-creator/notebook ↔ CarterShi01/oc-notebook-bus(host 侧,SSH)。
#
# notebook 已从 hermes-home 迁出,成为独立项目 repo,不再搭 hermes-home 备份车 → 自己同步。
# 三方工作副本:此服务器(host,机器写:notion-import / 未来 wiki-fold)+ Mac Obsidian(人写),
# GitHub(notebook-manager)当枢纽。commit 本地 → pull --rebase 拉远端/Obsidian → push;
# 冲突干净 abort 报警,绝不静默覆盖(同 hermes-home/scripts/backup.sh 的纪律)。
#
# 在 host 跑(host 有 git@github SSH 认证)。手动:bash storage/storage-ops/notebook-backup.sh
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

# commit 时间只能说明「最后一次内容变化」,不能证明「最后一次远端同步」。当 notebook
# 很久没有新内容时,拿 commit 时间做 backup-age 会在每轮 pull/push 都成功的情况下持续
# 误报过期。只有远端分支确实等于本地 HEAD 后才写回执,供 Infra doctor 计算同步新鲜度。
branch="$(git symbolic-ref --quiet --short HEAD)" || {
  echo "[nb-backup] ⚠️ 当前为 detached HEAD,无法验证远端分支。"; exit 1;
}
head="$(git rev-parse HEAD)" || { echo "[nb-backup] ⚠️ 无法读取本地 HEAD。"; exit 1; }
remote_head="$(git ls-remote origin "refs/heads/$branch" 2>/dev/null | awk 'NR == 1 { print $1 }')"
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
