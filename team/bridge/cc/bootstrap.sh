#!/usr/bin/env bash
# team/bridge/cc/bootstrap.sh — 一条命令把 OC 的 CC work-mode 装到「任意一台机」(本机/Mac/另一台 Ubuntu)。
#
# 跨机模型(ADR 0013 §跨机 + docs/cc-codex-collab-standard.md):
#   声明走 git(本仓库) · 协调走 brain-mcp over Tailscale(OC_TS_IP:8930) · 执行+登录在本地。
# 本脚本只做能自动化的三步;碰 Claude / 需人交互的(MCP 注册命令、登录)留给你手跑(下方打印)。
#
# 用法(在 clone 好的 one-creator 仓库内):
#   OC_TS_IP=100.80.85.62 bash team/bridge/cc/bootstrap.sh
# 可选:OC_CC_HOME=/tmp/x 改目标目录(默认 ~/.claude;测试用)。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"   # bridge/cc → bridge → team → repo 根
cd "$REPO"

echo "== OC CC work-mode bootstrap =="
echo "repo: $REPO"

# 1) 入网自检:Mac/另一台机必须在同一 tailnet 才够得着 brain-mcp(OC_TS_IP:8930)。
if command -v tailscale >/dev/null 2>&1; then
  if tailscale status >/dev/null 2>&1; then echo "tailnet: ✓ up"; else
    echo "tailnet: ✗ 未连 —— 先 \`tailscale up\`,否则 brain-mcp 够不着"; fi
else
  echo "tailnet: ⚠ 没装 tailscale —— 跨机必须装并入网(见 remote-hand runbook)"
fi
if [ -z "${OC_TS_IP:-}" ]; then
  echo "⚠ 未设 OC_TS_IP:打印的 brain-mcp 注册命令会带 <OC_TS_IP> 占位,记得替换。"
fi

# 2) 取最新声明:本机对大脑 repo 只读,pull 跟上 Ubuntu/OC 的权威声明(跨机协作标准)。
if git remote get-url origin >/dev/null 2>&1; then
  echo "pull 最新声明..."; git pull --ff-only 2>&1 | tail -1 || \
    echo "⚠ pull 非 ff(本机有本地改动?)—— 跨机执行机应保持对大脑 repo 只读"
else
  echo "⚠ 无 origin remote —— 跳过 pull(本地仓库)"
fi

# 3) 本地物化:纯文件生成,零 Claude 交互(它会写 ~/.claude/agents、/work、hooks、settings + 版本戳)。
echo "物化 work-mode (project.sh cc --apply)..."
bash team/scripts/project.sh cc --apply

cat <<EOF

== 还需你手动跑(碰 Claude CLI / 需登录,脚本不替你做)==
1) 注册 brain-mcp 手面(上面已按你的 OC_TS_IP 打印 \`claude mcp add ...\` 那行,复制去跑)。
2) 首次在本机登录 Claude:\`claude\`(交互登录,本机自己的 Max ②,无 headless、无封号)。
之后任意 \`cd <project> && claude\` → 自带 /work + 角色 subagent + surface/回写 hook + brain-mcp 手面。
EOF
