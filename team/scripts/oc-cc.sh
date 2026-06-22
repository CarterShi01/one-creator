#!/usr/bin/env bash
# oc-cc.sh — OC 工作会话的【可选显式入口】:接好 brain-mcp + 起 claude。
#
# ★P1 之后,OC 仓里直接用 plain `claude` 就自带 OC:brain-mcp 已一键注册(project.sh cc --apply),
#   OC hook 按项目根 .oc-project marker 上下文自动激活。所以本脚本不再是日常必经 —— 只在你想
#   【显式切端点】或【在没 marker 的目录强开 OC hook】时用。
#
#   oc-cc.sh [founder]   (默认,无参即此)founder 座舱面(:8932)—— 能 plan_commit/整板/cancel。
#                        **单人单机就用这个**(或直接 plain claude)。
#   oc-cc.sh worker      打工手 thin 面(:8930,ADR 0011 失明:不能 commit/看不到整板)。
#                        **只给远程/不可信手**(Windows Codex、未毕业 partner);同机的你/partner 用 founder。
#   oc-cc.sh status      打印当前 CC 已注册的 brain-mcp 端点。
#   其余参数透传给 claude:oc-cc.sh --resume / oc-cc.sh worker --resume。
#
# OC_SESSION=1(本脚本自动置)= 显式覆盖,在没 .oc-project marker 的目录也激活 OC hook。
# OC_NO_LAUNCH=1 = 只接线不起 claude。端点 IP:本机 127.0.0.1;漫游设 OC_TS_IP=<Ubuntu tailnet IP>
#   (★:8930/:8932 绑 tailnet IP 非 127.0.0.1 时本机也要设)。tailnet 成员即鉴权、无 token(ADR 0003)。
set -euo pipefail

# 无参 = founder(单人单机默认座舱);founder/worker 显式选则 shift 掉,其余参数透传给 claude。
ROLE="founder"
case "${1:-}" in
  founder|worker) ROLE="$1"; shift;;
  status)
    echo "== CC 已注册的 brain-mcp 端点 =="
    claude mcp list 2>/dev/null | grep -i brain-mcp \
      || echo "(未注册 brain-mcp —— 跑 team/bridge/project.sh cc --apply,或本脚本)"
    exit 0;;
esac

IP="${OC_TS_IP:-127.0.0.1}"
case "$ROLE" in
  founder) PORT=8932; PERSONA="orchestrator(座舱:可 plan_commit/整板/cancel)";;
  worker)  PORT=8930; PERSONA="thin(失明打工:consult+接单,不能 commit;仅远程/不可信手)";;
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

if [ "${OC_NO_LAUNCH:-0}" = "1" ]; then
  echo "（OC_NO_LAUNCH=1:只接线,未起 claude）"
  exit 0
fi
# 启动前刷新本项目 squad 缓存(ADR 0038):全加载下角色都在,运行期由 PreToolUse 门按 squad 缓存放行。
# 启动前 sync 一次 = 让门一开场就读到与脑对齐的 squad(脑不可达则用旧缓存);fail-safe 不挡启动。
_SQUAD_SYNC="${HOME}/.claude/hooks/lib/squad-sync.py"
if [ -f "$_SQUAD_SYNC" ] && command -v python3 >/dev/null 2>&1; then
  timeout 8 python3 "$_SQUAD_SYNC" sync 2>/dev/null || true
fi

echo "▶ 起 OC 工作会话(OC_SESSION=1)。注:OC 仓里 plain claude 也自带 OC(P1),本入口可选。"
exec env OC_SESSION=1 claude "$@"
