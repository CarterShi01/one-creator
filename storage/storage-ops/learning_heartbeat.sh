#!/usr/bin/env bash
# Independent host watchdog for the current learning-observability loop.
# It deliberately runs outside Hermes: a dead Provider clock must not silence
# the monitor that reports the failure.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
mapfile -t HEALTH_PATHS < <(python3 "$REPO/storage/storage-ops/health_paths.py")
if [ "${#HEALTH_PATHS[@]}" -ne 2 ]; then
  echo "$(date -Is) learning-heartbeat ERROR: Storage 地址解析失败"
  exit 1
fi
BACKUP_DIR="${HEALTH_PATHS[0]}"
SWEEP_AT="${HEALTH_PATHS[1]}"
NOW=$(date +%s)
BACKUP_MAX="${OC_HB_BACKUP_MAX_S:-10800}"
SWEEP_MAX="${OC_HB_SWEEP_MAX_S:-172800}"       # daily sweep, allow one missed run
ALERTS=()

if git -C "$BACKUP_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  LAST_COMMIT=$(git -C "$BACKUP_DIR" log -1 --format=%ct 2>/dev/null || echo "")
  if [ -n "$LAST_COMMIT" ] && [ $((NOW - LAST_COMMIT)) -gt "$BACKUP_MAX" ]; then
    ALERTS+=("Storage 备份 commit $(( (NOW - LAST_COMMIT) / 3600 ))h 没动")
  fi
fi

SWEEP_AGE=-1
if [[ "$SWEEP_AT" =~ ^[0-9]+$ ]] && [ "$SWEEP_AT" -gt 0 ]; then
  SWEEP_AGE=$((NOW - SWEEP_AT))
fi
if [ "$SWEEP_AGE" -lt 0 ]; then
  ALERTS+=("usage sweep 从未成功")
elif [ "$SWEEP_AGE" -gt "$SWEEP_MAX" ]; then
  ALERTS+=("usage sweep 已陈旧 $((SWEEP_AGE / 3600))h")
fi

if [ ${#ALERTS[@]} -eq 0 ]; then
  echo "$(date -Is) learning-heartbeat OK"
  if [ "${OC_HB_DRY:-0}" != "1" ]; then
    PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" \
      python3 -m oc_app.hosts.cli.founder_signal_conditions learning --healthy
  fi
  exit 0
fi

MSG="🫀 学习可观测性告警($(date +%F)):"$'\n'"$(printf '%s\n' "${ALERTS[@]}")"
echo "$(date -Is) $MSG"
if [ "${OC_HB_DRY:-0}" != "1" ]; then
  PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m oc_app.hosts.cli.founder_signal_conditions learning --stale
fi
exit 1
