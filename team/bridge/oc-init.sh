#!/usr/bin/env bash
# team/bridge/oc-init.sh — 一键初始化 OC work-mode,自动投射到本机【所有在装的 L2 平台】。
#
# 检测本机装了哪些 L2(claude / codex / …),逐个 `project.sh <平台> --apply`:
#   只有 claude → 投 CC;只有 codex → 投 codex;两个都有 → 都投。一个脚本,各机自适应。
# 单一 spec(roster + bridge/commands + ambient)不变,**加一个平台 = 加一个 adapter**(bridge/<平台>/apply.sh)。
#
# 用法(在 one-creator 仓库内):
#   OC_TS_IP=100.80.85.62 bash team/bridge/oc-init.sh                 # 自动检测 + 投全部在装平台
#   OC_INIT_PLATFORMS="cc codex" bash team/bridge/oc-init.sh          # 显式指定(跳过检测)
#   OC_TS_IP=… OC_WIN_HANDS=1 bash team/bridge/oc-init.sh             # 顺带接 Windows 远程手(CC 侧)
# 端口默认座舱 8932(同机全权手);远程/不可信手设 OC_BRAIN_PORT=8930(失明)。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO"
echo "== OC work-mode init(多平台一键)=="
echo "repo: $REPO   OC_TS_IP=${OC_TS_IP:-<未设·注册命令带占位,记得替换>}"

# tailnet 自检:跨机够 brain-mcp 必须同 tailnet(同机可忽略)。
if command -v tailscale >/dev/null 2>&1 && ! tailscale status >/dev/null 2>&1; then
  echo "tailnet: ✗ 未连 —— 跨机先 \`tailscale up\`,否则 brain-mcp 够不着(同机忽略)"
fi

# 1) 取最新声明:仅当仓库可写 + 有 origin 时 pull(共享只读仓库 = 创始人维护 → 自动跳过)。
if [ -w "$REPO/.git" ] && git remote get-url origin >/dev/null 2>&1; then
  echo "pull 最新声明..."; git pull --ff-only 2>&1 | tail -1 || echo "⚠ pull 非 ff(本地有改动?)→ 跳过"
else
  echo "声明:共享/只读仓库 → 跳过 pull(由创始人保持最新)"
fi

# 2) 检测本机在装的 L2 平台(OC_INIT_PLATFORMS 可覆盖,跳过检测)。
_detect() {
  local p=()
  if command -v claude >/dev/null 2>&1 || [ -d "$HOME/.claude" ]; then p+=(cc); fi
  if command -v codex  >/dev/null 2>&1 || [ -d "${CODEX_HOME:-$HOME/.codex}" ]; then p+=(codex); fi
  echo "${p[@]}"
}
PLATFORMS="${OC_INIT_PLATFORMS:-$(_detect)}"
if [ -z "${PLATFORMS// /}" ]; then
  echo "✗ 未检测到 claude 或 codex —— 装一个,或显式设 OC_INIT_PLATFORMS=\"cc codex\"" >&2
  exit 1
fi
echo "检测到平台:$PLATFORMS"

# 3) 逐平台物化(每平台一个 adapter;adapter 内置该平台的 MCP 注册/打印,纯文件生成、零交互)。
for p in $PLATFORMS; do
  if [ -f "team/bridge/$p/apply.sh" ]; then
    echo "→ 投射 $p(project.sh $p --apply)..."
    bash team/bridge/project.sh "$p" --apply
  else
    echo "⚠ 平台 $p 无 adapter(缺 team/bridge/$p/apply.sh),跳过"
  fi
done

# 4) 可选 Windows 远程手(CC 侧;同机经 docker 网关 socat 中转,Host 头必带)。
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

# 收尾:各平台只剩各自的登录/MCP 注册一步(脚本不替你做账号)。
cat <<'EOF'

== 收尾(按本机投了的平台各做一次)==
· CC   :首次登录你【自己】的 Claude 账号  claude   🔴 绝不拷别人 .credentials.json(跨用户共享订阅 = 封号线)。
         验证:claude mcp list 全 ✓ Connected;cd <项目> && claude → /work 能跑、/learn 在。
· codex:AGENTS.md 已写好(含 /learn + 回流);按上面 adapter 打印的 `codex mcp add …` 注册脑(本机有 codex 时跑一次)。
EOF
