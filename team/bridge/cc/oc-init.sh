#!/usr/bin/env bash
# team/bridge/cc/oc-init.sh — 一条命令初始化 OC 的 CC work-mode(partner / 新机通用)。
#
# 收敛了原本要分开敲的几步,跑完只剩"首次 claude 登录"一步:
#   1) (仓库可写 + 有 origin 时) git pull 跟上权威声明;共享只读仓库 → 自动跳过(创始人维护)。
#   2) project.sh cc --apply —— 装 /work 等五命令 + 角色 subagent + hooks,
#      并【自动注册 brain-mcp 座舱面 :8932】(apply.sh 内置 P1 注册,无需再手敲 `claude mcp add brain-mcp`)。
#   3) 可选(OC_WIN_HANDS=1):注册 Windows 远程手 a-browser/a-win/a-cu(同机经 docker 网关 socat 中转,
#      值同 docs/partner-handbook.md「本机当前值」;runbook 实测通过的同机姿势)。
#
# 用法(在 one-creator 仓库内;共享只读仓库或自己 clone 均可):
#   OC_TS_IP=100.80.85.62 bash team/bridge/cc/oc-init.sh                  # 只接脑(最常见)
#   OC_TS_IP=100.80.85.62 OC_WIN_HANDS=1 bash team/bridge/cc/oc-init.sh   # 顺带接 Windows 远程手
# 端口默认座舱 8932(同机全权手 / partner);远程/不可信手设 OC_BRAIN_PORT=8930(失明)。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$REPO"
echo "== OC CC work-mode init =="
echo "repo: $REPO   OC_TS_IP=${OC_TS_IP:-<未设·注册命令会带占位,记得替换>}"

# tailnet 自检:跨机够 brain-mcp 必须同 tailnet(同机可忽略)。
if command -v tailscale >/dev/null 2>&1 && ! tailscale status >/dev/null 2>&1; then
  echo "tailnet: ✗ 未连 —— 跨机先 \`tailscale up\`,否则 brain-mcp 够不着(同机忽略)"
fi

# 1) 取最新声明:仅当仓库可写 + 有 origin 时 pull(共享只读仓库 = 创始人维护 → 自动跳过,不碰其工作树)。
if [ -w "$REPO/.git" ] && git remote get-url origin >/dev/null 2>&1; then
  echo "pull 最新声明..."; git pull --ff-only 2>&1 | tail -1 || echo "⚠ pull 非 ff(本地有改动?)→ 跳过"
else
  echo "声明:共享/只读仓库 → 跳过 pull(由创始人保持最新)"
fi

# 2) 物化 work-mode + 自动注册 brain-mcp 座舱(纯文件生成,零 Claude 交互)。
echo "物化 work-mode + 注册 brain-mcp 座舱(project.sh cc --apply)..."
bash team/bridge/project.sh cc --apply

# 3) 可选 Windows 远程手(同机经 docker 网关 172.17.0.1 socat 中转;Host 头必带,否则 socat 路由不到)。
if [ "${OC_WIN_HANDS:-0}" = "1" ]; then
  echo "== 注册 Windows 远程手(a-browser/a-win/a-cu)=="
  GW="${OC_WIN_GW:-172.17.0.1}"
  if command -v claude >/dev/null 2>&1; then
    for pair in a-browser:8931 a-win:8951 a-cu:8971; do
      nm="${pair%%:*}"; pt="${pair##*:}"
      claude mcp remove "$nm" >/dev/null 2>&1 || true
      if claude mcp add --scope user "$nm" --transport http "http://${GW}:${pt}/mcp" \
           --header "Host: host.docker.internal:${pt}" >/dev/null 2>&1; then
        echo "  ✅ $nm → http://${GW}:${pt}/mcp"
      else
        echo "  ⚠ $nm 注册失败(Windows 机 / 网关 socat 未就绪?)"
      fi
    done
  else
    echo "  ⚠ 未找到 claude CLI,跳过 Windows 手注册"
  fi
fi

# 收尾:只剩登录这一步。
cat <<'EOF'

== 最后一步(只剩这一个,脚本不替你做)==
首次登录你【自己】的 Claude 账号:   claude
  🔴 绝不拷创始人的 .credentials.json(跨用户共享订阅 = 封号线)。
验证:`claude mcp list` 全 ✓ Connected;`cd <项目> && claude` → /brain 出手册 + /work 能跑。
EOF
