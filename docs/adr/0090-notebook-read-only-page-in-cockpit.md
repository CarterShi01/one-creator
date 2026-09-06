---
id: "0090"
title: "notebook 在座舱有自己的页面 —— 只读浏览面,推翻「它没有页面」;`recall_notebook` 进 Panel 面但 founder-only"
status: superseded
date: 2026-08-04
deciders: [founder, architect]
tags: [notebook, cockpit, surface, panel, read-only, obsidian, exposure]
decision: "推翻 `action-plane.md §8.1` 与 `cockpit/contract/notebook.ts` 的「notebook 不是第六个域,**它没有自己的页面**」以及「❌ 把 `learning.notebook` 全量索引铺成列表页」两条裁决,给 notebook 一个**只读**的座舱页面。①【判据】旧裁决的论据是「Obsidian 已是最佳编辑器」——那论证的是**编辑**,不是**浏览**;而现有的 `recall_notebook`/`notebook_capture` 都是**给 agent 的接口**(检索带引用、结构化 capture),**没有任何一条覆盖『人打开看原文』**。带宽担忧(『无界内容灌进有界带宽』)靠**分页 + 搜索 + 默认折叠**解决,不靠『不给页面』。②【只读】本 ADR **只开读**:列索引 + 搜索 + 看原文。**不在座舱做编辑器、不做 markdown 富文本编辑** —— 写继续走既有的 `notebook_capture`(bot 与行动面 `ActionDomain` 都已实现),Obsidian 仍是唯一编辑器。③【面】`recall_notebook` 从座舱面**扩到 `PANEL_SURFACE`**,因为座舱 UI 由 panel 进程(连 `:8933` cockpit-bot)服务,不扩则页面拿不到正文。④【partner 不可读】panel 有 partner 主体,而既有策略是**「写全开、读限 scope」的刻意不对称**(`server.ts:740` 的原注释:隔离目录 + 强制署名 + **只写不读**)。故 `/api/notebook/read` 对 `principal.kind === 'partner'` **一律拒**,不靠 UI 藏。⑤【快照不放松】ADR 0062 的『快照恒 metadata-only』**一个字不改** —— 索引早已在 `snapshot.py:183` 的 `learning.notebook`,**正文永不进快照**,走按需端点 `/api/notebook/read`。⑥【不做】不改 `/notebook` 挂载(`ro` 够用,brain-mcp 对它保持只读)、不做写冲突策略(不从本页写)、不做块编辑器、不做 SQLite 索引、不搬 chat-graph 的 `packages/notebook`(3045 行里 4/5 是本轮不需要的导入器/canvas/assistant)。"
why: "创始人的原话是『日常可以直接在这里记笔记,同时保持和 obsidian 的双向 git 通信』,并在追问后收敛为『**先做一个只读的 tab,初期只通过 llm bot 才能写笔记**』。核实后发现:后端**已经 100% 就绪** —— `notebook_tools.py` 的 `list_/read/search/capture` 四件全实现,索引**已投进座舱快照**(`snapshot.py:183`),连**前端写 UI 都已存在**(`ActionDomain.tsx:352` 的 `captureNote()` → `/api/notebook/capture`)。唯一缺的就是**读/浏览的界面**,而它缺得『有意』——正是被本 ADR 推翻的那两条裁决挡着。所以本 ADR 不新增任何后端能力,只重判一条边界 + 加一个页面 + 一条按需读正文的端点。为什么旧裁决当时是对的、现在该翻:它写于 cockpit 五域刚成形时,论据『Obsidian 已是最佳编辑器』至今成立 —— 本 ADR **完全同意**,所以只开读不开写。但『不给页面』是从『不做编辑器』滑过去的结论,两者并不等价:人需要在**已经在座舱里干活时**回看『我过去想明白了什么』,而切到 Obsidian 是一次上下文切换 —— 这正是 `§8.1` 自己论证的『跨时间的自我一致性』要解决的问题,旧裁决等于承认了价值却不给通路。③ 的代价必须讲清楚:`recall_notebook` 进 Panel 面意味着**笔记正文可达公网面**。`persona.py:309` 标过前置(ADR 0082『notebook 正文无中介地进 prompt』= 私域不可控面),但那条顾虑的语境是 **LLM 消费**(提示注入:正文进 prompt 后可操纵 agent);本页面的消费者是**人的浏览器**,路径上没有 LLM,那条威胁模型不适用。**真实剩下的风险是暴露面**,由 ④ 的 partner 硬拒 + 登录闸兜住,并且 ⑤ 保证正文只在**显式点开某一篇**时按需过一次,不随快照广播。"
design_refs: ["mcp"]
project: "one-creator"
supersedes: null
superseded_by: "0135"
depends_on: ["0062", "0079", "0082"]
related_to: ["0071", "0083", "0089"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0135](0135-notebook-hermes-contexture-managed-obsidian-vault.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0090. notebook 在座舱有自己的页面(只读)

> **一句话(Y-statement)**:在"后端四件能力早已就绪、索引已在快照里、连写 UI 都有了,
> 唯独人没法在座舱里打开看一篇笔记"的 context 下,面对"怎么给浏览开一条路而不把
> 『Obsidian 是唯一编辑器』这条好裁决一起推翻"的题,我们决定
> **只推翻「没有页面」、保留「不做编辑器」,加一个只读浏览页 + 一条按需读正文端点**,
> 放弃"在座舱做 markdown 编辑器"与"把正文塞进快照",
> 以达成**零新后端能力 · 快照仍 metadata-only · Obsidian 仍是唯一编辑器**,
> 接受**笔记正文可达公网 panel 面(由 partner 硬拒 + 登录闸兜住)**。

## Context

### 1. 缺口不在能力,在页面(已逐条核实)

| 层 | 状态 |
|---|---|
| `notebook_tools.list_()` | ✅ 实现 |
| `notebook_tools.read()` | ✅ 实现,经 `recall_notebook(path=…)` |
| `notebook_tools.search()` | ✅ 实现,经 `recall_notebook(query=…)` |
| `notebook_tools.capture()` | ✅ 实现,经 `notebook_capture` |
| 座舱快照 | ✅ 索引已在 `snapshot.py:183` 的 `learning.notebook` |
| **前端写 UI** | ✅ **已存在** `ActionDomain.tsx:352` |
| **前端读 UI** | ❌ **唯一缺口** |

**本 ADR 不写一行新的后端能力。**

### 2. 旧裁决说了什么

`docs/design/action-plane.md §8.1` 与 `cockpit/contract/notebook.ts`:

> **它不是第六个域,是横切在其它五域上的一层先验 —— 这直接决定了它没有自己的页面。**
>
> **明确不做:** ❌ cockpit 里做笔记编辑器 / 加 markdown 渲染器 —— Obsidian 已是最佳编辑器
> ❌ 把 `learning.notebook` 全量索引铺成列表页 —— 无界内容灌进有界带宽 = 定位反转

### 3. 为什么当时对、现在该翻

「Obsidian 是最佳编辑器」**至今成立,本 ADR 完全同意** —— 所以只开读不开写。

但**「不给页面」是从「不做编辑器」滑过去的结论,两者不等价**。`§8.1` 自己论证的价值是
「跨时间的自我一致性 —— 别在同一个坑上无记忆地重新判断」;而人需要回看的时刻,
恰恰是**已经在座舱里干活的时候**。切到 Obsidian 是一次上下文切换 ——
**旧裁决承认了价值,却没给通路。**

至于带宽担忧:那是**渲染策略问题**(分页 / 搜索 / 默认折叠),不是**有没有页面**的问题。

## 为什么 / 取舍

| 选项 | 评价 |
|---|---|
| 维持现状 | ❌ 人只能切 Obsidian;而现有接口全是给 agent 的 |
| **只读页 + 按需读正文**(本 ADR) | ✅ 零新后端、快照不放松、Obsidian 地位不变 |
| 只读**索引**、不读正文 | ❌ 不满足「直接查看原文」,且索引本就在快照里,等于什么也没给 |
| 座舱做块编辑器(BlockNote) | ❌ 与「查看原文」自相矛盾(块编辑器把 markdown 藏起来);且给 7 依赖的精简栈拖进整个 ProseMirror |
| 搬 chat-graph `packages/notebook` | ❌ 3045 行里 4/5 是导入器/canvas/assistant/SQLite,本轮都不需要;违 glue-only 总纲 |

**从 chat-graph 该抄的是决策不是代码**,两条直接适用:写盘避开 `.obsidian/`、`.trash/`;
旧笔记缺 `id` frontmatter 时惰性生成、不写回。(本 ADR 只读,故两条都不触发,记在此备将来开写时用。)

### 接受的代价:正文可达公网面

`recall_notebook` 进 `PANEL_SURFACE` = 笔记正文能到公网 panel。缓解三层:

1. **partner 硬拒** —— `/api/notebook/read` 对 `principal.kind === "partner"` 直接 403,
   沿用既有「写全开、读限 scope」的刻意不对称,**不靠 UI 藏**。
2. **按需,不广播** —— 快照仍 metadata-only(ADR 0062 不放松),正文只在显式点开某一篇时过一次。
3. **威胁模型不同** —— ADR 0082 的顾虑是「正文无中介进 **prompt**」(LLM 消费 → 提示注入),
   本页面的消费者是**人的浏览器**,路径上没有 LLM。

## 后果

**好:** 零新后端能力;快照铁律不动;Obsidian 仍是唯一编辑器;挂载保持 `ro`。

**坏 / 代价:** `PANEL_SURFACE` +1;笔记正文进入公网面的可达范围(由上述三层兜住)。

**后续动作(= `design_refs`,accept 的同一个 PR 要更新):**
- `action-plane` —— §8 改写:三接点 → 四接点(读 / 写 / 觉 / **浏览**);删「它没有自己的页面」。
- `control-plane` —— `PANEL_SURFACE` 计数 43 → 44,能力清单补「笔记读」。

> `cockpit-layout` **不在 `design_refs` 里**:它讲的是模块骨架(contract/shared/panel/gateway/web
> 五件套与两个进程的边界),本轮没有新增模块、没有新服务、没有改投影方向 ——
> 加一个视图不动骨架。硬塞一个回指只会让那篇的 provenance 变噪音。

**实施计划:** [`docs/briefs/notebook-cockpit-readonly-tab-spec-and-plan.md`](../briefs/notebook-cockpit-readonly-tab-spec-and-plan.md)

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`。
