# `adr/` —— 决策标准化(ADR-as-code,全局标准 → install 成项目机制)

> **"项目里 ADR 怎么管"的机制与标准住这一处**(声明 + 版本化);各项目 `docs/adr/*.md` 是 install 后的 **runtime**(项目粒度的实际决策,随该项目 git 走)。
> 范式与 [`../team/`](../team/) 同构:`team/` 装进 hermes-home;`adr/` 装进项目 repo。
> 设计与全局认知:[`../docs/adr-as-code.md`](../docs/adr-as-code.md)。

> ⚠️ **ADR 是按需查的决策档案,不是推理上下文(ADR-0023)。** 推理现状/下一步从 `docs/design/`(当前状态真相源)出发,**别把 ADR 堆当 live 约束喂 LLM**(过期决策会锚定、压住更好的新想法)。ADR 已**轻量化**:必填只剩 `id/title/status/date` + 一句话 `decision`/`why`;退役改廉价(`status: superseded` + `superseded_note` 一行去向);去掉总误报的 supersede 双向 CI。过期 ADR 自动加"历史·不代表现行"banner。

## 是什么
ADR-as-code:**决策与代码同 repo、同 PR 评审、CI 强制、状态机演化**。本仓把它标准化成:
- **frontmatter schema**(`schema/adr.schema.json`)= MADR 结构 + **Agent Decision Record(AgDR)provenance**(`agent/model/session/trigger/deciders`);
- **轻量 validator + index 生成器**(`scripts/`,任意 CI/pre-commit 可跑);
- **CI 门**(`ci/adr-validate.yml`)。

## 目录(声明层)
```
adr/
  README.md         ← 本文:机制与标准
  schema/adr.schema.json     ← frontmatter JSON Schema(标准的心脏)
  templates/
    adr-template.md          ← 新决策从它复制
    seed-0001-*.md           ← install 落进新项目的种子 ADR
  scripts/
    install-adr.sh           ← 装进项目 repo(单向 adr/ → 项目)
    validate-adr.py          ← 校验 frontmatter(schema)+ 编号/状态链
    gen-adr-index.py         ← 生成 docs/adr/README.md 决策索引
  ci/adr-validate.yml        ← 落进项目 .github/workflows/ 的校验门
  reference/README.md           ← vendored 开源参考(借心智)
```

## 生命周期(状态机)
`proposed → accepted → (superseded | deprecated | rejected)`。**永不删**:被取代就新写一份、回链旧的(`supersedes`/`superseded_by`)→ 演化链可追溯。

## 用法
```bash
# 给某项目装上标准(install→runtime):
adr/scripts/install-adr.sh ../../oc-hands-workspace/monge-ai monge-ai
# 项目里新决策:
cp docs/adr/adr-template.md docs/adr/0007-xxx.md   # 改 frontmatter + 正文
python3 docs/adr/scripts/validate-adr.py docs/adr  # 校验
python3 docs/adr/scripts/gen-adr-index.py docs/adr # 刷索引
```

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
