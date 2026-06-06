#!/usr/bin/env bash
# One-Creator — 接订阅省钱链路:迁移 cli-proxy-api 残留文件 + 起 oauth-haiku-shim + 自测。
#
# 把原指引的 A2→A5 收拢成一条幂等命令(可反复跑)。大脑主力走订阅 Haiku(零增量),
# 这脚本只负责「手动·易漏」的那半边:重构前的真实文件迁位 + shim 起活 + 真打一发验证。
#
# 你只需手动做两件事:
#   1. git pull origin master            # 才能拿到本脚本(A1)
#   2. 把订阅 token 填进 external/router/oauth-haiku-shim/.shim.env 的 CLAUDE_CODE_OAUTH_TOKEN
#      (没有该文件时,本脚本会先从 .example 生成并停下来等你填,再重跑即可)
#
# 用法:  ./scripts/shim-up.sh        (docker 需要权限时:sudo -E ./scripts/shim-up.sh)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

ROUTER=external/router
CPA=$ROUTER/cli-proxy-api
SHIM_ENV=$ROUTER/oauth-haiku-shim/.shim.env

# ── 1/4 迁移重构前残留的真实文件进 cli-proxy-api/ 子目录 ─────────────────────────
# git 不搬被 ignore/untracked 的真实文件(你的真 key 在旧 $ROUTER/config.yaml),手动迁。
echo "[shim-up] 1/4 迁移 cli-proxy-api 真实文件到子目录 ..."
[ -f "$ROUTER/config.yaml" ] && mv -v "$ROUTER/config.yaml" "$CPA/config.yaml"
if [ -d "$ROUTER/auths" ]; then
  mv -v "$ROUTER"/auths/* "$CPA/auths/" 2>/dev/null || true
  rmdir "$ROUTER/auths" 2>/dev/null || true
fi
if [ -d "$ROUTER/logs" ]; then
  mv -v "$ROUTER"/logs/* "$CPA/logs/" 2>/dev/null || true
  rmdir "$ROUTER/logs" 2>/dev/null || true
fi
if [ ! -f "$CPA/config.yaml" ]; then
  echo "[shim-up]   注意:$CPA/config.yaml 不存在。"
  echo "[shim-up]   只跑 shim(Haiku 主力)不需要它;要用计量兜底(sonnet)再:"
  echo "[shim-up]     cp $CPA/config.example.yaml $CPA/config.yaml  并填 key。"
fi

# ── 2/4 确保 .shim.env 就位且已填真 token ──────────────────────────────────────
echo "[shim-up] 2/4 检查 shim token ..."
if [ ! -f "$SHIM_ENV" ]; then
  cp "$ROUTER/oauth-haiku-shim/.shim.env.example" "$SHIM_ENV"
  echo "[shim-up]   已生成 $SHIM_ENV"
  echo "[shim-up]   → 编辑它,把 CLAUDE_CODE_OAUTH_TOKEN 换成你的 sk-ant-oat01-… 后重跑本脚本。"
  exit 1
fi
if grep -q 'REPLACE_WITH_sk-ant-oat01-TOKEN' "$SHIM_ENV"; then
  echo "[shim-up]   $SHIM_ENV 里 token 还是占位符 → 填真 token 后重跑。"
  exit 1
fi

# ── 3/4 起 shim ───────────────────────────────────────────────────────────────
echo "[shim-up] 3/4 起 oauth-haiku-shim ..."
docker compose up -d oauth-haiku-shim
docker compose logs --tail=5 oauth-haiku-shim || true

# ── 4/4 自测:打一发带 tools 的 Haiku 请求,看 Max 车道限流头 ──────────────────────
echo "[shim-up] 4/4 自测 shim → api.anthropic.com ..."
sleep 1
out=$(curl -s -D- http://127.0.0.1:8788/v1/messages \
  -H 'content-type: application/json' \
  -d '{"model":"x","max_tokens":32,"tools":[{"name":"t","description":"d","input_schema":{"type":"object"}}],"messages":[{"role":"user","content":"hi"}]}' \
  2>/dev/null) || true
status=$(printf '%s\n' "$out" | grep -aoiE 'HTTP/[0-9.]+ [0-9]+' | head -1)
unified=$(printf '%s\n' "$out" | grep -ai 'ratelimit-unified' || true)
echo "[shim-up]   $status"
[ -n "$unified" ] && echo "[shim-up]   $unified"
case "$status" in
  *200*)        echo "[shim-up] ✅ 链路真通 —— Haiku 走 Max 车道。可以进阶段 B(接大脑)。" ;;
  *429*)        echo "[shim-up] ✅ 链路通,只是此刻 5h 窗口满了(429,和 Mac 共用 token 时常见)。仍可进阶段 B。" ;;
  *401*|*403*)  echo "[shim-up] ❌ token 没填对(401/403)→ 回 $SHIM_ENV 检查 CLAUDE_CODE_OAUTH_TOKEN。" ; exit 1 ;;
  *)            echo "[shim-up] ⚠️ 未预期响应,见上方输出(可能 shim 没起来 / 网络不通)。" ; exit 1 ;;
esac
