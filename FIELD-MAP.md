---
doc: field-map
title: "M0 产出 — Cockpit 字段 → 真相源映射表"
status: draft
date: 2026-07-25
authority:
  - "one-creator: docs/design/opc-cockpit.md §4.1 / §6.1"
  - "one-creator: docs/adr/0062(裁决 A:无源对象不在 Cockpit 落地)"
---

# M0:字段 → 真相源映射表

这张表有**两个下游用途**,不是文档练习:

1. **M1a dumper 的字段白名单** —— PLAN §4.3 要求 dumper 必须用显式白名单构造快照
   (不许"序列化整个对象再删几个字段")。白名单就是本表。
2. **M3 前端的契约** —— 标记为「无源」的块,前端**必须**做空态,不能假装有数据。

**分类口径**(依 ADR-0062 裁决 A):

- **有源** = 底层有直接可读的真相源,dumper 照读。
- **派生** = 底层无同名概念,但可由既有真相源**确定性地投影**出来。合法(projection 本就是投影)。
- **无源** = 底层压根没有这个源。**Cockpit 不得自己持有**,只能留空占位等底层长出来。

---

## 1. 逐块映射

### 1.1 Focus(顶条:当前主线 / 本周 ≤3 重点 / 不做清单)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| `main_thread` / `week_top` / `not_doing` | **无** | —— | **⚠ 无源** |

设计 §6.2 自己写了"**手动数据(焦点/不做清单)= 人工 commit**",但**从未定它住在哪个文件**。
现状:没有任何东西会产生它。**这是 M0 挖出的第一个缺口**,见 §2.1。

### 1.2 Decision Queue(左主栏:等你 YES —— 设计标注最高价值、act-first)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| 待裁决条目 | `kanban` 的 **blocked 卡** + **`gate` 事件** | `board_digest()` / `list_cards(status="blocked")` / `events_since(kinds={"gate","blocked"})` | **派生** |
| 成本异常 | usage 探头 | `sweep()` + 阈值判定(阈值待定) | **派生** |

**底层没有"等创始人 YES"这个 status,但语义是现成的**:`kanban_block()` 的文档原话是
"Block on the HITL gate / uncertainty (->blocked). **CC stops, founder decides**",
而 `board_digest()` 里 blocked 那一栏的标签直接就是 **"⚠ 等审批"**。
所以 blocked + gate 事件**就是**"待你裁决"的底层表达,派生是确定性的、不是编造。

> 修正:此前一版判断为"无真相源、只能靠 blocked 勉强凑",偏悲观。gate 事件是设计好的 HITL 信号,
> `OUTBOX_KINDS` 里就有 `gate`。成本异常那条才是真的缺阈值。

### 1.3 Work Pipeline(中栏:ready / running / blocked / done)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| 各状态卡列表 | `kanban` | **`board_digest(board, since_event_id)` 一个函数全给** | **有源** |
| 卡字段 | 同上 | `_brief(t)` = `{id, title, assignee, status, priority}` | **有源** |

`board_digest()` 直接返回 running/ready/blocked 三栏 + 自游标以来的事件
(`completed/discovery/blocked/fail/gate`)+ 新游标。**这是 dumper 最省事的一块,几乎零 glue。**

`_brief` 已经是收敛过的五字段,天然贴近 metadata-only(`title` 是业务信息,但 bus 私有,可接受)。

### 1.4 Cost & Bandwidth(右栏)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| token / 用量 | usage 探头合流 | **`sweep()`,已经吐 JSON** | **有源** |
| 每探头存活 | 同上 | `sweep()` 对失败探头返回 `{"__error__": ...}` | **有源** |

**意外之喜**:`sweep()` 的形态与我们 `sources.<name>.ok` 的设计天然同构——它逐探头捕获异常、
失败的填 `__error__` 而不让整体抛。dumper 直接把它映射进 `sources` 即可,**"可用性不做乘法"这条
在底层已经是这么做的**。

⚠ 注意 `gateway_scrape.py` 正是 ADR-0059 记载的死件,dumper 不能假设它有数据。

### 1.5 System Health(右栏)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| 各组件 ok/red | `infra/system.yaml` + `infra/ops/doctor.py` | **⚠ 只有人类可读的 stdout** | **有源但读不了** |

`doctor.py` 的 `_check()` 内部已经是结构化的 `(state, detail)`,`state ∈ ok|red|skip`,
但 `main()` 只 `print()` 文本、靠 exit code 表达红否,**没有机器可读输出**。
**这是 M0 挖出的第二个缺口**,见 §2.2。

### 1.6 Learning Feed(右栏)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| 沉淀结论 | 项目记忆(`learn_deposit` 写入的) | `recall_memory(scope=...)` | **有源** |
| 知识/教训 | notebook | `recall_notebook(query=...)` | **有源** |

