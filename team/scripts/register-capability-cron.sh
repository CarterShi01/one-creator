#!/usr/bin/env bash
# register-capability-cron.sh — 用 Hermes 自己内部的 cron 工具,注册"能力图谱定期刷新"例程。
#
# 在 hermes-agent 容器内跑一次(hermes 二进制在容器里):
#   docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/register-capability-cron.sh
#
# 它做什么:每周一 04:00,用 Hermes 一个 profile 跑一个 agent 例程 ——
#   ① 重建能力图谱(advisor.py build);② 对缺描述的新 plugin 用 web_search 补 capability-descriptions.yaml;
#   ③ 再 build 让 .gen/CAPABILITY-MAP.md 与 chief-consultant 的 SOUL 更新到最新。
# 这样 chat 里的 chief-consultant 看到的图谱始终是最新的(表会动态更新)。
set -euo pipefail

SCHEDULE="${OC_CAP_CRON_SCHEDULE:-0 4 * * 1}"     # 默认每周一 04:00;可用 env 覆盖
PROFILE="${OC_CAP_CRON_PROFILE:-default}"          # 用哪个 Hermes profile 跑(需有 terminal/web/file 工具)
WORKDIR="${OC_CAP_CRON_WORKDIR:-/one-creator}"     # 仓库根(脚本路径相对它)

read -r -d '' PROMPT <<'EOF' || true
团队能力图谱刷新例程(只刷新图谱;不建看板卡、不派活、做完即止)。在仓库根:
1) 运行:python3 team/scripts/advisor.py build —— 看它的输出。
2) 若它报告"N 个 plugin 缺描述",对每个缺的 plugin 用 web_search 查清:它是干什么的(含哪些 command/agent/skill)、
   官方 GitHub/文档链接、license;把 description / url / license 补进 team/capability-descriptions.yaml 的 plugins: 段
   (YAML,顶层 key = plugin 的 slug,如 "wshobson/xxx")。
3) 再运行一次:python3 team/scripts/advisor.py build —— 让 team/.gen/CAPABILITY-MAP.md 与 chief-consultant 的 SOUL
   都更新到最新。
4) 用一两句话汇报本次新增/变更了哪些能力。
EOF

echo "▶ 注册 Hermes cron:capability-map-refresh"
echo "  schedule = $SCHEDULE   profile = $PROFILE   workdir = $WORKDIR"
hermes cron create "$SCHEDULE" "$PROMPT" \
  --name "capability-map-refresh" \
  --profile "$PROFILE" \
  --workdir "$WORKDIR"

echo
echo "✅ 已注册。查看:hermes cron list   ·   立刻手动跑一次:hermes cron run capability-map-refresh"
echo "   改频率:OC_CAP_CRON_SCHEDULE='0 4 * * *' bash $0 (会重复注册,先 hermes cron remove 旧的)"
echo "   纯手动刷新(不用 cron):python3 team/scripts/advisor.py build"
