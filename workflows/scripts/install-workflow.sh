#!/usr/bin/env bash
# install-workflow —— 把 OC 工作流定义层装进一个项目 repo(单向:one-creator/workflows/ → 项目)。
# 与 install-context.sh / install-team.sh 同范式:声明在 one-creator,装成项目里的 workflows/ 目录。
#
# 用法:  workflows/scripts/install-workflow.sh <项目repo路径> [项目名]
#   例:  workflows/scripts/install-workflow.sh ../../oc-hands-workspace/monge-ai monge-ai
#
# 装下:  <项目>/workflows/{SCHEMA.md, README.md, [sample]}
# ★引擎不进项目:validate/instantiate 永远由 one-creator 的 workflows/scripts/workflow.py 跑
#   (它持 roster 真相 + kanban_db),项目 repo 只存自己的 *.yaml 模板数据。
# 不覆盖项目已有的 *.yaml 模板;SCHEMA/README 幂等刷新。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"               # = one-creator/workflows/scripts
WF_SRC="$(cd "$HERE/.." && pwd)"                    # = one-creator/workflows(SCHEMA + 模板在这)
PROJ="${1:?用法: install-workflow.sh <项目repo路径> [项目名]}"
NAME="${2:-$(basename "$PROJ")}"
[ -d "$PROJ" ] || { echo "✗ 项目目录不存在: $PROJ"; exit 1; }

WF="$PROJ/workflows"
mkdir -p "$WF"

# 标准件(幂等刷新)
cp "$WF_SRC/SCHEMA.md" "$WF/SCHEMA.md"

# README:指回 one-creator 引擎(项目只存模板,不持引擎)
cat > "$WF/README.md" <<EOF
# $NAME · workflows

本目录存本项目专属的工作流模板(\`*.yaml\`,schema 见 SCHEMA.md)。
**引擎在 one-creator,不在这里。** 校验/实例化都由 one-creator 跑:

\`\`\`bash
# 在 one-creator 根目录:
python3 workflows/scripts/workflow.py validate $PROJ/workflows/<name>.yaml
python3 workflows/scripts/workflow.py instantiate $PROJ/workflows/<name>.yaml --project-ref project://$NAME
\`\`\`

角色(role)与能力(skills)外键引用 one-creator/team/core/roster.yaml;漂移由 one-creator 的
workflow-validate CI 兜(改 roster 角色名却没同步本目录 yaml → 红)。改流程永远改 yaml → PR。
EOF

# sample(只在项目还没有任何模板时落,避免覆盖项目已有的)
if ! ls "$WF"/*.yaml >/dev/null 2>&1; then
  sed "s#^project_ref: .*#project_ref: project://$NAME#" \
    "$WF_SRC/weekly-competitor-research.yaml" > "$WF/weekly-competitor-research.yaml"
  echo "  + sample weekly-competitor-research.yaml(项目首个模板,可改/删)"
fi

cat <<EOF

✓ 工作流层已装入 $NAME($WF)
  · schema:  workflows/SCHEMA.md
  · 引擎:    one-creator/workflows/scripts/workflow.py(validate/instantiate,持 roster+kanban)
  · 模板:    workflows/*.yaml(本项目数据;新模板从 SCHEMA.md 起手)
下一步:写本项目模板 → 在 one-creator 跑 validate → 用 hermes cron 注册触发(--no-agent --script)。
EOF
