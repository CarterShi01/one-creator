---
doc: design-index
title: "OC 设计文档体系 — 当前状态单一真相源 + ADR↔章节 provenance 机制"
adrs: ["0022"]
last_reconciled: "2026-06-15"
---

# OC 设计文档(`docs/design/`)

> **这里是 OC 当前状态的单一真相源。** 想知道"系统现在怎么设计的" → 读这里,**不用读 21 篇 ADR**。
> 由 ADR-0022 确立(机制见下)。

## 三层真相(别混)

| 工件 | 是什么 | 生命周期 | 回答 | 类比 |
|---|---|---|---|---|
| **代码** | 行为的地面真相 | 持续 | 系统**实际**怎么跑 | 运行态 |
| **设计文档**(本目录) | 当前状态的**精选整合** | 持续编辑、永远最新 | 系统**现在**怎么设计的(+为什么) | `git` 工作树 HEAD |
| **ADR**(`docs/adr/`) | 一次决策的**不可变增量** | append-only,定稿不改(只 supersede) | **当时**为什么这么决定 | `git log` |

**ADR 是 diff,设计文档是积分(HEAD)。** ADR 喂设计文档、**不生成**它——一堆决策增量(含被 supersede 的)拼不出连贯的当前状态,所以设计文档**人工精选维护**,机制只保证"纪律 + 一致性",不是生成器。

## 章节(chapters)

| 文件 | 内容 |
|---|---|
| [`system-model.md`](system-model.md) | 执行模型(模式1/2.a/2.b)· 卡 4 源头 vs 通用执行后端 · 借用 CC 大脑拆卡 · 控制面(persona/plan_commit)· 学习回流(reflux v2) |

> 章节会随系统增长拆分(multi-project / team / governance / deploy 等各成一章,Phase 1)。

## 机制:ADR 怎么指导设计文档更新(ADR-0022)

**双向 provenance 链路 + 一条 CI 不变量:**

1. **ADR frontmatter** 加 `design_refs: [<章节文件名 stem>]` —— 这篇 ADR 改了哪些设计章节(如 `design_refs: ["system-model"]`)。
2. **设计章节 frontmatter** 加 `adrs: [<adr-id>]` —— 这章由哪些 ADR 塑造(如 `adrs: ["0020", "0021"]`)。
3. **CI 双向校验**(`validate-adr.py`,复用 supersede 链同款不变式范式):
   - 正向:每篇 **`accepted`** ADR 的 `design_refs` 指向的章节**必须存在**,且该章节 `adrs` **必须回指这篇 ADR**。→ accept 一篇 ADR 却没更新对应章节 = **CI 红**(这就是"ADR 强制驱动设计文档更新")。
   - 反向:每个章节 `adrs` 里的 id **必须是真 ADR**(防 provenance 笔误)。

**纪律(写进 ADR-0022)**:一篇 ADR 进 `accepted` 的那个 PR,**必须同时更新它 `design_refs` 的章节**;`design_refs` 对存量 ADR 可选(不强制回填 21 篇),对新 accepted ADR 是约定。

## 不要混(Diátaxis)

- **设计文档**(本目录)= "系统怎么设计的"(Explanation + Reference)。
- **handbook**(`docs/handbook*`,未建)= "怎么用 / 怎么操作"(How-to / Tutorial)。
- **ADR**(`docs/adr/`)= "为什么这么决定"(Decision log)。

三者各管一摊;设计文档**不装**操作手册、**不装**决策辩论。

## 命根子:别让真相源变质

- **代码锚点(file:line)**:每章引代码位置,让"当前状态"可追到地面真相。
- **`last_reconciled`**:每章标上次和代码对齐的日期;旧结论过时**就地更新并标日期**。
- 漂移的设计文档比没有更糟(假信心)——这两条焊死。

---
*维护:每理清一条新功能/设计取舍 → 更新对应章节;每 accept 一篇带 `design_refs` 的 ADR → 更新它指向的章节(CI 守)。*
