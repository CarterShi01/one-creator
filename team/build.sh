#!/usr/bin/env bash
# team/build.sh — 从 team/ 声明层【幂等重建】one-creator 的角色团队到 Hermes(profile + SOUL + skill + 看板)。
#
# team-as-code:声明在 git(team/),运行时唯一真相源在 hermes-home;本脚本单向 git→机器,
# 且遵守 team/team.protected.json(memories/sessions/creds/state 永不触碰)。迁移新机:
#   clone repo → 容器内跑本脚本,团队即重建。幂等,可安全重跑。
#
# 由 scripts/setup-role-team.sh 演进而来(保留 --clone 继承 router、--description 供 dispatcher 路由)。
# 命令按 vendored hermes-agent 源码核实;board 子命令请按你钉的 vendor 版本核实一次。
#
# ── 在容器内跑(hermes CLI 住容器里)──────────────────────────────────────────
#   docker compose exec hermes-agent bash /one-creator/team/build.sh
#   # 默认建 default 角色(cto/pm/dev/qa/security/mongolist)+ 装 skill/workflow + 为 monge-ai 建看板。
#   # --all      连 optional 角色(ops)一起建
#   # --no-board 跳过建看板
#   # --no-skills 跳过装 oh-my-hermes 的 skill/workflow
# ──────────────────────────────────────────────────────────────────────────────
set -euo pipefail

WITH_ALL=0; MAKE_BOARD=1; WITH_SKILLS=1
BOARD_SLUG="monge-ai"
BOARD_WORKDIR="/workspace/monge-ai"   # 容器内路径(host 的 oc-hands-workspace/monge-ai)
for arg in "$@"; do
  case "$arg" in
    --all)       WITH_ALL=1 ;;
    --no-board)  MAKE_BOARD=0 ;;
    --no-skills) WITH_SKILLS=0 ;;
    *) echo "未知参数: $arg" >&2; exit 2 ;;
  esac
done

TEAM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOULS_DIR="$TEAM_DIR/souls"
ROSTER="$TEAM_DIR/roster.tsv"
DISCIPLINE="$SOULS_DIR/_worker-discipline.md"
SRC="$TEAM_DIR/source/oh-my-hermes"          # 内容源(MIT):skill/workflow 从这装
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"
PROFILES_DIR="$HOME_DIR/profiles"

command -v hermes >/dev/null 2>&1 || { echo "✗ 找不到 hermes CLI。请在 hermes-agent 容器内运行。" >&2; exit 1; }
[ -f "$ROSTER" ] || { echo "✗ 找不到 $ROSTER" >&2; exit 1; }

echo "▶ team   = $TEAM_DIR"
echo "▶ HERMES_HOME = $HOME_DIR"
echo

existing="$(hermes profile list 2>/dev/null || true)"

create_role() {
  local name="$1" desc="$2"
  if printf '%s\n' "$existing" | grep -qw "$name"; then
    echo "  ✓ profile '$name' 已存在,跳过创建"
  else
    # --clone 继承 default home 的 config.yaml(router/base_url/api_key)+ skills,worker 立即能用;
    # --description 进 profile.yaml,dispatcher 路由/发现靠它(oh-my-hermes 原版缺这个 → 路由瞎跑)。
    hermes profile create "$name" --clone --description "$desc"
    echo "  ✓ 创建 profile '$name'"
  fi
  local soul="$SOULS_DIR/$name.md"
  if [ -f "$soul" ]; then
    mkdir -p "$PROFILES_DIR/$name"
    # protect-list:备份既有 SOUL(memories/sessions/creds 从不碰)
    [ -f "$PROFILES_DIR/$name/SOUL.md" ] && cp "$PROFILES_DIR/$name/SOUL.md" "$PROFILES_DIR/$name/SOUL.md.bak-build" 2>/dev/null || true
    cp "$soul" "$PROFILES_DIR/$name/SOUL.md"
    # 非 cto(=worker)追加通用看板纪律(oh-my-codex 的 shared-fragment 模式)
    if [ "$name" != "cto" ] && [ -f "$DISCIPLINE" ]; then
      printf '\n\n' >> "$PROFILES_DIR/$name/SOUL.md"
      cat "$DISCIPLINE" >> "$PROFILES_DIR/$name/SOUL.md"
    fi
    echo "      ↳ 写入 SOUL.md$([ "$name" != cto ] && echo ' + 看板纪律')"
  else
    echo "      ⚠ 缺 SOUL 文件 $soul(跳过)" >&2
  fi

  # ── per-profile CC 手配置(WorkMode 杠杆②:CLAUDE_CONFIG_DIR=profiles/<role>/claude-code)
  # 让新角色的 Claude Code 手认证可用:.credentials.json 软链→共享(一次 Max OAuth,全角色共用);
  # .claude.json 各角色独立(隔离 CC 历史/项目)。复刻 architect/backend 的现有布局。
  local cc="$PROFILES_DIR/$name/claude-code"
  if [ -d "$HOME_DIR/claude-code" ]; then
    mkdir -p "$cc"
    [ -e "$cc/.credentials.json" ] || ln -s ../../../claude-code/.credentials.json "$cc/.credentials.json"
    [ -f "$cc/.claude.json" ] || { [ -f "$HOME_DIR/claude-code/.claude.json" ] && cp "$HOME_DIR/claude-code/.claude.json" "$cc/.claude.json"; }
    echo "      ↳ CC 手已挂(creds 软链→共享 + .claude.json)"
  fi
}

