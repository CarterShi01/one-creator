#!/usr/bin/env bash
# team/bridge/oc-init.sh — OC 接入(两动词,docs/design/onboarding.md §2)。
#
#   oc-init [slug]    在【项目目录】里跑 = 接入这个项目:建 .oc/project 锚(默认取目录 basename,回显确认)
#                     + 确保脑侧 registry 记录 + board + webui workspace + 惰性幂等确保 env(project.sh --apply)。
#   oc-init --fresh   任意目录 = 只刷 env(声明 roster/命令/hooks 变了):pull + 检测平台 + 各平台 --apply。project-agnostic。
#
# 用法:
#   cd <项目目录> && OC_TS_IP=100.80.85.62 bash <repo>/team/bridge/oc-init.sh           # 接入(slug=目录名)
#   cd <项目目录> && bash <repo>/team/bridge/oc-init.sh my-slug                          # 接入(显式 slug)
#   OC_TS_IP=100.80.85.62 bash <repo>/team/bridge/oc-init.sh --fresh                     # 刷新 env(声明变更后)
# 旗标 / env:
#   --fresh(别名 --refresh)= 刷 env;OC_INIT_PLATFORMS="cc codex" 跳过检测;OC_WIN_HANDS=1 接 Windows 手;
#   OC_INIT_YES=1 跳过接入确认;OC_INIT_NO_APPLY=1 接入时只建锚+registry、不重物化 env(env 已就绪时用)。
# 端口默认座舱 8932(同机全权手);远程/不可信手设 OC_BRAIN_PORT=8930(失明)。
# ⚠️ OC_TS_IP 要匹配现有 brain-mcp 注册 IP,否则 apply 默认 127.0.0.1 会 clobber 脑连接(见 onboarding.md / runlog)。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"   # materialize/install/ → team → repo

# ── 共享:平台检测 + env 物化(两动词共用的"惰性幂等确保 env")────────────────────
_detect() {
  local p=()
  if command -v claude >/dev/null 2>&1 || [ -d "$HOME/.claude" ]; then p+=(cc); fi
  if command -v codex  >/dev/null 2>&1 || [ -d "${CODEX_HOME:-$HOME/.codex}" ]; then p+=(codex); fi
  echo "${p[@]}"
}

_register_win_hands() {
  echo "== 注册 Windows 远程手(a-browser/a-win/a-cu)=="
  local GW="${OC_WIN_GW:-172.17.0.1}" pair nm pt
  command -v claude >/dev/null 2>&1 || { echo "  ⚠ 未找到 claude CLI,跳过"; return 0; }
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
}

# 惰性幂等确保 env:检测平台 → 逐平台 project.sh --apply(声明投影,跑几次都一样)→ 可选 Windows 手。
_apply_env() {
  if command -v tailscale >/dev/null 2>&1 && ! tailscale status >/dev/null 2>&1; then
    echo "tailnet: ✗ 未连 —— 跨机先 \`tailscale up\`,否则 brain-mcp 够不着(同机忽略)"
  fi
  local platforms; platforms="${OC_INIT_PLATFORMS:-$(_detect)}"
  if [ -z "${platforms// /}" ]; then
    echo "✗ 未检测到 claude 或 codex —— 装一个,或显式 OC_INIT_PLATFORMS=\"cc codex\"" >&2; return 1
  fi
  echo "检测到平台:$platforms"
  local p
  for p in $platforms; do
    if [ -f "$REPO/team/materialize/compile/$p/apply.sh" ]; then
      echo "→ 物化 $p(dispatch.sh $p --apply)..."
      ( cd "$REPO" && bash team/materialize/compile/dispatch.sh "$p" --apply )
    else
      echo "⚠ 平台 $p 无 adapter(缺 team/materialize/compile/$p/apply.sh),跳过"
    fi
  done
  [ "${OC_WIN_HANDS:-0}" = "1" ] && _register_win_hands
  return 0
}

_pull() {
  if [ -w "$REPO/.git" ] && git -C "$REPO" remote get-url origin >/dev/null 2>&1; then
    echo "pull 最新声明..."; ( cd "$REPO" && git pull --ff-only 2>&1 | tail -1 ) || echo "⚠ pull 非 ff(本地有改动?)→ 跳过"
  else
    echo "声明:共享/只读仓库 → 跳过 pull(由创始人保持最新)"
  fi
}

_login_note() {
  cat <<'EOF'

== 收尾(首次在本机投某平台才需做一次)==
· CC   :登录你【自己】的 Claude 账号  claude   🔴 绝不拷别人 .credentials.json(跨用户共享订阅 = 封号线)。
         验证:claude mcp list 全 ✓ Connected。
· codex:AGENTS.md 已写好;按 adapter 打印的 `codex mcp add …` 注册脑(本机有 codex 时跑一次)。
EOF
}

# ── 动词分发 ───────────────────────────────────────────────────────────────────
MODE="onboard"; SLUG_ARG=""
case "${1:-}" in
  --fresh|--refresh) MODE="fresh" ;;
  "" ) : ;;
  -* ) echo "未知参数:$1(用 --fresh 刷新 env,或在项目目录内不带参数/带 slug 接入)" >&2; exit 2 ;;
  *  ) SLUG_ARG="$1" ;;
