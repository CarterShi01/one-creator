#!/usr/bin/env bash
# install-records —— 把 one-creator 的记录标准/机制装进一个项目 repo(单向:records/ → 项目)。
# 与 install-team.sh 同范式:标准声明在 one-creator/idp-standards/records/,install 成项目里的 runtime。
#
# 用法:  idp-standards/records/scripts/install-records.sh <项目repo路径> [项目名] [ADR目录=docs/adr]
#   例:  idp-standards/records/scripts/install-records.sh ../../oc-hands-workspace/monge-ai monge-ai
#   例:  install-records.sh ../../oc-hands-workspace/monge-ai monge-ai docs/decisions   # 沿用项目既有目录
#
# 装下两半(ADR-0026:决策 diff + 设计 integral 是一对,同一标准管):
#   决策(diff)→ <项目>/<ADR目录>/{adr.schema.json, design-doc.schema.json, adr-template.md, [seed], scripts/, README.md}
#   设计(integral)→ <项目>/docs/design/{README.md 体系索引, design-chapter-template.md}
#   CI → <项目>/.github/workflows/adr-validate.yml(同时校验 ADR + 设计文档,路径跟随)
# 不覆盖已存在的 ADR / 设计索引;模板/schema/scripts/CI 幂等刷新。
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"            # = one-creator/idp-standards/records
PROJ="${1:?用法: install-records.sh <项目repo路径> [项目名] [ADR目录]}"
NAME="${2:-$(basename "$PROJ")}"
ADR_REL="${3:-docs/adr}"                            # 项目内 ADR 目录(适配已有 docs/decisions 等)
DESIGN_REL="$(dirname "$ADR_REL")/design"           # 设计文档目录(ADR 目录的同级 design/)
[ -d "$PROJ" ] || { echo "✗ 项目目录不存在: $PROJ"; exit 1; }

ADR="$PROJ/$ADR_REL"
mkdir -p "$ADR/scripts" "$PROJ/.github/workflows"

# 标准件(幂等刷新)
cp "$HERE/schema/adr.schema.json"          "$ADR/adr.schema.json"
cp "$HERE/schema/design-doc.schema.json"   "$ADR/design-doc.schema.json"   # 设计文档 schema(validator 从 ../ 找)
cp "$HERE/schema/research-doc.schema.json" "$ADR/research-doc.schema.json"  # 调研档 schema(docs/research/ present 时才校验)
cp "$HERE/schema/product-doc.schema.json"  "$ADR/product-doc.schema.json"   # 产品记录(PRD)schema(docs/product/ present 时才校验,prd_ref 锚点)
cp "$HERE/templates/knowledge/adr-template.md"     "$ADR/adr-template.md"
cp "$HERE/templates/knowledge/product-doc.md"      "$ADR/product-doc-template.md"     # PRD 模板(basename 带 template → validator 跳过)
cp "$HERE/scripts/validate-adr.py"       "$ADR/scripts/validate-adr.py"
cp "$HERE/scripts/gen-adr-index.py"      "$ADR/scripts/gen-adr-index.py"
chmod +x "$ADR/scripts/"*.py
# CI:路径跟随 ADR/设计目录(默认 docs/adr + docs/design;项目自定义则替换)
sed "s#docs/adr#$ADR_REL#g; s#docs/design#$DESIGN_REL#g" "$HERE/ci/adr-validate.yml" > "$PROJ/.github/workflows/adr-validate.yml"

# ── 设计文档(integral 半边)scaffold —— ADR 是 diff、设计文档是积分,同一标准管(ADR-0026)──
DESIGN="$PROJ/$DESIGN_REL"
mkdir -p "$DESIGN"
# 章节模板(幂等刷新;basename 带 "template" → validator 跳过,不当真章节)
cp "$HERE/templates/knowledge/design-chapter.md"   "$DESIGN/design-chapter-template.md"
# 体系索引 README(只在【没有】时落,不覆盖项目已有索引);<PROJECT> 与日期就地替换
if [ ! -f "$DESIGN/README.md" ]; then
  sed "s/<PROJECT>/$NAME/g; s/YYYY-MM-DD/$(date +%F)/g" "$HERE/templates/knowledge/design-index.md" > "$DESIGN/README.md"
  echo "  + $DESIGN_REL/README.md(设计文档体系索引种子)"
fi

# seed ADR(只在目录里【没有任何 .md 决策】时落,避免覆盖项目已有决策/既有 dNN 约定)
if ! ls "$ADR"/*.md >/dev/null 2>&1 || [ -z "$(ls "$ADR"/*.md 2>/dev/null | grep -viE '(README|template)')" ]; then
  sed "s/<PROJECT>/$NAME/g" "$HERE/templates/knowledge/seed-0001-record-architecture-decisions.md" \
    > "$ADR/0001-record-architecture-decisions.md"
  echo "  + seed 0001(本项目采用 ADR-as-code)"
fi

# 生成索引
python3 "$ADR/scripts/gen-adr-index.py" "$ADR" || echo "  (装好 PyYAML 后跑 gen-adr-index.py 出索引)"

cat <<EOF

✓ 决策&设计记录标准已装入 $NAME(ADR-0026:diff + integral 一对)
  决策(diff,append-only):
  · schema: $ADR_REL/adr.schema.json · 模板 $ADR_REL/adr-template.md → 新决策复制为 NNNN-title.md
  · 索引:  $ADR_REL/README.md(gen-adr-index.py 自动生成)
  设计(integral,当前状态真相源,人工精选):
  · 索引:  $DESIGN_REL/README.md · 章节模板 $DESIGN_REL/design-chapter-template.md → 新章节从它复制
  · schema: $ADR_REL/design-doc.schema.json
  产品(PRD = 产品真相的根,present 时才校验 —— 不预铺空目录):
  · 出新 PRD → 落 docs/product/P-NNNN-slug.md(从 $ADR_REL/product-doc-template.md 复制);ADR 用 prd_ref: ["P-NNNN"] 回指作"为什么"锚点
  · schema: $ADR_REL/product-doc.schema.json(已装好,docs/product/ 一出现即生效)
  调研(de-anchored 档案,present 时才校验 —— 不预铺空目录,涌现才有):
  · 出新调研 → 落 docs/research/(从 one-creator/idp-standards/records/templates/knowledge/research-doc.md 复制),首行必带去锚定 banner
  · schema: $ADR_REL/research-doc.schema.json(已装好,docs/research/ 一出现即生效)
  校验(同一道 CI 门,只守形):$ADR_REL/scripts/validate-adr.py(.github/workflows/adr-validate.yml,ADR/设计 frontmatter+编号+状态链+指针存在 + 调研档 banner;design_refs↔adrs 回指为 warning 非阻塞)
下一步:纳入项目 git;架构类任务 DoD=附 ADR + 同 PR 更新它 design_refs 的设计章节;merge 人工门检查两者都在。
EOF
