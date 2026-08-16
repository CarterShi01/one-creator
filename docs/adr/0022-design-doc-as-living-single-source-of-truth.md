---
id: "0022"
title: "设计文档作为当前状态单一真相源 + ADR↔章节双向 provenance(docs/design/)"
status: accepted
date: 2026-06-15
deciders: [founder, architect]
consulted: [dev]
informed: [pm, qa]
tags: [meta, documentation, adr, design-doc, as-code, ci, consistency-invariant]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-15 设计文档机制 Phase 0 落地"
trigger: "创始人:ADR 只记每次决策(增量/历史),还缺一份像 Hermes 那样章节化、暴露给用户的『当前状态设计文档』,且要有机制让 ADR 指导它更新、它是现状唯一真相源"
supersedes: null
superseded_by: null
depends_on: ["0001"]
related_to: ["0017"]
design_refs: ["README"]
kanban: ""
---

# 0022. 设计文档作为当前状态单一真相源 + ADR↔章节双向 provenance

## Context and Problem Statement

`adr/` 已是成熟的 as-code 决策记录(schema + validator + index + CI),但 ADR 是**不可变的决策增量**(append-only,只 supersede 不改),回答"当时为什么"。要知道"系统**现在**怎么设计的",得读 21 篇 ADR 的累积——没人这么干。缺的是一份**当前状态的精选整合**:像 Hermes 那样章节化、可直接读的设计文档,且它必须是现状的**单一真相源**,不能和 ADR/代码漂移。

## Decision Drivers

- 三层真相要分清:**代码**(行为地面真相)/ **设计文档**(当前状态整合,HEAD)/ **ADR**(决策增量,git log)。
- glue-only / 复用既有 as-code:扩 `adr/` 的 schema+validator+CI,不另造系统。
- `consistency-invariants-as-ci-rules`(OC 既有范式):"两者必须一致"写成 CI 规则,漂移即红。
- 反过早复杂化:Phase 0 只立机制最小核心,生成器/agent reconcile 往后放。

## Considered Options

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)人工精选设计文档 + ADR↔章节双向 provenance + 1 条 CI 不变量** | 当前状态可直接读;ADR 强制驱动更新;复用 as-code | 需维护纪律(accept ADR 即更文档) |
| B 从 ADR 自动生成设计文档 | "单一源" | ❌ 决策增量(含被 supersede)拼不出连贯当前状态;伪一致 |
| C 只靠 ADR,不要设计文档 | 零新增 | 读 21 篇才知现状;无现状真相源 |

## Decision Outcome

选 **A**。落地(Phase 0):

1. **`docs/design/` = 当前状态单一真相源**(章节化)。种子 = `docs/design/2-interfaces/interfaces.md`(由系统核对文档正名迁入);索引 + 机制说明 = `docs/design/README.md`。**人工精选维护,ADR 喂它不生成它。**
2. **双向 provenance 链路**:ADR frontmatter 加 `design_refs: [<章节 stem>]`(本决策改了哪些章节);设计章节 frontmatter 加 `adrs: [<id>]`(本章由哪些 ADR 塑造)。
3. **一条 CI 不变量**(`validate-adr.py`,复用 supersede 链同款双向不变式):
   - 正向:每篇 **`accepted`** ADR 的 `design_refs` 章节**必存在**且其 `adrs` **回指本 ADR** → accept 却没更文档 = **红**。
   - 反向:每个章节 `adrs` 里的 id **必是真 ADR**(防笔误)。
4. **纪律**:accept 一篇 ADR 的 PR **必须同时更新它 `design_refs` 的章节**。`design_refs` 对存量 21 篇 ADR **可选**(不强制回填),对新 accepted ADR 是约定。
5. **Diátaxis 边界**:设计文档(Explanation+Reference)≠ handbook(How-to,未建)≠ ADR(Decision)。
6. **防变质**:章节引代码 file:line + `last_reconciled` 日期;漂移文档比没有更糟。

后续(本 ADR 不做):Phase 1 拆多章节文件 + accept-time helper 脚本;Phase 2 仅在纪律滑坡时加 agent 辅助 reconcile。

## Consequences

- **正**:现状有了可直读的单一真相源;ADR↔文档漂移即 CI 红;`adr/` as-code 自然延伸;本 ADR 自举(`design_refs: ["README"]` ↔ README `adrs: ["0022"]`)。
- **负 / 接受**:多一份要维护的文档 + 一道纪律(accept 即更新);Phase 0 是 file 粒度 provenance(章节粒度等 Phase 1 拆文件自然获得)。
- **不变量(验收)**:`validate-adr.py` 双向校验通过;`design_refs`/`adrs` schema 合法;存量 21 篇 ADR 不受影响(design_refs 可选)。

## Links

- 设计文档体系:`docs/design/README.md` · 种子章节:`docs/design/2-interfaces/interfaces.md`
- 机制代码:`idp-standards/records/schema/adr.schema.json`(+`docs/adr/` 运行态)· `idp-standards/records/scripts/validate-adr.py` 的 design_refs 双向块
- 依赖:ADR-0001(ADR 机制本身)· 关联:ADR-0017(as-code 治理)
