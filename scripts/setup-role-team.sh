#!/usr/bin/env bash
# setup-role-team.sh — 一键搭建 one-creator 的【跨项目复用角色团队】(Hermes profile + 看板)。
#
# 原理与完整说明见 docs/role-team-setup.md。命令均按 vendored hermes-agent 源码核实
# (profile create / kanban boards create);board 子命令请按你钉的 vendor 版本核实一次。
# 幂等:已存在的 profile/board 跳过,可安全重跑。
#
# ── 在容器内跑(hermes CLI 住在容器里)────────────────────────────────────────
#   docker compose exec hermes-agent bash /one-creator/scripts/setup-role-team.sh
#   # 默认建 orchestrator + architect + backend + qa,并为 monge-ai 建一块看板。
#   # 加 --all 连 optional 角色(mongolist)一起建。
#   # 加 --no-board 跳过建看板(只建角色)。
# ──────────────────────────────────────────────────────────────────────────────
set -euo pipefail

WITH_ALL=0
MAKE_BOARD=1
BOARD_SLUG="monge-ai"
BOARD_WORKDIR="/workspace/monge-ai"   # 容器内路径(host 的 oc-hands-workspace/monge-ai)
for arg in "$@"; do
  case "$arg" in
    --all)       WITH_ALL=1 ;;
    --no-board)  MAKE_BOARD=0 ;;
    *) echo "未知参数: $arg" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOULS_DIR="$SCRIPT_DIR/role-team/souls"
ROLES_TSV="$SCRIPT_DIR/role-team/roles.tsv"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"
PROFILES_DIR="$HOME_DIR/profiles"

command -v hermes >/dev/null 2>&1 || { echo "✗ 找不到 hermes CLI。请在 hermes-agent 容器内运行本脚本。" >&2; exit 1; }
[ -f "$ROLES_TSV" ] || { echo "✗ 找不到 $ROLES_TSV" >&2; exit 1; }

echo "▶ HERMES_HOME = $HOME_DIR"
echo "▶ profiles    = $PROFILES_DIR"
echo

# 现有 profile 列表(用于幂等判断)。容错:list 失败则当作空。
existing="$(hermes profile list 2>/dev/null || true)"

create_role() {
  local name="$1" desc="$2"
  if printf '%s\n' "$existing" | grep -qw "$name"; then
    echo "  ✓ profile '$name' 已存在,跳过创建"
  else
    # --clone:继承当前 default home 的 config.yaml(已含 router/base_url/api_key)+ skills(claude-code 等),
    # 免重配 router、worker 立即能用。--description 进 profile.yaml,dispatcher 路由靠它。
    hermes profile create "$name" --clone --description "$desc"
    echo "  ✓ 创建 profile '$name'"
  fi
  # 用角色专属 SOUL 覆盖克隆来的 SOUL(prompt 层定身份/纪律)。
  local soul="$SOULS_DIR/$name.md"
  if [ -f "$soul" ]; then
    mkdir -p "$PROFILES_DIR/$name"
    cp "$soul" "$PROFILES_DIR/$name/SOUL.md"
    echo "      ↳ 写入 SOUL.md"
  else
    echo "      ⚠ 缺 SOUL 文件 $soul(跳过)" >&2
  fi
}

echo "▶ 建角色 profile"
# 读 roles.tsv:跳过注释/空行;按 tier 过滤。
while IFS=$'\t' read -r name tier desc; do
  [ -z "${name:-}" ] && continue
  case "$name" in \#*) continue ;; esac
  if [ "$tier" = "optional" ] && [ "$WITH_ALL" -ne 1 ]; then
    echo "  · 跳过 optional 角色 '$name'(加 --all 才建)"
    continue
  fi
  create_role "$name" "$desc"
done < "$ROLES_TSV"
echo

# ── 看板 ──────────────────────────────────────────────────────────────────────
if [ "$MAKE_BOARD" -eq 1 ]; then
  echo "▶ 为 '$BOARD_SLUG' 建看板(default_workdir=$BOARD_WORKDIR)"
  if hermes kanban boards create "$BOARD_SLUG" \
        --default-workdir "$BOARD_WORKDIR" --switch 2>/dev/null; then
    echo "  ✓ 看板 '$BOARD_SLUG' 已建并切换"
  else
    echo "  ⚠ 看板创建命令未成功(可能已存在,或 board 子命令在你钉的版本里不同)。"
    echo "    请在 webui 里建一块 board:slug=$BOARD_SLUG,default_workdir=$BOARD_WORKDIR,"
    echo "    workspace_kind=worktree,并按需开 review 流。"
  fi
  echo
fi

cat <<EOF
✅ 完成。后续(在 webui):
  1) profile 备份:确认 hermes-home/.gitignore 已放行 /profiles/(本仓库已改),
     角色的 SOUL/config/description 会随 home git 备份到 notebook;各 profile 的
     .env/sessions/*.db 仍被排除。
  2) orchestrator 限工具(可选强化):它"只路由"已由 SOUL 强约束;若要引擎级硬限,
     在对话里让它加载 kanban-orchestrator skill,或在其 config.yaml 配 toolsets
     (排除 file/code/terminal——按你钉的 vendor 版本核实 toolset 名后再加)。
  3) 跑一轮:在 webui 切到 orchestrator,说"建 monge-ai 第一阶段",它会
     hermes profile list 发现角色 → 照 /workspace/monge-ai/docs/roadmap-phase1.md 派卡。
  4) dispatcher 每 60s 扫,用 hermes -p <角色> 起 worker,在 monge-ai workspace 落地。
     worker 的"脑"目前是 tc-code(偏弱);明天 OAuth 调通后给 worker profile 换 opus 更稳。
  5) 代码留 worktree、不 push,等你 review。
EOF
