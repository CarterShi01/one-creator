#!/usr/bin/env bash
# OC idea-top3-lark cron wrapper —— 每日拉 idea-factory 当天 top-3 → 直发飞书群(零 token,纯 HTTP)。
# 与 idea-top3-workitem.sh(cto 拆卡工作流)互补:本 wrapper 只做 FYI 推送,不派卡、不烧 token。
# 数据源 TOP3_URL/TOP3_KEY 经 docker-compose 注入 hermes-agent 容器 env(值在根 .env,gitignored)。
# hermes cron --script 要求脚本落在 $HERMES_HOME/scripts/;源真相在 Distribution lifecycle resources。
#
# 注册:hermes cron create "0 9 * * *" --no-agent --script idea-top3-lark.sh \
#         --name idea-top3-lark --workdir /one-creator --deliver local
cd /one-creator 2>/dev/null || exit 0
exec python3 -m oc_app.hosts.workers.idea_top3_lark
