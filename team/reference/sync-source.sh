#!/usr/bin/env bash
# sync-source.sh — 刷新 team/reference 学习源镜像(ADR 0051/E9)+ 回写 sources.yaml 的 ref。
#
# 源 = git submodule(team/reference/<id>)。sync = 拉上游最新 + 把新 commit 钉回 sources.yaml.ref。
# 用法:
#   team/reference/sync-source.sh <id>        # 刷一个源
#   team/reference/sync-source.sh --all        # 刷所有已注册源
# 只挖不跑(team/reference/README.md):刷的是【被挖的知识快照】,不跑其代码。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"      # team/reference/
ROOT="$(cd "$HERE/../.." && pwd)"                          # repo 根
SOURCES="$HERE/sources.yaml"
cd "$ROOT"

ids() { python3 -c "import yaml,sys; print('\n'.join(s['id'] for s in (yaml.safe_load(open('$SOURCES'))['sources'] or [])))"; }

sync_one() {
  local id="$1" path="team/reference/$1"
  [ -d "$path" ] || { echo "✗ $id:$path 不存在(先 git submodule add 或检查 sources.yaml)" >&2; return 1; }
  echo "→ $id:拉上游最新…"
  git submodule update --remote --init -- "$path" >/dev/null 2>&1 || git -C "$path" pull --ff-only >/dev/null 2>&1 || true
  local ref; ref="$(git -C "$path" rev-parse --short HEAD)"
  # 回写 sources.yaml 的 ref(只改该 id 那条)
  python3 - "$SOURCES" "$id" "$ref" <<'PY'
import sys, yaml
p, sid, ref = sys.argv[1], sys.argv[2], sys.argv[3]
d = yaml.safe_load(open(p))
for s in d.get("sources", []):
    if s.get("id") == sid:
        s["ref"] = ref
yaml.safe_dump(d, open(p, "w"), allow_unicode=True, sort_keys=False)
PY
  echo "✓ $id @ $ref(已钉回 sources.yaml)"
}

case "${1:-}" in
  ""|-h|--help) sed -n '2,12p' "$0"; exit 2 ;;
  --all) for id in $(ids); do sync_one "$id" || true; done ;;
  *) sync_one "$1" ;;
esac

echo "提醒:ref 变了 → git add team/reference/<id> sources.yaml 提交(submodule gitlink + ref 一起)。"
