#!/usr/bin/env bash
# runner/r10-cron-migration.sh — 判据出处:cron-runner-placement.md §5.2/§7。
# 静态核对 cron 不再内联 Agent；在线重复投同一 ISO 周期，证明 Brain producer 幂等。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r10
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

WORKFLOW_NAMES=(github-trending-weekly oc-self-evolution-weekly team-builder-checkup-weekly
                notebook-gardener-weekly notebook-synthesizer-weekly)
ALL_PRODUCERS=("${WORKFLOW_NAMES[@]}" oc-reflux-reflect)

echo "▶ R10a —— 仓库内六条 weekly cron 都只是固定模板薄触发器"
STATIC_OK=1
for name in "${WORKFLOW_NAMES[@]}"; do
  file="$REPO_DIR/workflows/scripts/$name.sh"
  if ! test -f "$file" \
     || ! grep -q 'workflow_trigger.py' "$file" \
     || ! grep -q '%G-W%V' "$file" \
     || grep -qE 'claude[[:space:]]+-p|codex[[:space:]]+exec|hermes[[:space:]]+chat' "$file"; then
    STATIC_OK=0
  fi
done
REFLUX_WRAPPER="$REPO_DIR/workflows/scripts/oc-reflux-reflect.py"
if ! test -f "$REFLUX_WRAPPER" \
   || ! grep -q 'work_reflux_start' "$REFLUX_WRAPPER" \
   || ! grep -q 'isocalendar' "$REFLUX_WRAPPER" \
   || grep -qE 'claude[[:space:]]+-p|codex[[:space:]]+exec|hermes[[:space:]]+chat' "$REFLUX_WRAPPER"; then
  STATIC_OK=0
fi
a "六条 wrapper = 固定 Brain producer + 稳定 ISO week；没有直接 spawn Agent" \
  bash -c "[ '$STATIC_OK' = 1 ]"

echo "▶ R10b —— Provider Home 运行态已移除旧 watcher/backup/Profile 私有调度线"
HERMES_HOME="${OC_E2E_HERMES_HOME:-${OC_STORAGE_ROOT:-$HOME/.local/share/one-creator/storage}/providers/hermes/home}"
JOBS="$HERMES_HOME/cron/jobs.json"
GARDENER="$HERMES_HOME/profiles/notebook-gardener/cron/jobs.json"
SYNTH="$HERMES_HOME/profiles/notebook-synthesizer/cron/jobs.json"
python3 - "$JOBS" "$GARDENER" "$SYNTH" "${ALL_PRODUCERS[@]}" >"$OUT/r10_cron_state.json" <<'PY'
import json, os, sys
jobs_path, gardener_path, synth_path, *wanted = sys.argv[1:]
def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            value = json.load(fh)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None
root, gardener, synth = load(jobs_path), load(gardener_path), load(synth_path)
rows = list((root or {}).get("jobs") or [])
by_name = {str(row.get("name") or ""): row for row in rows}
workflow_ok = all(
    name in by_name
    and by_name[name].get("enabled") is True
    and by_name[name].get("no_agent") is True
    and not str(by_name[name].get("prompt") or "").strip()
    for name in wanted)
retired = {"wf-resume-watch", "hermes-home-backup"}
retired_absent = not (retired & set(by_name))
profiles_empty = all(doc is not None and not list(doc.get("jobs") or [])
                     for doc in (gardener, synth))
reflux = by_name.get("oc-reflux-reflect") or {}
reflux_active = (reflux.get("enabled") is True and reflux.get("no_agent") is True
                 and not str(reflux.get("prompt") or "").strip())
out = {"ok": bool(root) and workflow_ok and retired_absent and profiles_empty and reflux_active,
       "root_present": root is not None, "workflow_ok": workflow_ok,
       "retired_absent": retired_absent, "profiles_empty": profiles_empty,
       "reflux_active_producer": reflux_active,
       "active": sorted(name for name,row in by_name.items() if row.get("enabled") is True),
       "paused": sorted(name for name,row in by_name.items() if row.get("enabled") is False)}
