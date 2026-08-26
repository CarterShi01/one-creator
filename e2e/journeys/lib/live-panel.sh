#!/usr/bin/env bash
# live-panel.sh — 在本机把**真座舱前端 + 真 panel** 接到**真大脑**上,供全景层(pN)的浏览器臂驱动。
#
# ## 为什么要有这个
#
# `cockpit/web/e2e` 那套 Playwright 全程对着 fixture 或 `mock-partner-brain.mjs`:
# 主 config 是 `VITE_OC_OFFLINE=1`,partner/member config 虽然 `OFFLINE=0` 但打的是 mock。
# 于是「浏览器 ←→ panel ←→ 真 brain-mcp」这一整条从来没有被端到端验过一次
# —— `design/agent-relay.md` 自己也承认「panel→浏览器那一跳没有登录态证据(e2e 走 mock brain,证不了)」。
#
# 公网座舱(`oc.enjoyapier.cloud`)的登录口令住在**北京暴露机**的 `.env` 里,核心机没有,
# 所以全景层不去撬那扇门:它在本机起一份**同样的代码**、指向**同样的真脑**,
# 把登录这一环换成自己签发的口令。被测的是「前端 ↔ panel ↔ 真脑」这条链,
# 而那条链与公网机上跑的是同一份构建产物。公网那一跳单独由只读探活覆盖(见 preflight 的 CAP_PUBLIC)。
#
# ## 用法
#   source lib/live-panel.sh
#   live_panel_up            # 起 panel(:5450) + vite(:5448);trap 里自动收
#   echo "$LP_WEB_URL"       # 浏览器臂要打的地址
#   live_panel_down          # 也可显式收
#
# ## 环境
#   OC_TS_IP           默认 127.0.0.1；远端必须显式传入
#   LP_BRAIN_URL       默认 http://$OC_TS_IP:8932   ← 真脑(orchestrator 面)
#   LP_PANEL_PORT      默认由内核分配空闲端口
#   LP_WEB_PORT        默认由内核分配空闲端口
#   LP_LOGIN_USER/PASS 默认 founder / 随机 —— **本机自签,不碰生产口令**
#   用 founder 不是绕过身份闸:本组 journey 中直连 MCP 亦以部署的
#   OC_MCP_PRINCIPAL=founder 创建运行期资源。Panel 传 e2e-founder 会被正确地隔离为
#   另一个 owner，使“跨面读回同一资源”测试变成了“跨租户应不可见”测试。

LP_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LP_COCKPIT="$(cd "$LP_LIB/../../../cockpit" && pwd)"
LP_TS_IP="${OC_TS_IP:-127.0.0.1}"
LP_BRAIN_URL="${LP_BRAIN_URL:-http://$LP_TS_IP:8932}"
_lp_free_port() {
  python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()'
}
# 固定端口会把上一次异常退出的孤儿 Vite 误认成当前实例。每条 journey
# 默认独占两个内核分配的空闲端口；显式传 LP_*_PORT 时仍可复现指定拓扑。
LP_PANEL_PORT="${LP_PANEL_PORT:-$(_lp_free_port)}"
LP_WEB_PORT="${LP_WEB_PORT:-$(_lp_free_port)}"
LP_LOGIN_USER="${LP_LOGIN_USER:-founder}"
LP_LOGIN_PASS="${LP_LOGIN_PASS:-e2e-$(head -c 12 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 12)}"
export LP_WEB_URL="http://127.0.0.1:$LP_WEB_PORT"
export LP_PANEL_URL="http://127.0.0.1:$LP_PANEL_PORT"
export LP_LOGIN_USER LP_LOGIN_PASS

_LP_PIDS=()

live_panel_down() {
  local pid
  for pid in "${_LP_PIDS[@]:-}"; do
    # 每个服务由 setsid 建独立进程组；杀组才能同时收掉 npm→sh→vite 子树。
    [ -n "$pid" ] && kill -TERM -- "-$pid" 2>/dev/null || true
  done
  _LP_PIDS=()
}

_lp_wait() { # <url> <label> [tries] [service-pid]
  local i pid="${4:-}"
  for i in $(seq 1 "${3:-60}"); do
    [ -z "$pid" ] || kill -0 "$pid" 2>/dev/null || {
      echo "live-panel: $2 进程提前退出(pid=$pid)" >&2; return 1; }
    curl -sS -o /dev/null -m 3 "$1" 2>/dev/null && return 0
    sleep 1
  done
  echo "live-panel: $2 起不来($1)" >&2
  return 1
}

live_panel_up() {
  # ① 真脑必须先在 —— 连不上就别起,免得后面每条断言都红在同一个原因上。
  curl -sS -o /dev/null -m 8 "$LP_BRAIN_URL/cockpit/snapshot" 2>/dev/null || {
    echo "live-panel: 真脑不可达 $LP_BRAIN_URL" >&2; return 1; }

  ( cd "$LP_COCKPIT/panel" && npm run build >/dev/null 2>&1 ) || {
    echo "live-panel: panel 构建失败" >&2; return 1; }

  setsid env OC_PANEL_PORT="$LP_PANEL_PORT" \
    OC_BRAIN_URL="$LP_BRAIN_URL" \
    OC_LOGIN_USER="$LP_LOGIN_USER" \
    OC_LOGIN_PASSWORD="$LP_LOGIN_PASS" \
    OC_SESSION_SECRET="panorama-e2e-$RANDOM$RANDOM" \
    OC_COOKIE_SECURE=0 \
    OC_PANEL_PUBLIC_URL="$LP_PANEL_URL" \
    node "$LP_COCKPIT/panel/dist/panel/src/server.js" >"${MODEB_OUT:-/tmp}/panel.log" 2>&1 &
  panel_pid=$!; _LP_PIDS+=("$panel_pid")
  _lp_wait "$LP_PANEL_URL/api/health" panel 60 "$panel_pid" || return 1

  # `VITE_OC_OFFLINE=0` 是这里的全部意义:让前端真的去打 panel,而不是读 fixture。
  ( cd "$LP_COCKPIT/web" && exec setsid env VITE_OC_OFFLINE=0 OC_API_ORIGIN="$LP_PANEL_URL" \
      npm run dev:vite -- --port "$LP_WEB_PORT" --strictPort --host 127.0.0.1 \
      >"${MODEB_OUT:-/tmp}/vite.log" 2>&1 ) &
  vite_pid=$!; _LP_PIDS+=("$vite_pid")
  _lp_wait "$LP_WEB_URL" vite 60 "$vite_pid" || return 1
  return 0
}

# journey-common 统一拥有 EXIT trap，避免后 source 本文件时覆盖沙箱清理。
# 独立使用本 helper 时仍保留原来的自动收尾行为。
declare -F jc_cleanup >/dev/null 2>&1 || trap 'live_panel_down' EXIT INT TERM
