#!/usr/bin/env bash
# Independent host watchdog for the current learning-observability loop.
# It deliberately runs outside Hermes: a dead Provider clock must not silence
# the monitor that reports the failure.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
mapfile -t HEALTH_PATHS < <(python3 "$REPO/storage/storage-ops/health_paths.py")
if [ "${#HEALTH_PATHS[@]}" -ne 3 ]; then
  echo "$(date -Is) learning-heartbeat ERROR: Storage 地址解析失败"
  exit 1
fi
BACKUP_DIR="${HEALTH_PATHS[0]}"
SWEEP_STATE="${HEALTH_PATHS[1]}"
REPORT_STATE="${HEALTH_PATHS[2]}"
NOW=$(date +%s)
BACKUP_MAX="${OC_HB_BACKUP_MAX_S:-10800}"
SWEEP_MAX="${OC_HB_SWEEP_MAX_S:-172800}"       # daily sweep, allow one missed run
REPORT_MAX="${OC_HB_REPORT_MAX_S:-691200}"      # weekly report, allow one day
ALERTS=()

if git -C "$BACKUP_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  LAST_COMMIT=$(git -C "$BACKUP_DIR" log -1 --format=%ct 2>/dev/null || echo "")
  if [ -n "$LAST_COMMIT" ] && [ $((NOW - LAST_COMMIT)) -gt "$BACKUP_MAX" ]; then
    ALERTS+=("Storage 备份 commit $(( (NOW - LAST_COMMIT) / 3600 ))h 没动")
  fi
fi

state_age() {
  python3 - "$1" "$NOW" <<'PY'
import json, os, sys
path, now = sys.argv[1], int(sys.argv[2])
if not os.path.isfile(path):
    print(-1)
else:
    try:
        value = json.load(open(path, encoding="utf-8"))
        if os.path.basename(path) == "learning-report-state.json" and value.get("ok") is not True:
            print(-2)
            raise SystemExit
        print(max(0, now - int(float(value.get("at") or 0))))
    except Exception:
        print(-1)
PY
}

SWEEP_AGE=$(state_age "$SWEEP_STATE")
if [ "$SWEEP_AGE" -lt 0 ]; then
  ALERTS+=("usage sweep 从未成功")
elif [ "$SWEEP_AGE" -gt "$SWEEP_MAX" ]; then
  ALERTS+=("usage sweep 已陈旧 $((SWEEP_AGE / 3600))h")
fi

REPORT_AGE=$(state_age "$REPORT_STATE")
if [ "$REPORT_AGE" -eq -2 ]; then
  ALERTS+=("学习治理周报最近一次投递失败")
elif [ "$REPORT_AGE" -lt 0 ]; then
  ALERTS+=("学习治理周报从未成功")
elif [ "$REPORT_AGE" -gt "$REPORT_MAX" ]; then
  ALERTS+=("学习治理周报已陈旧 $((REPORT_AGE / 86400))d")
fi

if [ ${#ALERTS[@]} -eq 0 ]; then
  echo "$(date -Is) learning-heartbeat OK"
  exit 0
fi

MSG="🫀 学习可观测性告警($(date +%F)):"$'\n'"$(printf '%s\n' "${ALERTS[@]}")"
echo "$(date -Is) $MSG"
if [ "${OC_HB_DRY:-0}" != "1" ]; then
  PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m oc_app.hosts.cli.lark_notification send "$MSG" \
    || echo "(lark 通知失败,仅本地日志)"
fi
exit 1
