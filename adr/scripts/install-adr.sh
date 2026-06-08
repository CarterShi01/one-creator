#!/usr/bin/env bash
# install-adr —— 把 one-creator 的 ADR 标准/机制装进一个项目 repo(单向:adr/ → 项目)。
# 与 install-team.sh 同范式:标准声明在 one-creator/adr/,install 成项目里的 runtime。
#
# 用法:  adr/scripts/install-adr.sh <项目repo路径> [项目名] [ADR目录=docs/adr]
#   例:  adr/scripts/install-adr.sh ../../oc-hands-workspace/monge-ai monge-ai
#   例:  install-adr.sh ../../oc-hands-workspace/monge-ai monge-ai docs/decisions   # 沿用项目既有目录
#
# 装下:  <项目>/<ADR目录>/{adr.schema.json, adr-template.md, [seed], scripts/, README.md}
#         <项目>/.github/workflows/adr-validate.yml(路径跟随 ADR目录)
# 不覆盖已存在的 ADR;模板/schema/scripts/CI 幂等刷新。
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"            # = one-creator/adr
PROJ="${1:?用法: install-adr.sh <项目repo路径> [项目名] [ADR目录]}"
NAME="${2:-$(basename "$PROJ")}"
ADR_REL="${3:-docs/adr}"                            # 项目内 ADR 目录(适配已有 docs/decisions 等)
[ -d "$PROJ" ] || { echo "✗ 项目目录不存在: $PROJ"; exit 1; }

ADR="$PROJ/$ADR_REL"
mkdir -p "$ADR/scripts" "$PROJ/.github/workflows"

# 标准件(幂等刷新)
cp "$HERE/schema/adr.schema.json"        "$ADR/adr.schema.json"
cp "$HERE/templates/adr-template.md"     "$ADR/adr-template.md"
cp "$HERE/scripts/validate-adr.py"       "$ADR/scripts/validate-adr.py"
cp "$HERE/scripts/gen-adr-index.py"      "$ADR/scripts/gen-adr-index.py"
chmod +x "$ADR/scripts/"*.py
# CI:路径跟随 ADR 目录(默认 docs/adr;项目自定义则替换)
sed "s#docs/adr#$ADR_REL#g" "$HERE/ci/adr-validate.yml" > "$PROJ/.github/workflows/adr-validate.yml"

# seed ADR(只在目录里【没有任何 .md 决策】时落,避免覆盖项目已有决策/既有 dNN 约定)
if ! ls "$ADR"/*.md >/dev/null 2>&1 || [ -z "$(ls "$ADR"/*.md 2>/dev/null | grep -viE '/(README|adr-template)\.md$')" ]; then
  sed "s/<PROJECT>/$NAME/g" "$HERE/templates/seed-0001-record-architecture-decisions.md" \
    > "$ADR/0001-record-architecture-decisions.md"
  echo "  + seed 0001(本项目采用 ADR-as-code)"
fi

# 生成索引
python3 "$ADR/scripts/gen-adr-index.py" "$ADR" || echo "  (装好 PyYAML 后跑 gen-adr-index.py 出索引)"

cat <<EOF

✓ ADR 标准已装入 $NAME($ADR)
  · schema: $ADR_REL/adr.schema.json
  · 模板:  $ADR_REL/adr-template.md → 新决策从它复制为 NNNN-title.md
  · 校验:  $ADR_REL/scripts/validate-adr.py(CI: .github/workflows/adr-validate.yml)
  · 索引:  $ADR_REL/README.md(gen-adr-index.py 自动生成)
下一步:把上述纳入项目 git;架构类任务 DoD = 附一份 ADR;merge 人工门检查 ADR 在不在。
EOF
