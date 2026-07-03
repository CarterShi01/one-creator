#!/usr/bin/env bash
# sync-source.sh — 刷新 records/reference 学习源镜像(ADR 0061 ⑥)+ 回写 sources.yaml 的 ref。
# 形制照抄 team/reference/sync-source.sh,只改路径前缀。
#
# 源 = git submodule(idp-standards/records/reference/<id>)。sync = 拉上游最新 + 把新 commit 钉回 sources.yaml.ref。
# 用法:
#   idp-standards/records/reference/sync-source.sh <id>     # 刷一个源
#   idp-standards/records/reference/sync-source.sh --all    # 刷所有已注册源
# 只挖不跑(README.md):刷的是【被挖的知识快照】,不跑其代码。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"      # idp-standards/records/reference/
ROOT="$(cd "$HERE/../../.." && pwd)"                       # repo 根
SOURCES="$HERE/sources.yaml"
cd "$ROOT"

ids() { python3 -c "import yaml,sys; print('\n'.join(s['id'] for s in (yaml.safe_load(open('$SOURCES'))['sources'] or [])))"; }

sync_one() {
  local id="$1" path="idp-standards/records/reference/$1"
  [ -d "$path" ] || { echo "✗ $id:$path 不存在(先 git submodule add 或检查 sources.yaml)" >&2; return 1; }
  local before; before="$(git -C "$path" rev-parse --short HEAD 2>/dev/null || echo none)"
  echo "→ $id:拉上游最新…"
  # 失败不假成功:update 失败就报错返回,不 re-pin 旧 ref
  if ! git submodule update --remote --init -- "$path" >/dev/null 2>&1; then
    echo "✗ $id:submodule update 失败(网络/上游不可达?)—— ref 未变($before),未钉回" >&2
    return 1
  fi
  local ref; ref="$(git -C "$path" rev-parse --short HEAD)"
  # 回写 ref —— ★只改该 id 块里的 ref 行,保留所有注释(不 full-rewrite)
  python3 - "$SOURCES" "$id" "$ref" <<'PY'
import sys, re
p, sid, ref = sys.argv[1], sys.argv[2], sys.argv[3]
lines = open(p, encoding="utf-8").read().splitlines(keepends=True)
in_block = False
for i, ln in enumerate(lines):
    m = re.match(r'^- id:\s*(\S+)', ln)
    if m:
        in_block = (m.group(1) == sid)
        continue
    if in_block and re.match(r'^\s+ref:\s*', ln):
        lines[i] = re.sub(r'(^\s+ref:\s*)\S*(.*\n?)$', lambda x: x.group(1) + ref + x.group(2), ln)
        in_block = False   # 一个块只改第一处 ref
open(p, "w", encoding="utf-8").write("".join(lines))
PY
  if [ "$ref" = "$before" ]; then echo "✓ $id @ $ref(已是最新,无变化)"; else echo "✓ $id @ $ref(已更新 + 钉回 sources.yaml)"; fi
}

case "${1:-}" in
  ""|-h|--help) sed -n '2,10p' "$0"; exit 2 ;;
  --all) for id in $(ids); do sync_one "$id" || true; done ;;
  *) sync_one "$1" ;;
esac

echo "提醒:ref 变了 → git add idp-standards/records/reference/<id> sources.yaml 提交(submodule gitlink + ref 一起);上游模板变动经 learn-from-<id> miner 有门 re-promote,不自动跟随。"
