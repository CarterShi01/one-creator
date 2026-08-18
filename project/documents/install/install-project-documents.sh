#!/usr/bin/env bash
# install-project-documents —— 把 Project/WorkItem 文档标准装进一个项目 repo。
# Project owns durable document standards; WorkItem owns single-period documents.
#
# 用法:project/documents/install/install-project-documents.sh <项目repo路径> [项目名] [ADR目录=docs/adr]
# env:  OC_STRICT=1 装 strict CI(顶层缺 ops frontmatter 即红;默认 0=宽松 warn,存量清完再收紧)
#
# 装两面一协议(ADR-0026 diff+integral 一对;ADR-0061 工作面):
#   长期档 tier2(决策 diff)→ <项目>/<ADR目录>/{全部 *.schema.json, adr-template.md, [seed], scripts/, README.md}
#   知识面(设计 integral)→ <项目>/docs/design/{README.md 体系索引, design-chapter-template.md}
#   工作面(ADR 0081)→ <项目>/<ADR目录>/templates/work/{spec,plan,acceptance,report}.md + artifact-index.yaml;
#     docs/work/ 不预铺——已有 WorkItem 由 create-workitem-context.py 按需物化 Project × WorkItem Context
#   CI → <项目>/.github/workflows/adr-validate.yml(校验全部记录类,路径跟随,strict 可参数化)
# 不覆盖已存在的 ADR / 设计索引;模板/schema/scripts/CI 幂等刷新。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"             # project/documents/install
ROOT="$(cd "$HERE/../../.." && pwd)"
DOCS_CORE="$ROOT/project/documents/schemas"
DOCS_TPL="$ROOT/project/documents/templates"
DOCS_OPS="$ROOT/project/documents/ops"
WI_CORE="$ROOT/project/workitem/core"                     # 工作面 schema
WI_TPL="$ROOT/project/workitem/templates"                 # 单期档模板(single)
WI_OPS="$ROOT/project/workitem/workitem-ops"               # 工作面索引 / 迁移红绿例
WI_REPAIR="$ROOT/project/workitem/workitem-ops"            # WorkItem 文档确定性修复工具
CI="$HERE/ci"                                      # CI 模板(跨 Project/WorkItem)
PROJ="${1:?用法: install-project-documents.sh <项目repo路径> [项目名] [ADR目录]}"
NAME="${2:-$(basename "$PROJ")}"
ADR_REL="${3:-docs/adr}"                            # 项目内 ADR 目录(适配已有 docs/decisions 等)
DESIGN_REL="$(dirname "$ADR_REL")/design"           # 设计文档目录(ADR 目录的同级 design/)
[ -d "$PROJ" ] || { echo "✗ 项目目录不存在: $PROJ"; exit 1; }

ADR="$PROJ/$ADR_REL"
mkdir -p "$ADR/scripts" "$PROJ/.github/workflows"

