#!/usr/bin/env bash
# oc-weekly-reflect.sh — ADR 0021 学习回流 ② autonomous replay 的调度入口。
#
# 把 CC 这周经 reflux_deposit 攒下的「待回放」摘要,当一条 *primary*(memory-enabled)turn
# 注入 Hermes,让大脑跑它原生的学习闭环(记忆 nudge + background_review + 日后 Honcho 用户模型)。
# 嘴在手上(ADR 0020),但学习靠这条回流回脑——你不必记得手动跟 Hermes 复盘。
#
# ★★★ 关键:为什么是「外部 cron」而不是 `hermes cron add` ★★★
#   Hermes 自己的 cron job 跑在 skip_memory=True(scheduler.py:1758,刻意防 cron 污染用户表征),
#   记忆 nudge 和 background_review 一并被关——用它=学习石沉大海。所以触发必须从「外部调度」
#   打到 Hermes 的 *primary turn* 入口(API server :8642,api_server.py:1010 的 agent 无 skip_memory
#   =默认 False,已实测 memory-enabled)。本脚本经 `docker exec` 在 agent 容器内跑 reflux.py replay,
#   那里有 API_SERVER_KEY + HERMES_HOME + 够得到 localhost:8642。
#
# 注册(宿主 crontab,每周日 23:00;claude-user 需 docker 组,用 sg):
#   0 23 * * 0  sg docker -c '/home/claude-user/workspace/one-creator/team/scripts/oc-weekly-reflect.sh' >> /tmp/oc-reflux.log 2>&1
# 手动跑一次:  team/scripts/oc-weekly-reflect.sh
# dry-run(只看会发什么、不发):  OC_REFLUX_DRY=1 team/scripts/oc-weekly-reflect.sh
set -euo pipefail

AGENT_CTR="${OC_AGENT_CONTAINER:-oc-hermes-agent}"
PYBIN="${OC_AGENT_PYTHON:-/opt/hermes/.venv/bin/python}"
REFLUX="/one-creator/brain-mcp/reflux.py"
ARGS="replay"
[ "${OC_REFLUX_DRY:-0}" = "1" ] && ARGS="replay --dry-run"

# docker 直连?否则回退 sg docker(claude-user 当前 session 组未刷新时)。
if docker ps >/dev/null 2>&1; then DEX="docker exec"; else DEX="sg docker -c"; fi

echo "[oc-weekly-reflect $(date -u +%FT%TZ)] 注入本周摘要 → $AGENT_CTR primary turn(memory-enabled)"
if [ "$DEX" = "docker exec" ]; then
  docker exec "$AGENT_CTR" "$PYBIN" "$REFLUX" $ARGS
else
  sg docker -c "docker exec $AGENT_CTR $PYBIN $REFLUX $ARGS"
fi
echo "[oc-weekly-reflect] done."
