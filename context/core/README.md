# `context/core/` —— records 承载的声明层(全局标准 → install 成项目机制)

> 🧭 **两次正名史**:2026-06-24 `adr/` → `records/`(它管四类记录,ADR 只是一类;ADR 0049 D1);
> 2026-07-30 `idp-standards/records/` → **`context/`**(ADR 0080:records 被**收编为 Context 的一个承载**,
> 名字不变、海拔变)。项目内 runtime 目录 `docs/adr/` **两次都不改名**。
> 横切面定位见 [`../../docs/design/context-plane.md`](../../docs/design/context-plane.md);
> records 本身的机制真相源仍是 [`../../docs/design/idp-standards-layer.md`](../../docs/design/idp-standards-layer.md) §3/§10/§11。

> **"项目里决策与设计怎么记/怎么校验"的机制与标准住这一处**(声明 + 版本化);各项目 `docs/adr/*.md` + `docs/design/*.md` 是 install 后的 **runtime**(项目粒度的实际记录,随该项目 git 走)。
> 本标准的真义不是"一个 ADR 工具",而是 **"项目知识的归位 + 去锚定纪律"**:**铁律 = 现状只有一个真相源(`docs/design/` + 代码),其余全是历史、带 banner、不当 live 约束。** 机器据此守**四类工件**(都靠同一 validator + CI):
> · **产品 / 根**:`docs/product/`(产品真相的根 = 题:做什么·为谁·解决什么;一 PRD 一文件 `P-NNNN`;schema+CI,present 时才校验,idp-standards-layer §3.1)
> · **现状 / integral**:`docs/design/`(唯一真相源,人工精选、永远最新;schema+CI,ADR-0026)
> · **决策 / diff**:`docs/adr/`(不可变 append-only,去锚定档案;schema+CI+自动 banner,ADR-0023;`prd_ref` 回指产品根作"为什么"锚点)
> · **调研 / 去锚定档案**:`docs/research/`(探索快照,无权威;banner-lint+CI,present 时才校验,ADR-0027/0028)
>
> 轴看法:`product` 是"题"的根(integral),`design↔adr` 是"解"的 integral/diff 两视图(ADR 用 `prd_ref` 把解锚回题),`research` 与 `adr` 同属"去锚定档案"。模块名 `records` 是准确上位词(ADR 全称 …Decision **Records**)。
> 范式与 [`../team/`](../team/) 同构:`team/` 装进 hermes-home;`records/` 装进项目 repo。
> 设计与全局认知:[`../docs/adr-as-code.md`](../docs/adr-as-code.md)。

> ⚠️ **ADR 是按需查的决策档案,不是推理上下文(ADR-0023)。** 推理现状/下一步从 `docs/design/`(当前状态真相源)出发,**别把 ADR 堆当 live 约束喂 LLM**(过期决策会锚定、压住更好的新想法)。ADR 已**轻量化**:必填只剩 `id/title/status/date` + 一句话 `decision`/`why`;退役改廉价(`status: superseded` + `superseded_note` 一行去向);去掉总误报的 supersede 双向 CI。过期 ADR 自动加"历史·不代表现行"banner。

## 是什么
ADR-as-code:**决策与代码同 repo、同 PR 评审、CI 强制、状态机演化**。本仓把它标准化成:
- **frontmatter schema**(`adr.schema.json` 等,同目录)= MADR 结构 + **Agent Decision Record(AgDR)provenance**(`agent/model/session/trigger/deciders`);
- **轻量 validator + index 生成器**(`../context-ops/`,任意 CI/pre-commit 可跑);
- **CI 门**(`../materialize/ci/adr-validate.yml`)。

## 目录(声明层 —— ADR 0080 后散在 context/ 下的四处)
```
context/
  core/                        ← **本目录**:声明 + schema
    README.md                  ← 本文:records 承载的机制与标准
    context-registry.yaml      ← **Context 注册表**(ADR 0086:carriers+genres 合并;
                                  templates 访问层 + entries 条目层,按持久度 tier 组织)
    context-registry.schema.json ← 注册表 schema(出生控制:新字段/新取值先改它)
    product-doc.schema.json    ← 产品记录 PRD(根/题)frontmatter Schema(idp-standards-layer §3.1)
    adr.schema.json            ← ADR(diff)frontmatter JSON Schema(标准的心脏;含 prd_ref 产品锚点)
    design-doc.schema.json     ← 设计文档(integral)frontmatter Schema(ADR-0026)
    research-doc.schema.json   ← 调研档(去锚定档案)frontmatter Schema(ADR-0028)
    ops-doc.schema.json        ← 顶层 runbook/reference Schema(ADR-0057)
    work-doc.schema.json       ← 单期档 Schema(ADR-0061;tier 1)
  materialize/templates/
    durable/product-doc.md     ← tier 2 长期档模板。新 PRD 从它复制(install 落为 product-doc-template.md)
    durable/adr-template.md    ← 新决策从它复制
    durable/seed-0001-*.md     ← install 落进新项目的种子 ADR
    durable/design-index.md    ← docs/design/README.md 体系索引种子(ADR-0026)
    durable/design-chapter.md  ← 新设计章节从它复制(install 落为 design-chapter-template.md)
    durable/research-doc.md    ← 新调研档从它复制(首行必带去锚定 banner;ADR-0028)
    single/{spec,plan,acceptance,report}.md + artifact-index.yaml
                               ← tier 1 单期档模板(ADR 0081)
                                  ⚠️ install 落到项目侧仍叫 <ADR>/templates/work/(ADR 0049 D1)
  materialize/install/
    install-context.sh         ← 装进项目 repo(单向 context/ → 项目;scaffold docs/adr/ + docs/design/)
    install-records.sh         ← 旧名转发壳(过渡期)
  materialize/ci/adr-validate.yml ← 落进项目 .github/workflows/ 的校验门
  context-ops/
    validate_registry.py       ← 注册表形检 + 11 条不变量红绿例(取代 validate_carriers.py)
    validate-adr.py            ← 校验全部记录类 frontmatter + 编号/状态链 + prd_ref 形检 + design_refs 指针存在 + 调研档 banner + 单期档六条
    gen-{adr,design,work}-index.py ← 生成三份索引(产品/调研人工精选,不生成)
    create-workitem-context.py ← 从已存在的 workitem:// ref 幂等物化共享 Context 目录
    selftest_doc_lifecycle.py  ← 生命周期规则红绿例
    selftest_workitem_docs.py  ← WorkItem ref/legacy card/tasks 退役/嵌套索引/scaffold 红绿例
  reference/README.md          ← vendored 开源参考(借心智)
  reference/skills/            ← vendored 业界 ADR/PRD 写作 skill(**冻结快照**,非活参考)
```

