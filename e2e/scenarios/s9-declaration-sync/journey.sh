#!/usr/bin/env bash
# S9 journey — declaration → bundle → isolated hand apply → reconcile。
# 全链使用无 remote source clone 与临时 HOME，不再改 live roster 或远程 L2。
set -uo pipefail
SCEN=s9
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

jc_source_snapshot S9_ROOT s9-source || exit 2
ROSTER="$S9_ROOT/team/core/roster.yaml"
OUT0="$JC_SANDBOX_ROOT/bundle-v0"
OUT1="$JC_SANDBOX_ROOT/bundle-v1"
HAND_HOME="$JC_SANDBOX_ROOT/hand-home"
MARK="# e2e-s9-drift-probe $(date +%s)"

bundle_ver() { python3 -c "import json; print(json.load(open('$1/cc.manifest.json'))['version'])"; }
hand_ver() { python3 -c "import json; d=json.load(open('$HAND_HOME/.claude/oc/harness-version')); print(d.get('version') or d.get('sha',''))" 2>/dev/null; }
build_at() { ( cd "$S9_ROOT" && python3 distribution/bundle/build_bundle.py --hand cc --out "$1" ); }
apply_at() { # apply_at <bundle-dir> <extract-name>
  local bundle="$1" extract="$JC_SANDBOX_ROOT/$2"
  mkdir -p "$extract" "$HAND_HOME"
  tar -xzf "$bundle/cc.tar.gz" -C "$extract"
  HOME="$HAND_HOME" OC_CC_HOME="$HAND_HOME/.claude" OC_RUNNER_HOME="$HAND_HOME/.oc" \
    bash "$extract/apply.sh"
}

# ── S9_MUTATE:同一 compiler 对声明 diff 必须产生新内容地址版本 ─────────────
if want S9_MUTATE; then
  build_at "$OUT0" > "$OUT/steps/S9_MUTATE.log" 2>&1
  v0="$(bundle_ver "$OUT0")"
  printf '%s\n' "$MARK" >> "$ROSTER"
  build_at "$OUT1" >> "$OUT/steps/S9_MUTATE.log" 2>&1
  v1="$(bundle_ver "$OUT1")"
  if [ -n "$v1" ] && [ "$v0" != "$v1" ]; then
    printf '%s\n%s\n' "$v0" "$v1" > "$OUT/steps/S9-versions.txt"
    rec S9_MUTATE pass "声明变更→bundle 内容版本 $v0 → $v1"
  else rec S9_MUTATE fail "版本未变(v0=$v0 v1=$v1)"; fi
fi

# ── S9_DRIFT:已装基线与新 desired manifest 不同 ───────────────────────────
if want S9_DRIFT; then
  [ -f "$OUT0/cc.manifest.json" ] || build_at "$OUT0" > "$OUT/steps/S9_DRIFT.log" 2>&1
  if ! grep -qF "$MARK" "$ROSTER"; then printf '%s\n' "$MARK" >> "$ROSTER"; fi
  [ -f "$OUT1/cc.manifest.json" ] || build_at "$OUT1" >> "$OUT/steps/S9_DRIFT.log" 2>&1
  apply_at "$OUT0" apply-v0 >> "$OUT/steps/S9_DRIFT.log" 2>&1
  st="$(hand_ver)"; desired="$(bundle_ver "$OUT1")"
  if [ -n "$st" ] && [ "$st" != "$desired" ]; then rec S9_DRIFT pass "漂移可检:installed=$st desired=$desired"
  else rec S9_DRIFT fail "st=$st desired=$desired"; fi
fi

# ── S9_SYNC:apply desired bundle 后版本戳收敛 ──────────────────────────────
if want S9_SYNC; then
  [ -f "$OUT1/cc.manifest.json" ] || {
    grep -qF "$MARK" "$ROSTER" || printf '%s\n' "$MARK" >> "$ROSTER"
    build_at "$OUT1" > "$OUT/steps/S9_SYNC.log" 2>&1
  }
  apply_at "$OUT1" apply-v1 >> "$OUT/steps/S9_SYNC.log" 2>&1
  st="$(hand_ver)"; desired="$(bundle_ver "$OUT1")"
  if [ "$st" = "$desired" ]; then rec S9_SYNC pass "apply 后 installed=$st == desired"
  else rec S9_SYNC fail "apply 后仍漂移:st=$st desired=$desired"; fi
fi

# ── S9_REVERT:重新应用基线产物，证明声明回退同样可收敛 ───────────────────
if want S9_REVERT; then
  [ -f "$OUT0/cc.manifest.json" ] || build_at "$OUT0" > "$OUT/steps/S9_REVERT.log" 2>&1
  apply_at "$OUT0" apply-revert >> "$OUT/steps/S9_REVERT.log" 2>&1
  st="$(hand_ver)"; baseline="$(bundle_ver "$OUT0")"
  remotes="$(git -C "$S9_ROOT" remote | wc -l | tr -d ' ')"
  if [ "$st" = "$baseline" ] && [ "$remotes" = 0 ]; then
    rec S9_REVERT pass "回退 bundle 后重新收敛到 $baseline；source clone 无 remote"
  else rec S9_REVERT fail "st=$st baseline=$baseline remotes=$remotes"; fi
fi

echo "== s9 done → $OUT =="
