#!/usr/bin/env bash
# OC idea-top3-to-cto 触发 wrapper —— 拉 idea-factory 当天 top-3(经 DMZ 消毒代理)→ 派 cto 拆解卡(blocked)。
# tool 节点经 agentgateway /cto 取工具;卡落 idea-factory 板(yaml 内声明)。
# 装到 $HERMES_HOME/scripts/;源真相在 repo workflows/scripts/。
cd /one-creator 2>/dev/null || exit 0
export OC_GW_URL="${OC_GW_URL:-http://oc-agentgateway:3000/cto}"
exec python3 workflows/scripts/workflow.py run workflows/idea-top3-to-cto.yaml
