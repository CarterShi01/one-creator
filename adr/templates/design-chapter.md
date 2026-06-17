---
doc: design                       # 普通章节(体系索引 README.md 才用 design-index)
title: "<章节标题> — 一句话说清这章讲系统的哪一面"
adrs: []                          # 塑造本章的 ADR(4 位编号);被 accepted ADR 的 design_refs 指向时必回指
last_reconciled: "YYYY-MM-DD"     # 本章上次与代码对齐的日期
---

# <章节标题>

> **本章 = 系统某一面的当前状态(单一真相源)。** "为什么这么决定"的历史在 ADR(`docs/adr/`,过期的已加 banner);
> "实际怎么跑"以代码为准(本章各处引 file:line)。

## 当前设计

<系统这一面**现在**怎么设计的 + 为什么这样。引代码锚点 `path:line` 让结论可追到地面真相。
别写决策辩论(那是 ADR 的活)、别写操作手册(那是 handbook 的活)。>

## 关键不变量 / 边界

- <这一面必须始终成立的约束;越界即 bug。>

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
