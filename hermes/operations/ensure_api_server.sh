#!/usr/bin/env bash
# ensure_hermes_api_server.sh — 接通 #1879 修复:让 webui 跨容器探 agent 的 /health 判活,
# 消除假 "Gateway not running" banner。幂等、可重跑;换机器构建后跑一次即可。
#
# 它做三件事:
#   ① .env 缺 API_SERVER_KEY → 生成一把(保护 agent :8643 的 /v1;/health 本身无鉴权)
#   ② docker compose up -d → 应用(agent 开 :8643 暴露 /health;webui 注入 HERMES_API_URL)
#   ③ 验证链路:agent 本地 /health → webui 跨容器 /health → webui 拿到 HERMES_API_URL
#
# 背景见 docs/ 与 ops/compose/stack.yml 注释。compose 里的 API_SERVER_*/HERMES_API_URL 三件套
# 是前提(本脚本只补 .env 的 key + 应用 + 验证)。
#
# 用法(宿主,任意目录):  ./hermes/operations/ensure_api_server.sh
# 不在 docker 组会自动对 docker 命令加 sudo(.env/openssl 仍以当前用户跑,避免 .env 被 root 占有)。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
ENV_FILE="$ROOT/.env"

# docker 需要时自动加 sudo。用 `docker info`(真连 daemon)判断,
# 不能用 `docker compose version`(它只打印 CLI 版本、不连 socket,会误判为有权限)。
if docker info >/dev/null 2>&1; then DC="docker compose"; else DC="sudo docker compose"; fi

echo "▶ one-creator = $ROOT"

# ── ① 确保 .env 有非空 API_SERVER_KEY ───────────────────────────────────────
touch "$ENV_FILE"
if grep -qE '^API_SERVER_KEY=.+' "$ENV_FILE"; then
  echo "① API_SERVER_KEY 已存在,跳过"
else
  sed -i '/^API_SERVER_KEY=[[:space:]]*$/d' "$ENV_FILE" 2>/dev/null || true   # 清掉空值行
  key="$(openssl rand -hex 24 2>/dev/null || head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  printf 'API_SERVER_KEY=%s\n' "$key" >> "$ENV_FILE"
  echo "① 已生成 API_SERVER_KEY 写入 .env"
fi

# 前置校验:Operations 所有的栈定义里三件套在不在(防被误删)。根 compose
# 只是标准发现入口，不再承载服务细节。
STACK_FILE="$ROOT/ops/compose/stack.yml"
for k in API_SERVER_ENABLED API_SERVER_HOST HERMES_API_URL; do
  grep -q "$k" "$STACK_FILE" || { echo "✗ $STACK_FILE 缺 $k —— #1879 接线被破坏,先恢复 compose"; exit 1; }
done

# ── ② 应用(compose 从 .env 读 UID/GID/KEY;不 export UID,它是 bash 只读变量)──────
echo "② 应用 compose(按需重建 agent/webui)…"
$DC up -d

# ── ③ 验证三段链路 ─────────────────────────────────────────────────────────
probe() { $DC exec -T "$1" sh -c "wget -qO- '$2' 2>/dev/null || curl -s '$2' 2>/dev/null" 2>/dev/null; }

echo "③ 验证链路(首次启动会加载插件/MCP,等 API server 最多 ~90s)…"
a=""
for _ in $(seq 1 45); do
  a="$(probe hermes-agent http://127.0.0.1:8643/health || true)"
  case "$a" in *'"status"'*ok*) break ;; esac
  sleep 2
done

ok=1
case "$a" in *'"status"'*ok*) echo "  ✓ agent /health 通: $a" ;;
  *) echo "  ✗ agent /health 不通(API server 没起?)"; ok=0 ;; esac

w="$(probe hermes-webui http://hermes-agent:8643/health || true)"
case "$w" in *'"status"'*ok*) echo "  ✓ webui 跨容器探到: $w" ;;
  *) echo "  ✗ webui 探不到 agent:8643(网络 / API_SERVER_HOST 不是 0.0.0.0?)"; ok=0 ;; esac

u="$($DC exec -T hermes-webui printenv HERMES_API_URL 2>/dev/null || true)"
[ -n "$u" ] && echo "  ✓ webui HERMES_API_URL=$u" || { echo "  ✗ webui 没拿到 HERMES_API_URL"; ok=0; }

echo
if [ "$ok" -eq 1 ]; then
  echo "✅ #1879 已接通。webui 硬刷新(Ctrl-Shift-R)后 'Gateway not running' 应消失。"
else
  echo "⚠ 有项不通。看 API server 启动日志定位:"
  echo "   $DC logs hermes-agent 2>&1 | grep -iE 'api.?server|8643|aiohttp' | tail -20"
  exit 1
fi
