---
name: write-design-doc
description: 当一次决策改变了系统现状(或现状漂移于代码)时,用本 skill 把"系统现在怎么设计的"就地写/更新进项目 docs/design/<chapter>.md(integral 单一真相源,符合 one-creator 记录标准 design-doc frontmatter),引代码锚点 file:line,刷 last_reconciled,并接上 ADR↔章节 provenance。architect 拥有。设计文档是积分(现状)、ADR 是微分(为什么)——别在 ADR 里冒充现状。
version: 1.1.0
license: MIT
metadata:
  hermes:
    tags: [design-doc, architecture, records, integral, single-source-of-truth]
---

# write-design-doc

把"系统某一面的当前状态"写/更新进 `docs/design/`(integral,**唯一现状真相源**)。
标准 = one-creator Project documents(schema:`docs/adr/design-doc.schema.json`;章节模板:`docs/design/design-chapter-template.md`,由 `project/documents/materialize/install-project-documents.sh` 装入项目)。

> **设计文档是积分(HEAD,现状),ADR 是微分(当时为什么)。** 一堆 ADR(含被 supersede 的)拼不出连贯现状,所以设计文档**人工精选维护**、永远最新;推理"系统现在怎样"从这里出发,不从 ADR 堆出发(去锚定,idp-standards-layer §4)。

## 何时用(触发线索)
- 一次决策(ADR)**改变了系统现状** → 同 PR 把现状写进对应 `docs/design/` 章节(ADR 的 `design_refs` 指向它);
- 发现某章节**漂移于代码**(`last_reconciled` 久远、结论与代码不符)→ 就地校准;
- 新增一个系统面(目前没有章节覆盖)→ 从 `design-chapter-template.md` 起新章。

## 步骤
1. **先查户口(ADR 0057 · 防会话边界=文档边界)**:动笔前先读 `docs/design/README.md` 的**生成索引**(= canon 注册表)。判定这次现状变化落在哪个抽象域:
   - **同域已有 canonical**(某篇持 `canon: <域>`)→ **默认外科手术改写它**(就地 update + 刷 `last_reconciled`),**不新开第二篇讲同一面**。这是绝大多数情况。
   - **确需新开篇** → frontmatter **必须显式声明关系**:附属既有域填 `canon_ref: <域>`;开一个新域填 `canon: <新域 slug>`(该域从此认你);取代旧篇填 ADR 侧 supersede + 旧篇 `status: superseded`(同 PR 删或搬 research/)。**无关系声明的新 design 文档 = validator 红。**
   - 新建走 `cp docs/design/design-chapter-template.md docs/design/<stem>.md`(索引自动生成,不用手登记)。
2. **填/校 frontmatter**(合 design-doc schema,`status` 必填):`doc: design`、`title`、`status: draft|current`(在写=draft,现状真相=current;**done/superseded 不许留 design/**)、`summary: "<一句话,供索引>"`、`canon`/`canon_ref`(见步 1)、`adrs: [<塑造本章的 ADR 号>]`、`last_reconciled: <今天>`。
3. **写"当前设计"**:系统这一面**现在**怎么设计的 + 为什么这样;**引代码锚点 `path:line`** 让结论可追到地面真相。**别写决策辩论**(那是 ADR)、**别写 how-to 操作手册**(那是 README/handbook)。**实现前的目标态设计**(还没代码可锚):明确标注占位 `<虚构/目标态,落地时填 file:line>`,别假装有锚点。
4. **写"关键不变量 / 边界"**:这一面必须始终成立的约束(越界即 bug)。
5. **接 provenance(若由某 ADR 触发)**:在本章 `adrs:` 里加上那篇 ADR 号;那篇 ADR 的 `design_refs` 里加本章 stem。(CI 形检:`design_refs` 指向的章节必须存在;"章节是否回指"是 warning 非阻塞——idp-standards-layer §4.2。)
6. **刷 `last_reconciled`** 为今天;**重生成索引 + 自检**:`python3 docs/adr/scripts/gen-design-index.py docs/design`(章节表是 frontmatter 投影,改完必刷,CI 守 diff)+ `python3 docs/adr/scripts/validate-adr.py docs/adr` 通过。

## 纪律
- **单一真相经 canon 注册,不靠 prose 自称**(ADR 0057):真相源身份 = frontmatter `canon` 字段(机检唯一性),**不是正文写"本章 = 单一真相源"**。一个抽象域恰好一篇 `status: current` 的 canonical;想自立门户在 CI 撞墙。
- **计划类文档会退役**:执行计划/落地方案完成后 flip `status: done` 并**同 PR 删除或搬 research/**(done/superseded 滞留 design/ = validator 红)。历史在 git,不靠留着旧计划当记录。
- **单一真相(DRY-for-docs)**:一个事实只活一处。某面有新取舍 → **就地更新本章**,别新开第二处讲同一面;子系统 README 涉及架构真相**不复述、改持指针**(`<!-- design-ref: <stem> -->`)。
- **现状 vs 为什么 vs 怎么操作**:现状→design(本 skill);为什么→ADR(`write-adr-from-decision`);怎么操作→README/handbook。
- **漂移的设计文档比没有更糟**(假信心):`last_reconciled` + 代码锚点两条焊死,过期就地校准并标日期。
- **integral 人工精选**:设计文档**不由 ADR 生成**;机制只保证 schema + provenance + 漂移纪律。
