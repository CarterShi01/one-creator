#!/usr/bin/env bash
# oc-cc.sh — ADR 0020 日常入口:进项目目录开 CC,把它接到大脑(brain-mcp)。
# 交互以手为核心:你平时在 CC(主座舱)里干活/审批,大脑 webui 只看 DAG + 审升级门。
#
#   oc-cc.sh founder        注册 founder 座舱面(orchestrator,:8932)—— 能 plan_request/plan_commit/
#                           consult + 整板视野 + cancel。**你本人的 CC 用这个。**
#   oc-cc.sh worker         注册打工手 thin 面(:8930)—— 只 plan_request/consult + 接单卡干活,
#                           不能 commit、看不到整板(ADR 0011 失明)。给接单的 CC/Codex/远程手。
#   oc-cc.sh status         打印当前 CC 已注册的 brain-mcp 端点。
#
# 端点 IP:本机用 127.0.0.1;漫游 CC(Mac/远程)设 OC_TS_IP=<Ubuntu Tailscale IP>。
# tailnet 成员即鉴权、无 token、绝不公网(ADR 0003)。注册一次即可,之后 `cd <项目> && claude`
# 即自动按目录解析 board(ADR 0004 roots/list);本脚本只管"接线",不替你开 CC。
set -euo pipefail

ROLE="${1:?用法: oc-cc.sh <founder|worker|status>}"
IP="${OC_TS_IP:-127.0.0.1}"

case "$ROLE" in
  founder)
    PORT=8932; PERSONA="orchestrator(座舱:可 plan_commit/整板/cancel)";;
  worker)
    PORT=8930; PERSONA="thin(打工:plan_request/consult + 接单干活,不能 commit)";;
  status)
    echo "== CC 已注册的 brain-mcp 端点 =="
    claude mcp list 2>/dev/null | grep -i brain-mcp || echo "(未注册 brain-mcp —— 跑 oc-cc.sh founder|worker)"
    exit 0;;
  *)
    echo "未知角色 '$ROLE'(用 founder | worker | status)"; exit 1;;
esac

URL="http://${IP}:${PORT}/mcp"
echo "注册 brain-mcp → ${URL}"
echo "  persona: ${PERSONA}"
# scope=user:跨项目共用一次注册;之后进任意项目目录开 CC 即按 roots 自动 scope 到该 board。
claude mcp add --scope user brain-mcp --transport http "${URL}"
echo "✅ 已接线。现在:cd <你的项目目录> && claude —— 进去先 my_work / 或 plan_request 发起目标。"
echo "   大脑 webui 只用于看 DAG + 审升级门(ADR 0020:交互以手为核心,决策以脑为核心)。"
