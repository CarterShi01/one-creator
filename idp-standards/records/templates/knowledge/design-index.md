---
doc: design-index
title: "<PROJECT> 设计文档体系 — 当前状态单一真相源 + ADR↔章节 provenance"
status: current
adrs: []
last_reconciled: "YYYY-MM-DD"
---

# <PROJECT> 设计文档(`docs/design/`)

> **这里是本项目当前状态的单一真相源。** 想知道"系统现在怎么设计的" → 读这里,**不用读一摞 ADR**。

## 三层真相(别混)

| 工件 | 是什么 | 生命周期 | 回答 | 类比 |
|---|---|---|---|---|
| **代码** | 行为的地面真相 | 持续 | 系统**实际**怎么跑 | 运行态 |
| **设计文档**(本目录) | 当前状态的**精选整合** | 持续编辑、永远最新 | 系统**现在**怎么设计的(+为什么) | `git` 工作树 HEAD |
| **ADR**(`docs/adr/`) | 一次决策的**不可变增量** | append-only,定稿不改(只 supersede) | **当时**为什么这么决定 | `git log` |

**ADR 是 diff,设计文档是积分(HEAD)。** ADR 喂设计文档、**不生成**它——一堆决策增量(含被 supersede 的)拼不出连贯的当前状态,所以设计文档**人工精选维护**,机制只保证"纪律 + 一致性",不是生成器。

## 章节(chapters)

| 文件 | 内容 | 主 ADR |
|---|---|---|
| _(从 `design-chapter-template.md` 复制起新章节)_ | | |

## 机制:ADR 怎么指导设计文档更新(ADR-0022)

**双向 provenance 链路 + CI 不变量(`idp-standards/records/scripts/validate-adr.py` 守):**

1. **ADR frontmatter** 加 `design_refs: [<章节文件名 stem>]` —— 这篇 ADR 改了哪些设计章节。
2. **设计章节 frontmatter** 加 `adrs: [<adr-id>]` —— 这章由哪些 ADR 塑造。
3. **CI 双向校验**:
   - 正向:每篇 **`accepted`** ADR 的 `design_refs` 章节**必须存在**,且该章节 `adrs` **必须回指这篇 ADR**(否则 = accept 却没更新文档 = CI 红)。
   - 反向:每个章节 `adrs` 里的 id **必须是真 ADR**(防笔误)。
   - 章节 frontmatter 本身合 `design-doc.schema.json`(`doc`/`title`/`adrs`/`last_reconciled`)。

**纪律**:一篇 ADR 进 `accepted` 的那个 PR,**必须同时更新它 `design_refs` 的章节**。

## ⚠️ 去锚定:ADR 是档案,不是推理上下文(ADR-0023)

**推理现状/下一步,从 `docs/design/`(本目录)出发,不从 ADR 堆出发。** ADR 是**按需查的决策档案**——只在你明确问"当年为什么这么定"时才翻。把整摞 ADR 当 live 约束喂给 LLM = **锚定**(过期决策拽你捍卫旧架构、压住更好的新想法)。过期 ADR 自动加"历史·不代表现行"banner。

## 命根子:别让真相源变质

- **代码锚点(file:line)**:每章引代码位置,让"当前状态"可追到地面真相。
- **`last_reconciled`**:每章标上次和代码对齐的日期;旧结论过时**就地更新并标新日期**。漂移的设计文档比没有更糟(假信心)。

---
*维护:每理清一条新功能/设计取舍 → 更新对应章节;每 accept 一篇带 `design_refs` 的 ADR → 更新它指向的章节(CI 守)。*