# 标准件(幂等刷新)。cp 清单必须覆盖 CI/validator 引用的每一个文件——
# 教训:0057 曾只加 CI 引用没加 cp,新装项目 CI 必红(ADR 0061 ⑧ 顺修)。
cp "$DOCS_CORE/adr.schema.json"          "$ADR/adr.schema.json"
cp "$DOCS_CORE/design-doc.schema.json"   "$ADR/design-doc.schema.json"   # 设计文档 schema(validator 从 ../ 找)
cp "$DOCS_CORE/research-doc.schema.json" "$ADR/research-doc.schema.json"  # 调研档 schema(docs/research/ present 时才校验)
cp "$DOCS_CORE/product-doc.schema.json"  "$ADR/product-doc.schema.json"   # 产品记录(PRD)schema(docs/product/ present 时才校验,prd_ref 锚点)
cp "$DOCS_CORE/ops-doc.schema.json"      "$ADR/ops-doc.schema.json"       # 顶层 runbook/reference schema(0057;曾漏拷)
cp "$ROOT/project/documents/design-branches.yaml" "$ADR/design-branches.yaml"   # 设计树七枝干声明源(G1/G2 归属闸)
cp "$ROOT/project/documents/design-budget.json"   "$ADR/design-budget.json"     # 设计文档预算棘轮(G5)
cp "$WI_CORE/work-doc.schema.json"       "$ADR/work-doc.schema.json"      # 工作面 schema(ADR 0061;docs/work/ present 时才校验)
OLD_CONTEXT_REGISTRY="context-""registry.yaml"
rm -f "$ADR/$OLD_CONTEXT_REGISTRY" "$ADR/genres.yaml"                    # M6:旧 registry 文件退役,清掉安装残留
cp "$DOCS_TPL/durable/adr-template.md"     "$ADR/adr-template.md"
cp "$DOCS_TPL/durable/product-doc.md"      "$ADR/product-doc-template.md"     # PRD 模板(basename 带 template → validator 跳过)
cp "$DOCS_OPS/validate-adr.py"           "$ADR/scripts/validate-adr.py"
cp "$DOCS_OPS/gen-adr-index.py"          "$ADR/scripts/gen-adr-index.py"
cp "$DOCS_OPS/gen-design-index.py"       "$ADR/scripts/gen-design-index.py"       # CI 引用(0057;曾漏拷)
cp "$DOCS_OPS/selftest_doc_lifecycle.py" "$ADR/scripts/selftest_doc_lifecycle.py" # CI 引用(0057;曾漏拷)
cp "$DOCS_OPS/check_newcomer_acceptance.py" "$ADR/scripts/check_newcomer_acceptance.py" # G8 新人验收闸(CI 引用)
cp "$WI_OPS/selftest_workitem_docs.py"   "$ADR/scripts/selftest_workitem_docs.py" # WorkItem 文档迁移红绿例
cp "$WI_OPS/gen-work-index.py"           "$ADR/scripts/gen-work-index.py"         # 工作面索引(ADR 0061)
cp "$WI_REPAIR/create_context.py"        "$ADR/scripts/create-workitem-context.py" # WorkItem Context scaffold
chmod +x "$ADR/scripts/"*.py
# 工作面模板(目录带 templates → validator 不扫;新路径不再分发 tasks.md)
# ⚠️ 源侧目录是 templates/single/(tier 1),但**装到项目侧仍叫 templates/work/** ——
#    项目侧 runtime 路径与文件名不改名(ADR 0049 D1)。源侧表达新模型,项目侧保持稳定。
mkdir -p "$ADR/templates/work"
cp "$WI_TPL/single/"*.md "$ADR/templates/work/"
cp "$WI_TPL/single/"*.yaml "$ADR/templates/work/"
rm -f "$ADR/templates/work/tasks.md"
# CI:路径跟随 ADR/设计目录(默认 docs/adr + docs/design;项目自定义则替换);strict 参数化(默认宽松)
sed "s#docs/adr#$ADR_REL#g; s#docs/design#$DESIGN_REL#g; s#__OC_STRICT__#${OC_STRICT:-0}#g" \
  "$CI/adr-validate.yml" > "$PROJ/.github/workflows/adr-validate.yml"

# ── 设计文档(integral 半边)scaffold —— ADR 是 diff、设计文档是积分,同一标准管(ADR-0026)──
DESIGN="$PROJ/$DESIGN_REL"
mkdir -p "$DESIGN"
# 章节模板(幂等刷新;basename 带 "template" → validator 跳过,不当真章节)
cp "$DOCS_TPL/durable/design-chapter.md"  "$DESIGN/design-chapter-template.md"
# 体系索引 README(只在【没有】时落,不覆盖项目已有索引);<PROJECT> 与日期就地替换
if [ ! -f "$DESIGN/README.md" ]; then
  sed "s/<PROJECT>/$NAME/g; s/YYYY-MM-DD/$(date +%F)/g" "$DOCS_TPL/durable/design-index.md" > "$DESIGN/README.md"
  echo "  + $DESIGN_REL/README.md(设计文档体系索引种子)"
fi

# seed ADR(只在目录里【没有任何 .md 决策】时落,避免覆盖项目已有决策/既有 dNN 约定)
if ! ls "$ADR"/*.md >/dev/null 2>&1 || [ -z "$(ls "$ADR"/*.md 2>/dev/null | grep -viE '(README|template)')" ]; then
  sed "s/<PROJECT>/$NAME/g" "$DOCS_TPL/durable/seed-0001-record-architecture-decisions.md" \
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
  · 出新调研 → 落 docs/research/(从 one-creator/project/documents/templates/durable/research-doc.md 复制),首行必带去锚定 banner
  · schema: $ADR_REL/research-doc.schema.json(已装好,docs/research/ 一出现即生效)
  工作面(ADR 0081,Project × WorkItem 共享 Context;present 时才校验 —— 不预铺空目录):
  · WorkItem 已创建 → $ADR_REL/scripts/create-workitem-context.py . workitem://<project>/<id> <slug>
  · 目录 docs/work/<workitem-id>-<slug>/{context,outputs,reports}+artifact-index.yaml;模板在 $ADR_REL/templates/work/
  · tasks.md 已退役;Task/DAG/Run 只在 Hermes Card/task_links/task_runs
  · 生命周期 draft→approved→in-progress→done→integrated;done 必带 harvest(积分边);integrated 滞留即红
  · 索引:gen-work-index.py docs/work(CI 守 diff);文种与 harvest 闭集来自 WorkItem owner registry
  校验(同一道 CI 门,只守形):$ADR_REL/scripts/validate-adr.py(.github/workflows/adr-validate.yml,全部记录类;strict=${OC_STRICT:-0},存量清完后可改 1 收紧)
下一步:纳入项目 git;架构类任务 DoD=附 ADR + 同 PR 更新它 design_refs 的设计章节;merge 人工门检查两者都在。
EOF