print(json.dumps(out, ensure_ascii=False, indent=2))
PY
RUNTIME_OK="$(python3 -c "import json;print(1 if json.load(open('$OUT/r10_cron_state.json')).get('ok') else 0)" 2>/dev/null)"
a "运行态六条 producer active/no-agent/空 prompt；退役项消失；Profile 清零；reflux 已恢复为 producer" \
  bash -c "[ '$RUNTIME_OK' = 1 ]"

echo "▶ R10c —— 同一周期经 Brain producer 连续触发两次，只得到一个 WorkItem/root graph"
RUN_ID="notebook-gardener-weekly:$(date -u +%G-W%V)"
ARGS="$(python3 -c "import json,sys;print(json.dumps({'name':'notebook-gardener-weekly','run_id':sys.argv[1],'inputs':{}}))" "$RUN_ID")"
mcp_orch work_workflow_start "$ARGS" >"$OUT/r10_call1.json"
mcp_orch work_workflow_start "$ARGS" >"$OUT/r10_call2.json"
python3 - "$OUT/r10_call1.json" "$OUT/r10_call2.json" >"$OUT/r10_idempotency.json" <<'PY'
import json, sys
a, b = (json.load(open(path, encoding="utf-8")) for path in sys.argv[1:])
def wid(doc):
    item = doc.get("workitem") or doc.get("entry") or {}
    return str(item.get("id") or doc.get("workitem_id") or "")
one, two = wid(a), wid(b)
print(json.dumps({"ok": bool(one) and one == two and b.get("deduped") is True,
                  "workitem_id": one, "same": one == two,
                  "second_deduped": b.get("deduped") is True}, ensure_ascii=False, indent=2))
PY
IDEMPOTENT_OK="$(python3 -c "import json;print(1 if json.load(open('$OUT/r10_idempotency.json')).get('ok') else 0)" 2>/dev/null)"
a "相同 run_id 两次返回同一 WorkItem，第二次 deduped=true" \
  bash -c "[ '$IDEMPOTENT_OK' = 1 ]"

WID="$(python3 -c "import json;print(json.load(open('$OUT/r10_idempotency.json')).get('workitem_id',''))" 2>/dev/null)"
mcp_orch workitem_get "$(python3 -c "import json,sys;print(json.dumps({'workitem_ref':'workitem://notebook-manager/'+sys.argv[1]}))" "$WID")" \
  >"$OUT/r10_workitem.json"
POLICY_OK="$(python3 -c "import json;d=json.load(open('$OUT/r10_workitem.json'));w=d.get('workitem') or {};print(1 if w.get('autonomy')=='mode-a' and (w.get('execution_policy') or {}).get('workflow_ref') else 0)" 2>/dev/null)"
a "产物是 mode-a 且带 workflow_ref 的可审计 WorkItem" bash -c "[ '$POLICY_OK' = 1 ]"

echo "▶ R10d —— reflux producer 空队列是健康 no-op，不会凭空启动 Agent/WorkItem"
REFLUX_RUN_ID="oc-reflux-reflect-weekly:$(date -u +%G-W%V)"
mcp_orch work_reflux_start "$(python3 -c "import json,sys;print(json.dumps({'run_id':sys.argv[1]}))" "$REFLUX_RUN_ID")" \
  >"$OUT/r10_reflux_noop.json"
REFLUX_OK="$(python3 -c "import json;d=json.load(open('$OUT/r10_reflux_noop.json'));print(1 if d.get('ok') and (d.get('skipped')=='no-pending-reflections' or isinstance(d.get('instances'),list)) else 0)" 2>/dev/null)"
a "reflux trigger 返回受控 producer receipt（空队列 no-op 或本周期实例清单）" \
  bash -c "[ '$REFLUX_OK' = 1 ]"

rec R10 "$([ "$FAILED" -eq 0 ] && echo pass || echo fail)" \
  "static=$STATIC_OK runtime=$RUNTIME_OK idempotent=$IDEMPOTENT_OK policy=$POLICY_OK reflux=$REFLUX_OK run_id=$RUN_ID wid=$WID"
printf '\n== R10 cron 迁移: %s ==\n' "$([ "$FAILED" -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
