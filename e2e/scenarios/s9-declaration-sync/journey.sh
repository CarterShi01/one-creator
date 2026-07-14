#!/usr/bin/env bash
# S9 journey — 声明变更传播:roster 加注释行(内容变→bundle 版本变;零语义,免 commit)
# → rebuild bundle → L2 手感知漂移 → oc sync 收敛 → revert + 再收敛。trap 兜底必还原。
set -uo pipefail
SCEN=s9
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

ROSTER="$REPO/team/core/roster.yaml"
MARK="# e2e-s9-drift-probe $(date +%s)(测试注释,journey 结束自动删)"
restore_roster() { ( cd "$REPO" && git checkout -- team/core/roster.yaml 2>/dev/null ) || true; }
trap 'restore_roster' EXIT INT TERM

bundle_ver() { python3 -c "import json;print(json.load(open('$REPO/team/.gen/bundles/cc.manifest.json')).get('version') or json.load(open('$REPO/team/.gen/bundles/cc.manifest.json')).get('sha','?'))" 2>/dev/null; }
l2_stamp() { timeout 30 ssh l3-host 'python3 -c "import json;d=json.load(open(\"/home/ubuntu/.claude/oc/harness-version\"));print(d.get(\"version\") or d.get(\"sha\",\"?\"))" 2>/dev/null'; }

# ── S9_MUTATE:声明变更 + 重建 bundle,版本必须变 ─────────────────────────────
if want S9_MUTATE; then
  v0="$(bundle_ver)"
  printf '%s\n' "$MARK" >> "$ROSTER"
  ( cd "$REPO" && python3 team/materialize/serve/build_bundle.py ) > "$OUT/steps/S9_MUTATE.log" 2>&1
  v1="$(bundle_ver)"
  if [ -n "$v1" ] && [ "$v0" != "$v1" ]; then rec S9_MUTATE pass "声明变更→bundle 版本 $v0 → $v1"
  else rec S9_MUTATE fail "版本未变(v0=$v0 v1=$v1),见 log"; fi
fi

# ── S9_DRIFT:L2 本地戳 ≠ 脑端新 manifest(漂移可检)──────────────────────────
if want S9_DRIFT; then
  st="$(l2_stamp)"; mv="$(bundle_ver)"
  if [ -n "$st" ] && [ -n "$mv" ] && [ "$st" != "$mv" ]; then
    rec S9_DRIFT pass "漂移可检:L2 戳=$st ≠ 脑端 manifest=$mv"
  else rec S9_DRIFT fail "st=$st mv=$mv(相同或取不到)"; fi
fi

# ── S9_SYNC:L2 oc sync 收敛到新版本 ─────────────────────────────────────────
if want S9_SYNC; then
  timeout 120 ssh l3-host 'export PATH=$PATH:~/.local/bin; oc sync' > "$OUT/steps/S9_SYNC.log" 2>&1
  st="$(l2_stamp)"; mv="$(bundle_ver)"
  if [ -n "$st" ] && [ "$st" = "$mv" ]; then rec S9_SYNC pass "sync 后 L2 戳=$st == 脑端 manifest(收敛)"
  else rec S9_SYNC fail "sync 后仍漂移:st=$st mv=$mv,见 log"; fi
fi

# ── S9_REVERT:声明还原 + bundle 重建 + L2 再收敛 → 全链回到起点 ────────────────
if want S9_REVERT; then
  restore_roster
  ( cd "$REPO" && python3 team/materialize/serve/build_bundle.py ) >> "$OUT/steps/S9_MUTATE.log" 2>&1
  timeout 120 ssh l3-host 'export PATH=$PATH:~/.local/bin; oc sync' > "$OUT/steps/S9_REVERT.log" 2>&1
  st="$(l2_stamp)"; mv="$(bundle_ver)"
  clean="$(cd "$REPO" && git status --porcelain team/core/roster.yaml)"
  if [ -z "$clean" ] && [ "$st" = "$mv" ]; then rec S9_REVERT pass "roster 零残留 + L2 已随 revert 后版本收敛($st)"
  else rec S9_REVERT fail "clean=[$clean] st=$st mv=$mv"; fi
fi

echo "== s9 done → $OUT =="