## 生命周期(状态机)
`proposed → accepted → (superseded | deprecated | rejected)`。**永不删**:被取代就新写一份、回链旧的(`supersedes`/`superseded_by`)→ 演化链可追溯。

## 用法
```bash
# 给某项目装上标准(install→runtime;一次落两半 docs/adr/ + docs/design/):
context/materialize/install/install-context.sh ../../oc-hands-workspace/monge-ai monge-ai
# 项目里新决策(diff):
cp docs/adr/adr-template.md docs/adr/0007-xxx.md   # 改 frontmatter + 正文;accept 时同 PR 更新 design_refs 章节
# 项目里新设计章节 / 更新现状(integral,人工精选):
cp docs/design/design-chapter-template.md docs/design/xxx.md   # 改 frontmatter(doc/title/adrs)+ 正文
python3 docs/adr/scripts/validate-adr.py docs/adr  # 校验两半 + 双向 provenance
python3 docs/adr/scripts/gen-adr-index.py docs/adr # 刷 ADR 索引(设计文档不生成)
```

## README ↔ 设计文档 治理(ADR-0030)
散落各目录的 **README** 与 `docs/design/` 不是"留哪个"的竞品,而是两条正交轴的分工(Diátaxis):
- **README(每目录)= 局部操作面**:是什么 / 怎么跑·开发 / 里面有啥(reference+how-to);**涉及架构真相不复述、改持指针**。
- **设计文档 = 系统级解释**:架构怎么设计/为什么(explanation),唯一真相源。
- **铁律(单一真相)**:一个事实只活一处。子系统 README 顶部带一行 `🧭 架构/现状见 docs/design/<chapter>` + **机读标记 `<!-- design-ref: <stem> -->`**;`validate-adr.py` **opt-in 校验**该标记指向的设计章节存在(指针不悬空)。design 章节不写 how-to。

## 三层各归其位(别混)
- **现场各角色意见 / 每次 event** → Hermes Kanban 卡 + 评论(机器层,`task_events/runs/comments`,原生)。
- **耐久"为什么+结论"(决策增量,append-only)** → 项目 `docs/adr/*.md`(本标准),frontmatter `kanban` 回链卡。
- **"系统现在怎么设计的"(当前状态整合,HEAD)** → `docs/design/*.md`(设计文档,ADR-0022)。**ADR 是 diff,设计文档是积分**;别去读 N 篇 ADR 拼现状,读设计文档。
- **谁拍板** → ADR 的 `deciders/consulted/informed` 字段(不按角色分目录)。

## ADR ↔ 设计文档 provenance(ADR-0022)
ADR frontmatter `design_refs: [<docs/design/ 章节 stem>]`(本决策改了哪些章节)⟷ 章节 frontmatter `adrs: [<id>]`(本章由哪些 ADR 塑造)。`validate-adr.py` **双向校验**(复用 supersede 链同款不变式):accepted ADR 的 design_refs 章节必存在且 adrs 回指本 ADR(否则红=accept 却没更文档),章节 adrs 必是真 ADR。→ **accept 一篇 ADR 的 PR 必须同时更新它 design_refs 的章节。** design_refs 对存量 ADR 可选,对新 accepted ADR 是约定。

## 与 HITL 蓝图的接点
架构类卡 **DoD = 附一份 ADR**;**merge 人工门**检查 ADR 在不在(见 [`../docs/hitl-governance.md`](../docs/hitl-governance.md))。CI validator 是事前自动门,merge 人工是最后兜底。

## 脑侧(谁产 ADR —— 跨层引用,不在本目录)
**本目录是「标准/产物规范」(→ 装到项目 repo);「谁来产」是角色能力,声明在 [`../team/skills/write-adr-from-decision.md`](../team/skills/write-adr-from-decision.md)(→ 装到 hermes-home 的 architect profile)。两层、两个 install→runtime 目标,刻意分开,靠本节互链。**

`write-adr-from-decision` skill 按本 schema 产 ADR:读 kanban 卡 + 各角色评论 → 蒸馏 → 填 MADR + AgDR provenance frontmatter → 校验 → 回链卡号。架构类卡 DoD = 附 ADR(见 [`../docs/hitl-governance.md`](../docs/hitl-governance.md))。
