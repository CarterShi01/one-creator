#!/usr/bin/env bash
# S9 journey — Team declaration → Agent Profile → Distribution v2 → apply/reconcile/rollback.
# 全链使用无 remote source snapshot 与临时 HOME，不改 live Team 或真实 Hand。
set -uo pipefail
SCEN=s9
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

jc_source_snapshot S9_ROOT s9-source || exit 2
ROSTER="$S9_ROOT/team/core/roster.yaml"
OUT0="$JC_SANDBOX_ROOT/release-v0"
OUT1="$JC_SANDBOX_ROOT/release-v1"
HAND_HOME="$JC_SANDBOX_ROOT/hand-home"
MARK="e2e-s9-drift-probe-$(date +%s)"

release_ver() { python3 -c "import json; print(json.load(open('$1/claude-code.manifest.json'))['version'])"; }
hand_ver() { python3 -c "import json; print(json.load(open('$HAND_HOME/.oc/installations/claude-code/user.json'))['release_digest'])" 2>/dev/null; }
build_at() { # build_at <out>
  local out="$1"
  ( cd "$S9_ROOT" && python3 distribution/profiles/ops/compile.py >/dev/null \
      && python3 distribution/package/build_release.py --target claude-code --out "$out" )
}
mutate_team() {
  python3 - "$ROSTER" "$MARK" <<'PY'
import pathlib,sys,yaml
path,mark=pathlib.Path(sys.argv[1]),sys.argv[2]
doc=yaml.safe_load(path.read_text(encoding="utf-8"))
role=doc["roles"][0]
role["description"]=(role.get("description") or "")+" ["+mark+"]"
path.write_text(yaml.safe_dump(doc,allow_unicode=True,sort_keys=False),encoding="utf-8")
PY
}
apply_at() { # apply_at <release-dir> <extract-name>
  local release="$1" extract="$JC_SANDBOX_ROOT/$2"
  mkdir -p "$extract" "$HAND_HOME/.claude/skills/one-creator"
  tar -xzf "$release/claude-code.tar.gz" -C "$extract"
  python3 "$extract/apply.py" \
    --root "$HAND_HOME/.claude/skills/one-creator" \
    --state "$HAND_HOME/.oc/installations/claude-code/user.json"
}

if want S9_MUTATE; then
  build_at "$OUT0" > "$OUT/steps/S9_MUTATE.log" 2>&1
  v0="$(release_ver "$OUT0")"
  mutate_team
  build_at "$OUT1" >> "$OUT/steps/S9_MUTATE.log" 2>&1
  v1="$(release_ver "$OUT1")"
  if [ -n "$v1" ] && [ "$v0" != "$v1" ]; then
    printf '%s\n%s\n' "$v0" "$v1" > "$OUT/steps/S9-versions.txt"
    rec S9_MUTATE pass "Team 语义变更→Agent Profile→Distribution release $v0 → $v1"
  else rec S9_MUTATE fail "release 未变(v0=$v0 v1=$v1)"; fi
fi

if want S9_DRIFT; then
  [ -f "$OUT0/claude-code.manifest.json" ] || build_at "$OUT0" > "$OUT/steps/S9_DRIFT.log" 2>&1
  grep -qF "$MARK" "$ROSTER" || mutate_team
  [ -f "$OUT1/claude-code.manifest.json" ] || build_at "$OUT1" >> "$OUT/steps/S9_DRIFT.log" 2>&1
  apply_at "$OUT0" apply-v0 >> "$OUT/steps/S9_DRIFT.log" 2>&1
  st="$(hand_ver)"; desired="$(release_ver "$OUT1")"
  if [ -n "$st" ] && [ "$st" != "$desired" ]; then rec S9_DRIFT pass "漂移可检:installed=$st desired=$desired"
  else rec S9_DRIFT fail "installed=$st desired=$desired"; fi
fi

if want S9_SYNC; then
  [ -f "$OUT1/claude-code.manifest.json" ] || {
    grep -qF "$MARK" "$ROSTER" || mutate_team
    build_at "$OUT1" > "$OUT/steps/S9_SYNC.log" 2>&1
  }
  apply_at "$OUT1" apply-v1 >> "$OUT/steps/S9_SYNC.log" 2>&1
  st="$(hand_ver)"; desired="$(release_ver "$OUT1")"
  if [ "$st" = "$desired" ]; then rec S9_SYNC pass "apply 后 installed=$st == desired"
  else rec S9_SYNC fail "apply 后仍漂移:installed=$st desired=$desired"; fi
fi

if want S9_REVERT; then
  [ -f "$OUT0/claude-code.manifest.json" ] || build_at "$OUT0" > "$OUT/steps/S9_REVERT.log" 2>&1
  apply_at "$OUT0" apply-revert >> "$OUT/steps/S9_REVERT.log" 2>&1
  st="$(hand_ver)"; baseline="$(release_ver "$OUT0")"
  remotes="$(git -C "$S9_ROOT" remote | wc -l | tr -d ' ')"
  if [ "$st" = "$baseline" ] && [ "$remotes" = 0 ]; then
    rec S9_REVERT pass "回退 release 后收敛到 $baseline；source snapshot 无 remote"
  else rec S9_REVERT fail "installed=$st baseline=$baseline remotes=$remotes"; fi
fi

echo "== s9 done → $OUT =="
