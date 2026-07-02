#!/usr/bin/env bash
# apply.sh(team-ops/pipeline/apply)— team-builder 的「提交 + 脑侧部署」唯一落地口(team-ops 控制面)。
# 前身 team/scripts/oc-team-apply.sh(2026-06-23 移入 pipeline/apply 作为 apply 节点)。
#
# team-builder(webui 进程内 agent)在 chat 里改完 team/ 真相源后,调用本脚本:
#   ① path-scoped 提交(只 `git add/commit -- team/`,绝不 -A)——本地提交,push 留创始人(7 硬门)。
#   ② 脑侧部署:gen-profiles → install-team(落 hermes-home/profiles,Hermes 立即可用)。
#
# 为什么必须 path-scoped:webui 容器只挂了 team/、docs/、scripts/、brain-mcp/ 等子目录(刻意不挂
# external/router、.env、vendor → 不给密钥),所以 /one-creator 是「部分工作树」,裸 `git add -A`
# 会把没挂载的文件当成删除一并提交 = 灾难。本脚本只动 team/,物理上碰不到 team/ 以外。
#
# CC 手侧的 subagent 物化(project.sh cc --apply → ~/.claude)不在此:每只手自刷新(pull 后自跑),
# 连 CC 手也是这样 —— 见 docs/design/ 与 team-builder SOUL。
#
# 用法(容器内或宿主皆可,脚本自定位 repo 根):
#   bash team/team-ops/pipeline/apply/apply.sh "<commit message>" [install-team 额外参数,如 --all]
#   bash team/team-ops/pipeline/apply/apply.sh --deploy-only      # 不提交,只重新部署
set -euo pipefail

if [ "${1:-}" = "" ]; then
  echo "用法: oc-team-apply.sh \"<commit message>\" [--all|...] | --deploy-only" >&2
  exit 2
fi

# repo 根:team/team-ops/pipeline/apply/ 往上四级。容器内 = /one-creator;宿主 = 真实 repo 根。
REPO="$(cd "$(dirname "$0")/../../../.." && pwd)"
cd "$REPO"

# HERMES_HOME:webui 容器里默认没设(HOME=/root 会指错),自动探测已挂载的 .hermes。
HHOME="${HERMES_HOME:-$(ls -d /home/*/.hermes 2>/dev/null | head -1)}"
HHOME="${HHOME:-$HOME/.hermes}"

# python:webui 容器的 bare python3 没 yaml(Hermes 跑在 venv);gen-profiles / install-team 都需 yaml。
# 探测带 yaml 的 venv 并 prepend PATH(install-team 内部也调 python3)。宿主上 python3 自带 yaml → 不改。
if ! python3 -c 'import yaml' >/dev/null 2>&1; then
  for vbin in /app/venv/bin $(ls -d /home/*/.hermes/hermes-agent/.venv/bin 2>/dev/null); do
    if [ -x "$vbin/python3" ] && "$vbin/python3" -c 'import yaml' >/dev/null 2>&1; then
      export PATH="$vbin:$PATH"; break
    fi
  done
fi
python3 -c 'import yaml' >/dev/null 2>&1 || { echo "✗ 找不到带 yaml 的 python(gen-profiles/install-team 跑不了)" >&2; exit 4; }

# 容器 root 操作 claude-user 拥有的 .git → 关掉 "dubious ownership" 拦截;固定提交身份。
GIT="git -C $REPO -c safe.directory=$REPO -c safe.directory=* -c user.name=team-builder -c user.email=team-builder@one-creator.local"

MODE_COMMIT=1
[ "$1" = "--deploy-only" ] && { MODE_COMMIT=0; shift || true; }
MSG=""
[ "$MODE_COMMIT" = "1" ] && { MSG="$1"; shift || true; }

# ① 先从最新 source 重生成 .gen —— .gen 在 team/ 下且被 git 追踪,必须和 source 一起提交,否则漂移。
echo "▶ gen-profiles(从 source 重生成 .gen)"
python3 "$REPO/team/materialize/compile/hermes/gen-profiles.py"

# ② path-scoped 提交(source + .gen,只 team/;绝不 -A)。提交的是当前所有 team/ 改动。
if [ "$MODE_COMMIT" = "1" ]; then
  $GIT add -- team/
  if $GIT diff --cached --quiet -- team/; then
    echo "▶ team/ 无改动 → 跳过提交,直接部署。"
  else
    echo "▶ 即将提交的 team/ 改动:"; $GIT diff --cached --stat -- team/
    $GIT commit -m "$MSG" -- team/
    echo "✓ 已本地提交 $($GIT rev-parse --short HEAD)。push 留创始人(硬门),宿主上 \`git push\` 即可。"
  fi
fi

# ③ 脑侧部署:install-team(读 .gen → 落 hermes-home/profiles,立即生效)。
echo "▶ install-team(HERMES_HOME=$HHOME)"
HERMES_HOME="$HHOME" bash "$REPO/team/materialize/install/install-team.sh" "$@"
echo "✓ 脑侧部署完成。Hermes profile 立即生效;CC 手 subagent 由各自 pull + project.sh cc --apply 自刷新。"
