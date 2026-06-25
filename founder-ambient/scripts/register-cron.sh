#!/usr/bin/env bash
# register-cron.sh — 把 refresh/reflect 挂到 Hermes 原生 cron(骑现成调度器,不自建 daemon)。
# 模式同 ADR 0019 / oc-reflux-reflect.py:`--no-agent --script` = 纯脚本零 LLM。
# 在 agent 容器里跑(有 hermes bin)。绝对路径(容器内 /one-creator/...)避免 Script not found。
set -euo pipefail
OC=/one-creator/founder-ambient/scripts

# observed 刷新:采集→归约(节奏对齐 ambient.yaml#refresh.desired_interval=15m,这里用 cron 表达)
hermes cron create --no-agent \
  --schedule "*/15 * * * *" \
  --script "python $OC/refresh.py"

# 态势 digest:declared+derived→policy→situational(每小时,够态势用;可调)
hermes cron create --no-agent \
  --schedule "0 * * * *" \
  --script "python $OC/reflect.py"

echo "✅ founder-ambient cron 已注册(refresh 15m / reflect 1h)。hermes cron list 查看。"
