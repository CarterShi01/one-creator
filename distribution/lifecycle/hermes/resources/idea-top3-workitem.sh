#!/usr/bin/env bash
# OC idea-top3-to-cto 触发 wrapper —— 经 agentgateway 拉 top-3 → 创建 WorkItem/root graph → 交 cto 动态拆解。
# 装到 $HERMES_HOME/scripts/;源真相在 Distribution lifecycle resources。
cd /one-creator 2>/dev/null || exit 0
export OC_GW_URL="${OC_GW_URL:-http://oc-agentgateway:3000/cto}"
exec python3 -m oc_app.hosts.workers.idea_top3_workitem
