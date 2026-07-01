#!/usr/bin/env bash
# OC ADR 0054 L3 watcher cron —— 扫活 v2 checkpoint 目录,卡完成→自动 resume(多步 agent DAG 自动推进)。
# --quiet:无实质进展则静默(配 hermes cron --no-agent = 空 stdout 不投递)。
# hermes cron --script 要求脚本在 $HERMES_HOME/scripts/;源真相在 repo workflows/scripts/(install 时拷入)。
cd /one-creator 2>/dev/null || exit 0
exec python3 workflows/scripts/workflow.py resume-watch --quiet