echo "▶ 建角色 profile(roster.tsv 驱动)"
while IFS=$'\t' read -r name tier desc; do
  [ -z "${name:-}" ] && continue
  case "$name" in \#*) continue ;; esac
  if [ "$tier" = "optional" ] && [ "$WITH_ALL" -ne 1 ]; then
    echo "  · 跳过 optional 角色 '$name'(加 --all 才建)"; continue
  fi
  create_role "$name" "$desc"
done < "$ROSTER"
echo

# ── 装 skill / workflow(从内容源 oh-my-hermes)────────────────────────────────
if [ "$WITH_SKILLS" -eq 1 ] && [ -d "$SRC" ]; then
  echo "▶ 装 skill/workflow(来源 team/source/oh-my-hermes)"
  mkdir -p "$HOME_DIR/skills" "$HOME_DIR/workflows"
  for f in "$SRC"/skills/*.md;    do [ -f "$f" ] && cp "$f" "$HOME_DIR/skills/"; done
  for f in "$SRC"/workflows/*.md; do [ -f "$f" ] && cp "$f" "$HOME_DIR/workflows/"; done
  echo "  ✓ skills: $(ls "$SRC"/skills/*.md 2>/dev/null | wc -l) · workflows: $(ls "$SRC"/workflows/*.md 2>/dev/null | wc -l)"
  # 本地策展 skill(team/skills/,monge-ai 专属,如未来 encoding-review)优先级更高,后拷覆盖
  for f in "$TEAM_DIR"/skills/*.md; do
    [ -f "$f" ] || continue
    case "$(basename "$f")" in README.md|README*) continue ;; esac   # 跳过 README,只装真 skill
    cp "$f" "$HOME_DIR/skills/"; echo "  ✓ 叠加本地策展 skill: $(basename "$f")"
  done
  echo
fi

# ── 看板 ──────────────────────────────────────────────────────────────────────
if [ "$MAKE_BOARD" -eq 1 ]; then
  echo "▶ 为 '$BOARD_SLUG' 建看板(default_workdir=$BOARD_WORKDIR)"
  if hermes kanban boards create "$BOARD_SLUG" --default-workdir "$BOARD_WORKDIR" --switch 2>/dev/null; then
    echo "  ✓ 看板 '$BOARD_SLUG' 已建并切换"
  else
    echo "  ⚠ 看板命令未成功(可能已存在,或 board 子命令在你钉的版本里不同)。"
    echo "    在 webui 建 board:slug=$BOARD_SLUG,default_workdir=$BOARD_WORKDIR,workspace_kind=worktree。"
  fi
  echo
fi

# ── 以 root 跑(sudo docker compose exec)时,把新建文件归还 hermes-home 属主 ──────
# 否则 CC 手以 hermes 用户跑,读不了 root 拥有的 .claude.json/.credentials.json(600)。
# 用 -u hermes 跑则 id≠0,自动跳过。
if [ "$(id -u)" = "0" ]; then
  echo "▶ 检测到 root 运行 → chown 回 hermes-home 属主"
  for p in $(awk -F'\t' '!/^#/ && NF>=2 {print $1}' "$ROSTER"); do
    [ -d "$PROFILES_DIR/$p" ] && chown -R --reference="$HOME_DIR" "$PROFILES_DIR/$p" 2>/dev/null || true
  done
  chown -R --reference="$HOME_DIR" "$HOME_DIR/skills" "$HOME_DIR/workflows" 2>/dev/null || true
  echo "  ✓ 已 chown(profiles + skills + workflows)"
  echo
fi

cat <<EOF
✅ 团队已重建。后续:
  1) profile/SOUL/config/description 随 hermes-home git 备份到 notebook(.env/sessions/*.db 排除)。
  2) cto 限工具(可选):它"只路由"已由 SOUL 强约束;要引擎级硬限,让它加载 kanban-orchestrator skill。
  3) 跑一轮:webui 切到 cto,说"建 monge-ai 第一阶段",它 hermes profile list 发现角色 → 照 roadmap 派卡。
  4) ops 角色默认不建(平台逻辑是 Vercel/Supabase,需按 monge-ai 平台重写;见 source/oh-my-hermes/OC-ADAPTATIONS.md)。
  5) 代码留 worktree、不 push,等创始人 review。
EOF
