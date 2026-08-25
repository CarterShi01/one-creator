#!/usr/bin/env bash
# learning-heartbeat.sh — 学习环独立心跳(ADR 0056;零 LLM)。
#
# ★为什么在宿主 crontab 而不是 Hermes cron:看门狗不能和被看的狗共用调度器 ——
#   2026-06-23 原生 cron 调度器停摆 10 天(备份/reflect 全静默断供)就是本脚本存在的理由。
#   这是全设计里唯一在 Hermes/OC 调度体系之外的件,刻意为之。
#
# 三个年龄检查(超限 → 飞书告警,经 OC App Lark outbound adapter,零 token):
#   ① Storage Git authority 最新备份 commit > 3h → 备份调度疑似停摆(backup cron 每 2h 一跳)
#      ⚠️ 这个阈值与备份 cron 的周期**耦合**:备份改周期,这里必须跟着改,否则每天误报。
#      2026-08-06 备份从 */10min 改成 0 */2h(创始人:太频繁),阈值随之 1h → 3h。
#      3h = 一个完整周期 + 1h 余量;心跳自己每天 09:30 只跑一次,正常最坏年龄略小于 2h。
#   ② reflux pending 最老条目 > 8d        → 每周 reflect 断供(周日跑,8 天=错过一轮)
#   ③ 账本最新 reflect_run 事件 > 8d      → 同上双保险(含"从未跑过")
#
# 宿主 crontab 注册(创始人已 opt-in,2026-07-02):
#   30 9 * * * /home/claude-user/workspace/one-creator/storage/storage-ops/learning_heartbeat.sh >> /tmp/learning-heartbeat.log 2>&1
#
# 地址统一由 Storage health-path adapter 解析；阈值仍可用 OC_HB_* 覆盖。
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$(dirname "$HERE")")"
mapfile -t STORAGE_PATHS < <(python3 "$REPO/storage/storage-ops/health_paths.py")
if [ "${#STORAGE_PATHS[@]}" -ne 3 ]; then
  echo "$(date -Is) learning-heartbeat ERROR: Storage 地址解析失败"
  exit 1
fi
BACKUP_DIR="${STORAGE_PATHS[0]}"
LEDGER="${STORAGE_PATHS[1]}"
PENDING="${STORAGE_PATHS[2]}"
NOW=$(date +%s)
BACKUP_MAX="${OC_HB_BACKUP_MAX_S:-10800}"   # 3h,跟备份 cron 的 2h 周期走(见顶部 ①)
WEEK8="${OC_HB_PENDING_MAX_S:-691200}"   # 8d
REFLECT_MAX="${OC_HB_REFLECT_MAX_S:-691200}"
ALERTS=()

# ① 备份 commit 年龄(尚未初始化 Git 的 pre-cutover 环境跳过)
if git -C "$BACKUP_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  LAST_COMMIT=$(git -C "$BACKUP_DIR" log -1 --format=%ct 2>/dev/null || echo "")
  if [ -n "$LAST_COMMIT" ] && [ $((NOW - LAST_COMMIT)) -gt "$BACKUP_MAX" ]; then
    ALERTS+=("① Storage 备份 commit $(( (NOW - LAST_COMMIT) / 3600 ))h 没动(阈 $((BACKUP_MAX/3600))h)→ 备份调度疑似停摆")
  fi
fi

# ② pending 最老条目年龄(队列空/文件不存在 = 健康)
if [ -f "$PENDING" ]; then
  STAMP=$(grep -oEm1 '\([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}\)' "$PENDING" | tr -d '()' || true)
  if [ -n "$STAMP" ]; then
    OLDEST=$(date -d "$STAMP" +%s 2>/dev/null || echo "")
    if [ -n "$OLDEST" ] && [ $((NOW - OLDEST)) -gt "$WEEK8" ]; then
      ALERTS+=("② reflux pending 最老条目 $(( (NOW - OLDEST) / 86400 ))d(阈 8d)→ 每周 reflect 断供")
    fi
  fi
fi

# ③ 账本最新 reflect_run 年龄(账本存在但从无 reflect_run = 也告警;账本不存在 = 未部署,跳过)
if [ -f "$LEDGER" ]; then
  LAST_REFLECT=$(grep '"kind": "reflect_run"' "$LEDGER" | tail -1 | grep -oE '"ts": [0-9]+' | grep -oE '[0-9]+' || true)
  if [ -z "$LAST_REFLECT" ]; then
    ALERTS+=("③ 账本从无 reflect_run 事件 → 每周 reflect 从未跑成")
  elif [ $((NOW - LAST_REFLECT)) -gt "$REFLECT_MAX" ]; then
    ALERTS+=("③ 账本最新 reflect_run $(( (NOW - LAST_REFLECT) / 86400 ))d 前(阈 8d)→ 每周 reflect 断供")
  fi
fi

if [ ${#ALERTS[@]} -eq 0 ]; then
  echo "$(date -Is) learning-heartbeat OK"
  exit 0
fi

MSG="🫀 学习环心跳告警($(date +%F)):"$'\n'"$(printf '%s\n' "${ALERTS[@]}")"
echo "$(date -Is) $MSG"
if [ "${OC_HB_DRY:-0}" = "1" ]; then
  echo "(OC_HB_DRY=1 干跑:不发飞书)"
else
  PYTHONPATH="$REPO${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m oc_app.hosts.cli.lark_notification send "$MSG" \
    || echo "(lark 通知失败,仅本地日志)"
fi
exit 1
