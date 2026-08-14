#!/usr/bin/env bash
# runner/r10-cron-migration.sh — Workflow 退役后的定时生产者边界。
# 旧模板链必须 fail closed；只允许 reflux 过渡链继续调用 Brain producer。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r10
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RETIRED_NAMES=(github-trending-weekly oc-self-evolution-weekly team-builder-checkup-weekly
               notebook-gardener-weekly notebook-synthesizer-weekly)

echo "▶ R10a —— Workflow 一等目录已退役，只保留 reflux 内部过渡实现"
REFLUX_WRAPPER="$REPO_DIR/tools/script/oc-reflux-reflect.py"
STATIC_OK=0
if test -z "$(git -C "$REPO_DIR" ls-files 'workflows/**')" \
   && test -f "$REPO_DIR/tools/script/workflow.py" \
   && test -f "$REPO_DIR/tools/script/oc-reflux-reflect-weekly.yaml" \
   && test -f "$REPO_DIR/tools/script/workflow_trigger.py" \
   && test -f "$REFLUX_WRAPPER" \
   && grep -q 'work_reflux_start' "$REFLUX_WRAPPER" \
   && grep -q 'isocalendar' "$REFLUX_WRAPPER" \
   && ! grep -qE 'claude[[:space:]]+-p|codex[[:space:]]+exec|hermes[[:space:]]+chat' "$REFLUX_WRAPPER"; then
  STATIC_OK=1
fi
a "顶层 workflows 无 tracked 文件；reflux 过渡链在 tools/script 且不直接 spawn Agent" \
  bash -c "[ '$STATIC_OK' = 1 ]"

echo "▶ R10b —— 已退役的五条 cron 均暂停；reflux 仍是唯一 Workflow 过渡 producer"
HERMES_HOME="${OC_E2E_HERMES_HOME:-${OC_STORAGE_ROOT:-$HOME/.local/share/one-creator/storage}/providers/hermes/home}"
JOBS="$HERMES_HOME/cron/jobs.json"
GARDENER="$HERMES_HOME/profiles/notebook-gardener/cron/jobs.json"
SYNTH="$HERMES_HOME/profiles/notebook-synthesizer/cron/jobs.json"
python3 - "$JOBS" "$GARDENER" "$SYNTH" "${ALL_PRODUCERS[@]}" >"$OUT/r10_cron_state.json" <<'PY'
import json, os, sys
jobs_path, gardener_path, synth_path, *retired = sys.argv[1:]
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
retired_inactive = all(name not in by_name or by_name[name].get("enabled") is False
                       for name in retired)
obsolete = {"wf-resume-watch", "hermes-home-backup"}
obsolete_absent = not (obsolete & set(by_name))
profiles_empty = all(doc is not None and not list(doc.get("jobs") or [])
                     for doc in (gardener, synth))
reflux = by_name.get("oc-reflux-reflect") or {}
reflux_active = (reflux.get("enabled") is True and reflux.get("no_agent") is True
                 and not str(reflux.get("prompt") or "").strip())
out = {"ok": bool(root) and retired_inactive and obsolete_absent and profiles_empty and reflux_active,
       "root_present": root is not None, "retired_inactive": retired_inactive,
       "obsolete_absent": obsolete_absent, "profiles_empty": profiles_empty,
       "reflux_active_producer": reflux_active,
       "active": sorted(name for name,row in by_name.items() if row.get("enabled") is True),
       "paused": sorted(name for name,row in by_name.items() if row.get("enabled") is False)}
print(json.dumps(out, ensure_ascii=False, indent=2))
PY
RUNTIME_OK="$(python3 -c "import json;print(1 if json.load(open('$OUT/r10_cron_state.json')).get('ok') else 0)" 2>/dev/null)"
a "运行态五条旧 Workflow cron 已暂停；旧 watcher/backup 消失；Profile 清零；reflux 保持 active" \
  bash -c "[ '$RUNTIME_OK' = 1 ]"

echo "▶ R10c —— 已退役模板即使重复触发也稳定 fail closed，不创建 WorkItem"
RUN_ID="notebook-gardener-weekly:$(date -u +%G-W%V)"
ARGS="$(python3 -c "import json,sys;print(json.dumps({'name':'notebook-gardener-weekly','run_id':sys.argv[1],'inputs':{}}))" "$RUN_ID")"
mcp_orch work_workflow_start "$ARGS" >"$OUT/r10_call1.json"
mcp_orch work_workflow_start "$ARGS" >"$OUT/r10_call2.json"
python3 - "$OUT/r10_call1.json" "$OUT/r10_call2.json" >"$OUT/r10_retired.json" <<'PY'
import json, sys
a, b = (json.load(open(path, encoding="utf-8")) for path in sys.argv[1:])
def rejected(doc):
    return doc.get("ok") is False and doc.get("error") == "unknown-workflow"
print(json.dumps({"ok": rejected(a) and rejected(b),
                  "first": a.get("error"), "second": b.get("error")},
                 ensure_ascii=False, indent=2))
PY
RETIRED_OK="$(python3 -c "import json;print(1 if json.load(open('$OUT/r10_retired.json')).get('ok') else 0)" 2>/dev/null)"
a "相同旧模板触发两次都返回 unknown-workflow" bash -c "[ '$RETIRED_OK' = 1 ]"

echo "▶ R10d —— reflux producer 空队列是健康 no-op，不会凭空启动 Agent/WorkItem"
REFLUX_RUN_ID="oc-reflux-reflect-weekly:$(date -u +%G-W%V)"
mcp_orch work_reflux_start "$(python3 -c "import json,sys;print(json.dumps({'run_id':sys.argv[1]}))" "$REFLUX_RUN_ID")" \
  >"$OUT/r10_reflux_noop.json"
REFLUX_OK="$(python3 -c "import json;d=json.load(open('$OUT/r10_reflux_noop.json'));print(1 if d.get('ok') and (d.get('skipped')=='no-pending-reflections' or isinstance(d.get('instances'),list)) else 0)" 2>/dev/null)"
a "reflux trigger 返回受控 producer receipt（空队列 no-op 或本周期实例清单）" \
  bash -c "[ '$REFLUX_OK' = 1 ]"

rec R10 "$([ "$FAILED" -eq 0 ] && echo pass || echo fail)" \
  "static=$STATIC_OK runtime=$RUNTIME_OK retired_rejected=$RETIRED_OK reflux=$REFLUX_OK run_id=$RUN_ID"
printf '\n== R10 Workflow 退役后的 cron 边界: %s ==\n' "$([ "$FAILED" -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
