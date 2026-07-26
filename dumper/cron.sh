#!/usr/bin/env bash
# dumper/cron.sh — bus 双向同步的 10 分钟作业(ADR 0062/0063 的 M1a + M1b)。
#
# ┌──────────────────────────────────────────────────────────────────────────┐
# │ ⚠️ 已退役(2026-07-26,ADR 0072 终态)。别再挂 crontab。                  │
# │                                                                          │
# │ 它的三个消费方现在一个都不剩了:                                          │
# │   dump.py       → 快照:公网面板改走 GET <brain>/cockpit/snapshot         │
# │   apply.py      → 意图:公网面板改走隧道直接调 MCP 工具,即时生效          │
# │   dump_bundle.py→ 准入清单:网关改走 GET <brain>/admission                │
# │                   装备 bundle 本来就由大脑的 /bundle/* 直发              │
# │                                                                          │
# │ 脚本与三个 py **一行未删**:回滚时能原样挂回去(见 oc-cockpit/DEPLOY.md   │
# │ 的回滚章节),但那要连同 oc-cockpit 侧的 bus 摘除提交一起 revert,        │
# │ 不再是"改一个开关"就能回去的事。                                         │
# │                                                                          │
# │ 为什么退役:隧道打通后,为了传一份快照/一个意图/一个 sha256 列表还挂着     │
# │ 一个独立 git 仓 + deploy key + 10 分钟延迟,是隧道之前那个设计的残留。    │
# │ 顺带修掉:撤销一个 token 原本最坏要等 10 分钟,现在最坏 60 秒。            │
# └──────────────────────────────────────────────────────────────────────────┘
#
# 装在**脑宿主**上(只有那台机够得着 hermes-home / kanban.db / 各容器)。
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

if [ "${OC_BUS_CRON_ACK_RETIRED:-}" != "1" ]; then
  echo "[$(date -Is)] 拒绝执行:本作业已于 2026-07-26 退役(ADR 0072 终态),bus 已无消费方。"
  echo "  若确实要回到邮筒模式,先 revert oc-cockpit 侧的 bus 摘除提交,再设 OC_BUS_CRON_ACK_RETIRED=1。"
  exit 78   # EX_CONFIG:配置性拒绝,不是运行失败
fi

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
