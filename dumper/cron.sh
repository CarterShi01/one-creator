#!/usr/bin/env bash
# dumper/cron.sh — bus 双向同步的 10 分钟作业(ADR 0062/0063 的 M1a + M1b)。
#
# 装在**脑宿主**上(只有那台机够得着 hermes-home / kanban.db / 各容器)。
# 公网机不跑这个:它只有 api / team-service,且只经 bus 读写。
#
#   crontab -e
#   */10 * * * * /path/to/one-creator/dumper/cron.sh >> /tmp/oc-bus-sync.log 2>&1
#
# 次序是有讲究的:**先 apply 再 dump**。
#   apply 把公网回流的意图落进真相源 → 紧接着的 dump 才能在同一轮里把 applied_intents
#   带上快照。反过来的话,ack 要多等一整轮(10 分钟)才回到面板。
#
# 单实例保护:上一轮没跑完就跳过,不叠加(git 覆盖式推送经不起并发 amend)。

set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUS="${OC_BUS_DIR:-$(dirname "$REPO")/oc-cockpit-bus}"
LOCK="/tmp/oc-bus-sync.lock"
PY="${PYTHON:-python3}"

exec 9>"$LOCK"
if ! flock -n 9; then
  echo "[$(date -Is)] 上一轮仍在跑,跳过本轮"
  exit 0
fi

echo "[$(date -Is)] bus sync 开始 repo=$REPO bus=$BUS"

# ── 1. 意图流:公网 → 私域(先做,让 ack 能赶上本轮 dump)────────────────────
"$PY" "$REPO/dumper/apply.py" --bus "$BUS"
rc_apply=$?

# ── 2. 状态流:私域 → 公网(含上一步的 applied_intents 回写)──────────────
"$PY" "$REPO/dumper/dump.py" --bus "$BUS"
rc_dump=$?

# ── 3. team 资源 bundle + 准入清单(按 manifest.version 判变,不变则不推)──
#      即使没有 bundle 变化,准入清单也会被推 —— 撤销 key 不能被 bundle 判变绑架。
"$PY" "$REPO/dumper/dump_bundle.py" --bus "$BUS"
rc_bundle=$?

echo "[$(date -Is)] 完成 apply=$rc_apply dump=$rc_dump bundle=$rc_bundle"

# dump 失败是硬失败(面板会直接停在陈数据上);其余两个失败只记录不致命。
exit "$rc_dump"