esac

# ── 动词一:--fresh(刷 env,机器级,project-agnostic)──
if [ "$MODE" = "fresh" ]; then
  echo "== oc-init --fresh:刷新 env(按最新声明重物化命令/agents/hooks)=="
  echo "repo: $REPO   OC_TS_IP=${OC_TS_IP:-127.0.0.1(未设)}"
  _pull
  _apply_env
  _login_note
  echo "== 完成。=="
  exit 0
fi

# ── 动词二:onboard(接入这个项目,在项目目录跑)──
PROJ_DIR="$(pwd)"
SLUG="${SLUG_ARG:-$(basename "$PROJ_DIR")}"
echo "== oc-init:接入项目 =="
echo "  目录: $PROJ_DIR"
echo "  slug: $SLUG   (= board;默认取目录名)"
if [ "${OC_INIT_YES:-0}" != "1" ] && [ -t 0 ]; then
  printf "  确认以 slug=%s 接入?[Y/n] " "$SLUG"; read -r _ans
  case "${_ans:-Y}" in [nN]*) echo "已取消。改 slug:oc-init <slug>"; exit 0 ;; esac
fi

# 1) 项目侧锚(免 git,opt-in 唯一真相)
mkdir -p "$PROJ_DIR/.oc"; printf '%s\n' "$SLUG" > "$PROJ_DIR/.oc/project"
echo "  ✓ 锚 $PROJ_DIR/.oc/project = $SLUG"

# 1b) T1 地板:本地 git(ADR 0061 ⑨,创始人拍板)。文档标准的死亡机制("删除,历史在 git")
#     依赖 git;裸目录上退役=永久丢失。git init 免费/离线/无托管,惰性幂等(已有 .git 跳过)。
if git -C "$PROJ_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  echo "  ✓ git:已有仓库(T1+)"
else
  git -C "$PROJ_DIR" init -q && echo "  ✓ git init(T1 地板:本地版本化,未上任何托管)" \
    || echo "  ⚠ git init 失败 —— T0 裸目录:文档退役与回滚无保障(ADR 0061 ⑨)" >&2
fi

# 1c) records 文档标准(两面一协议,ADR 0061 ⑧:进接入关键路径;install 幂等,重跑无副作用)
if bash "$REPO/project/documents/materialize/install-project-documents.sh" "$PROJ_DIR" "$SLUG" >/dev/null 2>&1; then
  echo "  ✓ records 标准已装(schema/模板/validator/CI;docs/work 由 write-spec 按需建)"
else
  echo "  ⚠ records 标准安装失败 —— 手动:project/documents/materialize/install-project-documents.sh $PROJ_DIR $SLUG" >&2
fi

# 2) 同机 admin 经 Storage 写 project.registry；跨机必须经 Brain MCP（board=slug）
if python3 "$REPO/brain-mcp/domains/project/projects_registry.py" ensure "$SLUG" "$PROJ_DIR"; then :; else
  echo "  ⚠ registry 写失败 —— 跨机/远程手需经 brain-mcp(见 docs/design/onboarding.md §5)" >&2
fi

# 2b) 项目声明物化到本手(ADR 0069 落地阶段 ④)——「把项目纳入这只手的管辖范围」。
#     写 <PROJ_DIR>/.oc/project.json(可弃缓存,gitignored,不 travel),SessionStart hook 读它
#     注入项目身份。**只写缓存、不碰 repo 内 CLAUDE.md**(那要 --rules,会随 git travel)。
#     未声明的项目(project/core/<slug>.yaml 不存在)→ 提示补声明,**不阻断接入**:
#     物化是按需的,声明也允许后补(validate_projects 的第 8 条正是这条软门)。
if python3 "$REPO/project/materialize/compile/apply.py" "$SLUG" \
     --hand claude-code --workdir "$PROJ_DIR" >/dev/null 2>&1; then
  echo "  ✓ 项目声明已物化到本手(.oc/project.json;开会话即注入项目身份)"
else
  echo "  · 项目声明未物化 —— project/core/$SLUG.yaml 还没写(接入不受影响;补声明后重跑:" \
       "python3 project/materialize/compile/apply.py $SLUG --hand claude-code --workdir $PROJ_DIR)"
fi

# 3) WebUI Provider-native workspace 视图（跨 store 投影；仅 Brain/admin 环境可完整执行）
if python3 "$REPO/brain-mcp/domains/project/projects_sync.py" >/dev/null 2>&1; then
  echo "  ✓ webui workspace 同步"
else
  echo "  · webui workspace 同步跳过(容器内跑 projects_sync.py 才全)"
fi

# 4) 惰性幂等确保 env(命令/agents/hooks 投影);OC_INIT_NO_APPLY=1 可跳过(env 已就绪)
if [ "${OC_INIT_NO_APPLY:-0}" = "1" ]; then
  echo "  · 跳过 env 物化(OC_INIT_NO_APPLY=1)"
else
  _apply_env
fi

echo
echo "== 接入完成:$SLUG =="
echo "   下一步:在本目录开 claude → 用 /do 提事,用 /next 看当前轮到你的事。"
