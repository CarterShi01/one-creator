#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S4 journey — 学习闭环下半场:deposit → reflect(dry-run,不碰生产学习数据)→ 候选路径检查
# → ack promote(隔离 team-dir)→ 传播机制验证。生产 reflect cron 不动;全程零生产写入。
set -uo pipefail
SCEN=s4
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SRC="$SOURCE_REPO/brain-mcp/offline/sourcing"
REFLUX_DIR="$JC_SANDBOX_ROOT/reflux"
HERMES_FIXTURE="$JC_SANDBOX_ROOT/hermes"
mkdir -p "$REFLUX_DIR" "$HERMES_FIXTURE"
printf '%s\n' '- (2026-08-15 00:00) [oc-e2e-demo][dev] S4 isolated reflect probe' > "$REFLUX_DIR/pending.md"

# ── S4_PENDING:隔离输入代表 deposit→pending 的既有契约────────────────────
if want S4_PENDING; then
  P="$REFLUX_DIR/pending.md"
  n="$(grep -c '^' "$P" 2>/dev/null || echo 0)"
  if [ "${n:-0}" -ge 1 ]; then rec S4_PENDING pass "隔离 pending.md 有 $n 行，未读取 Provider Home/生产账本"
  else rec S4_PENDING fail "隔离 pending fixture 缺失"; fi
fi

# ── S4_REFLECT_DRY:周 reflect 干跑(--dry-run:分组/计划,不起 hermes 不 rotate)──
if want S4_REFLECT_DRY; then
  out="$(cd "$SOURCE_REPO" && OC_REFLUX_DIR="$REFLUX_DIR" HERMES_HOME="$HERMES_FIXTURE" \
      python3 "$SRC/oc-reflux-reflect.py" --dry-run 2>&1)"
  printf '%s\n' "$out" > "$OUT/steps/S4_REFLECT_DRY.log"
  if grep -qi "role\|分组\|plan\|dry" "$OUT/steps/S4_REFLECT_DRY.log" && ! grep -qi "error\|traceback" "$OUT/steps/S4_REFLECT_DRY.log"; then
    rec S4_REFLECT_DRY pass "reflect 干跑成功:$(head -1 "$OUT/steps/S4_REFLECT_DRY.log" | head -c 120)"
  else rec S4_REFLECT_DRY fail "reflect 干跑报错,见 log"; fi
fi

# ── S4_PROMOTE_ISOLATED:候选→资源中心 搬运链(--team-dir 隔离沙箱,全真代码)──
if want S4_PROMOTE_ISOLATED; then
  jc_source_snapshot S4_ROOT s4-source || exit 2
  T="$S4_ROOT/team"; DRAFT="$JC_SANDBOX_ROOT/s4-proof.md"
  printf -- '---\nname: s4-proof\ndescription: t\n---\n\n周报里蒸馏出的技能正文\n' > "$DRAFT"
  noack="$(python3 "$SRC/learn-skill.py" --name s4-proof --content-file "$DRAFT" --division engineering --from candidate --team-dir "$T" 2>&1)"
  witack="$(OC_USAGE_LEDGER="$JC_SANDBOX_ROOT/usage.jsonl" python3 "$SRC/learn-skill.py" --name s4-proof --content-file "$DRAFT" --division engineering --from candidate --team-dir "$T" --ack s4-proof 2>&1)"
  if grep -q "缺 per-item 确认" <<<"$noack" && [ -f "$T/core/skills/s4-proof.md" ] && \
     grep -q "skill_promoted" "$JC_SANDBOX_ROOT/usage.jsonl" 2>/dev/null; then
    rec S4_PROMOTE_ISOLATED pass "候选搬运链全真:无 ack 拒 → ack 落盘 → 漏斗事件入账(隔离沙箱)"
  else rec S4_PROMOTE_ISOLATED fail "noack=$(head -c 80 <<<"$noack") file=$([ -f "$T/core/skills/s4-proof.md" ] && echo y || echo n)"; fi
fi

# ── S4_PROPAGATE:AgentProfile Release 中 skill requirement/content 引用闭合──
if want S4_PROPAGATE; then
  out="$(cd "$SOURCE_REPO" && python3 - <<'PY'
import json
c=json.load(open("distribution/.gen/profiles/catalog.json",encoding="utf-8"))
contents={x["ref"] for x in c["contents"]}; missing=[]; count=0
for p in c["profiles"]:
  for r in p["requirements"]["skills"]:
    if r.get("content_ref"):
      count+=1
      if r["content_ref"] not in contents: missing.append((p["ref"],r["ref"]))
print("OK count=%d"%count if count and not missing else "FAIL "+repr(missing[:5]))
PY
)"
  if grep -q '^OK' <<<"$out"; then rec S4_PROPAGATE pass "skill requirement → release content 全闭合($out)"
  else rec S4_PROPAGATE fail "$out"; fi
fi

echo "== s4 done → $OUT =="
echo "  注:'新会话行为差异'的全保真验证需真 promote 进生产资源中心(S1 已单点验证 ack 链;生产级留待真实学习积累自然发生)"
