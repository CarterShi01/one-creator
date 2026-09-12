---
name: write-prd
description: 当一个主要功能/初始计划要从零散需求/对话/发现进入"可被决策与实现"的阶段时,用本 skill 把它蒸馏成一份符合 one-creator 记录标准(product-doc frontmatter + deanpeters 8 段正文)的耐久 PRD,落进项目 docs/product/P-NNNN-slug.md,作为"产品真相的根"——ADR 用 prd_ref 回指它当"为什么"的锚点。PM 拥有。轻量优先,先写执行摘要逼清晰。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [prd, product, requirements, records, pm]
---

# write-prd

把"零散需求 / 对话 / 发现"蒸馏成"耐久、可校验、被 ADR 锚定的 PRD(产品真相的根)"。
标准 = one-creator 文档标准(schema:`docs/adr/product-doc.schema.json`;模板:`docs/adr/product-doc-template.md`,由 `docs/adr/install/install-project-documents.sh` 装入项目)。方法蓝本来自 Team source registry 中固定 ref 的 `product-manager-skills`（Dean Peters 八阶段），执行规则已完整收录在本 Skill，不依赖本地上游 checkout。

> **本记录是"题"(产品真相),不是"解"。** 它定做什么·为谁·解决什么·怎么算成功;"怎么搭"在 `docs/design/`(integral)+ `docs/adr/`(decision)。**ADR 的 `prd_ref: ["P-NNNN"]` 回指本记录——这是"决策悬空"的根因补丁(idp-standards-layer §3.1):架构 agent 不再凭空发明"为什么",只能引一个 PM 拥有的稳定产品真相。**

## 何时用(触发线索)
- 一个**主要功能 / 新初始计划**要进入实现前,需求需要从对话/卡评论里固化成一份可对齐、可引用的真相;
- 某 ADR 要写 `prd_ref` 但指向的 `docs/product/P-NNNN` 还不存在(先用本 skill 立根,再写 ADR);
- **不要**为小 bug/琐碎功能写 PRD(deanpeters 反模式:overkill)——直接写卡/user story 即可。

## 步骤
1. **发现**(deanpeters Phase 2 输入):读卡 + 各角色评论 + 已有 discovery;逼出"谁 × 痛 × 价值",**无证据的痛标"待验证假设"**(向外取证 defer researcher)。
2. **取号 + 起文件**:看 `docs/product/` 现有最大 `P-NNNN` +1(零填充);`cp docs/adr/product-doc-template.md docs/product/P-NNNN-<slug>.md`。
3. **填 frontmatter**(轻量核心,合 product-doc schema):必填 `id`(`P-NNNN`)/`title`/`status`(proposed→accepted→shipped→…)/`date` + 一句话 `need`(谁×痛×价值)+ `outcome`(成功判据 current→goal);`owner: pm`。可选 `personas`/`success_metrics`/`adrs`(实现本 PRD 的决策号,反向 provenance)/`supersedes`/`tags`/`kanban`。
4. **填正文**(deanpeters 8 段,**轻量化**——每段几句,别写成 spec):① 执行摘要(先写逼清晰、最后润色)② 问题陈述(谁/什么/为什么疼/**证据**)③ 目标用户·画像·JTBD ④ 战略背景·为什么现在 ⑤ 方案概述(高层,**别钦定 UI**——那是 design 的活)⑥ 成功指标(主/次/护栏)⑦ 用户故事 + **Given/When/Then 验收**(可被 qa 直接测)⑧ 范围外(防蔓延)+ 依赖 + 风险 + 开问。
5. **退役走状态机**:取代旧 PRD → `supersedes` + 旧的改 `status: superseded` + `superseded_by`;**永不删**。
6. **自检**:`python3 docs/adr/scripts/validate-adr.py docs/adr` 通过。**注意**:命令指向 `docs/adr` 但 validator 会**自动发现同级 `docs/product/`** 并校验本 PRD(product 是 docs/adr 的 sibling);**需装 `jsonschema`** 才真正跑 product schema 形检(没装则跳过 PRD 的 enum/字段检查 → 误以为过)。校验后确认输出含本 PRD 文件被检过。
7. **回链**:看板卡评论写"需求见 P-NNNN";相关 ADR 的 `prd_ref` 填上本 id。

## 纪律
- **一 PRD 一文件**(`P-NNNN-slug.md`),与 ADR 对称,可被 `prd_ref` 精确引用。
- **轻量优先**:frontmatter 只放 `need`/`outcome` 一句话核心;长背景在正文 8 段,别硬填、别写 spec。
- **PM 拥有产品真相,founder 拍板**:PM 产清晰草稿 + 推荐,审美/优先级/砍范围最终归 founder(hitl-assistant)。
- **题 vs 解别越界**:PRD 写"做什么·为谁·为什么"(what/why),**不钦定"怎么实现"**(how→architect 的 ADR/design)。
- **现状真相源仍是 `docs/design/`**:PRD 是"题"的根,不是系统现状;别在 PRD 里写架构现状。
- 三层别混:现场需求澄清 → 看板卡评论;耐久"题" → `docs/product/`(本 skill);"解"的为什么/现状 → `docs/adr/` + `docs/design/`。