### 1.7 Opportunity Radar(右栏)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| 机会链全部对象 | **无** | —— | **⚠ 无源(裁决 A 已定)** |

ADR-0062 裁决 A 已明确:`Opportunity/Bet/Experiment/Outcome` 的 system-of-record 只能长在底层
(idea-factory 机会域 / 未来 `opportunity-store`),**Cockpit 恒留空占位**。
快照里 `opportunity: []` 永远是空数组——这不是 bug,是宪法。

### 1.8 team / memory(双向写的两样,ADR-0063 裁决 E)

| 字段 | 真相源 | 读取方式 | 分类 |
|---|---|---|---|
| team 面/花名册/资源 | `team/core/*.yaml` | `team_surface()` / `team_roster()` / `team_resources()` | **有源** |
| memory | 项目记忆 + 全局记忆 | `recall_memory(query, scope, list)` | **有源** |

**写侧落点(意图应用时用,不是 dumper 用)**:`learn_deposit()` 写学习;team 走 team yaml 既有写入路径。

### 1.9 手机面三样

不新增字段——**复用同一份 read-model**,只是密度预算不同(设计 §4:两个面读同一份投影):
① 今天焦点 = §1.1 · ② 待你 YES 队列 = §1.2 · ③ bot = 读整份快照。

---

## 2. M0 挖出的缺口(必须先补,否则前端做空中楼阁)

### 2.1 `focus` 无处安放 —— 落点已定:`dumper/focus.yaml`

设计承认它是手动数据,但没定文件位置。**已定(2026-07-25)**:one-creator 的 `dumper/focus.yaml`,
人工编辑、随 repo 走,dumper 读它填进快照。它是本目录唯一的手写数据。

**在它建立前,前端的 Focus 顶条必须做空态**,不能用假数据占位。

### 2.2 `doctor.py` 无机器可读输出 —— 不改它,import 当库用

原方案是给它加 `--json`。**已放弃**:创始人定下"不改 one-creator 其他目录的代码"。

**改用**:`dumper/` 直接 `import doctor`,自己读 `infra/system.yaml` 后逐组件调
**`doctor.run_check(check) → (state, detail)`**(`state ∈ ok|red|skip`),拿到完全结构化的结果。
`doctor.py` 有 `if __name__ == "__main__"` 守卫,可安全 import,**一个字都不用改**。

⚠ **代价**:这依赖 `run_check` 这个**未声明为公开 API** 的函数,它变了 dumper 会坏。
但属只读耦合,优于改文件或解析 stdout。dumper 侧应对它加一个契约测试,变了能第一时间发现。

### 2.3 成本异常的阈值未定

Decision Queue 想收"成本异常",但没有阈值定义。**建议第一版不做**——
先只放 blocked + gate,阈值等有了真实用量分布再定,免得拍脑袋的阈值天天误报、
反噬"带宽第一"(ADR-0062 裁决 B:算不准的东西别做成机制)。

### 2.4 dumper 的 persona 约束(M1a 实现前必读)

`recall_board` 是 **persona-aware** 的:整板视图(list/boards/digest)在**手面**被调会 **denied**
(ADR-0011 失明,全板视野不给打工手)。
**dumper 必须以 orchestrator/cockpit persona 运行**,否则拿不到整板。
这不是权限 bug,是设计;但如果 M1a 直接照搬"手"的调用方式会撞墙。

---

## 3. 汇总

| 块 | 分类 | 备注 |
|---|---|---|
| Work Pipeline | **有源** | `board_digest()` 现成,几乎零 glue |
| Cost | **有源** | `sweep()` 已吐 JSON,且天然带 per-probe 存活 |
| Learning / team / memory | **有源** | recall_* 系列 |
| Decision Queue | **派生** | blocked 卡 + gate 事件(确定性);成本异常暂不做 |
| System Health | **有源** | `import doctor; doctor.run_check()`,不改它(§2.2) |
| Focus | **无源** | 落点已定 `dumper/focus.yaml`;建立前前端做空态(§2.1) |
| Opportunity | **无源** | 裁决 A,恒空占位 |

**结论:七块里六块可以立刻开工**,只有 Focus 需要先建一个手写文件,Opportunity 恒空。
没有任何一个字段的真相源落在 Cockpit 自己身上——**M0 完成判据达成**。

## 4. 下一步

1. 按本表修正 bus 上 mock 快照的结构(让它反映真实可得性,而不是我最初的猜测)。
2. 建 `dumper/focus.yaml`(§2.1);Health 已不需要改 one-creator(§2.2)。
3. 之后 M1a 可以照本表直接写 dumper——白名单已经在这里。

> **本表受一条硬约束**(创始人定,2026-07-25):one-creator 侧只在一级目录 `dumper/` 里加代码,
> **只读其他目录、不改其他目录**。若某字段只有"改底层"一条路可走,**先不做**,报给创始人定。
