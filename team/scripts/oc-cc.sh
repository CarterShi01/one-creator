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
# ★founder/worker = 启动一个【OC 工作会话】:接好 brain-mcp(幂等)+ 置 OC_SESSION=1 起 claude。
#   OC_SESSION=1 是"我现在在和 OC 交互工作"的信号 —— OC work-mode 的 hooks(session-start/report-back/
#   reflux)只在带它的会话里触发(见 team/bridge/cc/hooks.yaml gate:oc-session);你日常 plain `claude`
#   不带它 → 那些 hook 静默放过,不打扰常规 CC 工作。只接线不起 claude:OC_NO_LAUNCH=1 oc-cc.sh founder。
#   额外参数透传给 claude:oc-cc.sh founder --resume 等价 OC_SESSION=1 claude --resume。
#
# 端点 IP:本机用 127.0.0.1;漫游 CC(Mac/远程)设 OC_TS_IP=<Ubuntu Tailscale IP>(★:8930/:8932 绑
# tailnet IP 非 127.0.0.1 → 本机也要 OC_TS_IP=100.80.85.62)。tailnet 成员即鉴权、无 token(ADR 0003)。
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
echo "  persona: ${PERSONA}"
# 幂等接线:已注册同一 URL 就跳过;不同就 remove+add(避免 add 撞 "already exists")。
CUR="$(claude mcp get brain-mcp 2>/dev/null | grep -oE 'https?://[^ ]+' | head -1 || true)"
if [ "$CUR" = "$URL" ]; then
  echo "✓ brain-mcp 已是 ${URL}"
else
  claude mcp remove brain-mcp >/dev/null 2>&1 || true
  claude mcp add --scope user brain-mcp --transport http "${URL}" && echo "✅ 已接线 brain-mcp → ${URL}"
fi
# 起 OC 工作会话:置 OC_SESSION=1(激活 OC work-mode hooks)。OC_NO_LAUNCH=1 则只接线不起 claude。
if [ "${OC_NO_LAUNCH:-0}" = "1" ]; then
  echo "（OC_NO_LAUNCH=1:只接线,未起 claude。手动:OC_SESSION=1 claude）"
  exit 0
fi
echo "▶ 起 OC 工作会话(OC_SESSION=1;OC hooks 生效)。日常非 OC 工作请用 plain claude。"
exec env OC_SESSION=1 claude "${@:2}"
