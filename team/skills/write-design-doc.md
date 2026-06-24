---
name: write-design-doc
description: 当一次决策改变了系统现状(或现状漂移于代码)时,用本 skill 把"系统现在怎么设计的"就地写/更新进项目 docs/design/<chapter>.md(integral 单一真相源,符合 one-creator 记录标准 design-doc frontmatter),引代码锚点 file:line,刷 last_reconciled,并接上 ADR↔章节 provenance。architect 拥有。设计文档是积分(现状)、ADR 是微分(为什么)——别在 ADR 里冒充现状。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [design-doc, architecture, records, integral, single-source-of-truth]
---

# write-design-doc

把"系统某一面的当前状态"写/更新进 `docs/design/`(integral,**唯一现状真相源**)。
标准 = one-creator `records/`(schema:`docs/adr/design-doc.schema.json`;章节模板:`docs/design/design-chapter-template.md`,由 `install-records.sh` 装入项目)。

> **设计文档是积分(HEAD,现状),ADR 是微分(当时为什么)。** 一堆 ADR(含被 supersede 的)拼不出连贯现状,所以设计文档**人工精选维护**、永远最新;推理"系统现在怎样"从这里出发,不从 ADR 堆出发(去锚定,idp-standards-layer §4)。

## 何时用(触发线索)
- 一次决策(ADR)**改变了系统现状** → 同 PR 把现状写进对应 `docs/design/` 章节(ADR 的 `design_refs` 指向它);
- 发现某章节**漂移于代码**(`last_reconciled` 久远、结论与代码不符)→ 就地校准;
- 新增一个系统面(目前没有章节覆盖)→ 从 `design-chapter-template.md` 起新章。

## 步骤
1. **定位章节**:这次现状变化属系统哪一面 → 找 `docs/design/README.md` 索引里对应章节;没有就 `cp docs/design/design-chapter-template.md docs/design/<stem>.md` 新建并登记进索引表。
2. **填/校 frontmatter**(合 design-doc schema):`doc: design`(索引 README 才用 `design-index`)、`title`、`adrs: [<塑造本章的 ADR 号>]`、`last_reconciled: <今天>`。
3. **写"当前设计"**:系统这一面**现在**怎么设计的 + 为什么这样;**引代码锚点 `path:line`** 让结论可追到地面真相。**别写决策辩论**(那是 ADR)、**别写 how-to 操作手册**(那是 README/handbook)。**实现前的目标态设计**(还没代码可锚):明确标注占位 `<虚构/目标态,落地时填 file:line>`,别假装有锚点。
4. **写"关键不变量 / 边界"**:这一面必须始终成立的约束(越界即 bug)。
5. **接 provenance(若由某 ADR 触发)**:在本章 `adrs:` 里加上那篇 ADR 号;那篇 ADR 的 `design_refs` 里加本章 stem。(CI 形检:`design_refs` 指向的章节必须存在;"章节是否回指"是 warning 非阻塞——idp-standards-layer §4.2。)
6. **刷 `last_reconciled`** 为今天;**自检** `python3 docs/adr/scripts/validate-adr.py docs/adr` 通过。

## 纪律
- **单一真相(DRY-for-docs)**:一个事实只活一处。某面有新取舍 → **就地更新本章**,别新开第二处讲同一面;子系统 README 涉及架构真相**不复述、改持指针**(`<!-- design-ref: <stem> -->`)。
- **现状 vs 为什么 vs 怎么操作**:现状→design(本 skill);为什么→ADR(`write-adr-from-decision`);怎么操作→README/handbook。
- **漂移的设计文档比没有更糟**(假信心):`last_reconciled` + 代码锚点两条焊死,过期就地校准并标日期。
- **integral 人工精选**:设计文档**不由 ADR 生成**;机制只保证 schema + provenance + 漂移纪律。
