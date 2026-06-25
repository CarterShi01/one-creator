#!/usr/bin/env bash
# install-sources.sh — clone+pin founder-ambient 的采集件到 vendor/(同 OC vendor 钉死机制)。
# vendor/ 全 gitignored:不改上游、按 commit 重 clone(改动若有走 patch,重放在 build 时)。
# 钉子真相源:founder-ambient/sources/VENDOR.md。装好后这些采集件供 scripts/adapters/ 调。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
V="$ROOT/vendor/founder-ambient"
mkdir -p "$V"

pin() {  # pin <dir> <repo-url> <commit>
  local dir="$V/$1" url="$2" commit="$3"
  if [ ! -d "$dir/.git" ]; then git clone "$url" "$dir"; fi
  git -C "$dir" fetch --quiet origin "$commit" 2>/dev/null || git -C "$dir" fetch --quiet origin
  git -C "$dir" checkout --quiet "$commit"
  echo "✅ pinned $1 @ ${commit:0:12}"
}

# —— 钉子(与 sources/VENDOR.md 一致;漂移即改这里+那里)——
pin hpi             https://github.com/karlicoss/HPI.git                68e3ed123c3539d16949f49d8b42b1c44b8c1876
pin github-to-sqlite https://github.com/dogsheep/github-to-sqlite.git   eaef8ffd3f46be6c26062237ed88b4c2202a1c44
pin beancount       https://github.com/beancount/beancount.git          a3cb3fd9f946d6213dd350fb87709a8ef198301d
pin activitywatch   https://github.com/ActivityWatch/activitywatch.git  930a9d509713e9f700d17018587b65945e31b01d

echo
echo "下一步(各采集件自身安装,需账号/数据才跑通):"
echo "  pip install -e $V/beancount $V/github-to-sqlite $V/hpi"
echo "  ActivityWatch:装本机守护进程(aw-server),见其 README"
