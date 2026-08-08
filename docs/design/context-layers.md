---
doc: design
title: "上下文分层 — 主体(subject)四层 · 根/枝索引树 · 精简与上浮是两个动作"
status: draft
summary: "重设计上下文的组织轴:context 的本体是『喂给某个主体的、无界积累、可定期精简的输入』,故主轴是主体(subject)——手侧会话/WorkItem/Project/Principal 四层,C0 是装配点不是层;每层内部是根/枝索引树,根常驻有预算、枝无界;精简(层内 compact)与上浮(跨层 promote)分成两个动作;archive/curated 与 tier 降为推论,旧编号经派生保持兼容"
canon: context-layers
adrs: ["0021", "0057", "0061", "0062", "0069", "0080", "0081", "0085", "0086", "0091", "0095", "0096", "0098", "0099", "0100"]
last_reconciled: "2026-08-08"
---

# 上下文分层(context-layers)

> **本章 = 「上下文按什么分层、每层怎么增长、怎么精简」的单一真相源。**
> 它**取代** [`context-plane.md`](context-plane.md) 的 §2.3(溢出)· §2.4(持久度三档)· §3(六步生命周期);
> 那一章的 §1(A2A/MCP/OC 三层归属)· §4(本地文件 vs MCP Resource 的读法)· §5(协议映射不自造清单)
> **继续有效且与本章正交**,不搬(理由见 §9)。
>
> 上游协议是 [`domain-resource-protocol.md`](domain-resource-protocol.md):本章不拥有任何正文,
> 只拥有分层、索引形态与精简/上浮规则。

## 0. 一句话

**Context 是喂给某个「主体」的输入 —— 它无界积累,靠"根/枝"分离与"精简/上浮"两个动作维持有界的常驻成本。**
主体决定它活多久、归谁看;根/枝决定它花多少常驻预算;精简与上浮决定它怎么不撑爆。

## 1. 定义(承重)

> **context = 喂给某个用户逻辑计算主体的输入,它无界增长、不断积累、可定期清理或精简。**

四个子句各自硬性推出一组字段。**本章全部字段都由这四句推出;推不出来的字段就是死字段**
——这把尺子沿用 `context-registry.yaml` 头注那条(它判死过 `divisions`/`external`/`direction`/`scope`/`authority`)。

| 定义子句 | 推出的字段 |
|---|---|
| 喂给某个**主体**的**输入** | `subject` · `root`/`root_ref` · `budget` · `audience` |
| **无界**增长、不断**积累** | `writer` · `accrual` |
| 可**定期清理或精简** | `compact` · `promote_to` · `trigger` · `evict` |
| (隐含)住在某处、被多主体读 | `medium` · `ref` · `role` · `truth_owner` · `owner` · `visibility` |

### 1.1 为什么不再从"溢出"推

旧模型([`context-plane.md`](context-plane.md) §2.3)把文档定义为「Hermes 卡内承载能力之外的**补集**」。
那是个**残差定义**:先有承载,剩下的才叫 context。三个后果:

| 后果 | 证据 |
|---|---|
| 手侧会话那一层被**刻意排除** | `context-registry.yaml` 头注:「tier 0 = 卡内,归 Hermes,**刻意不入表**」——而它恰是增长最快、最需要精简的一层 |
| `CLAUDE.md` / `AGENTS.md` **根本不在册** | 它没有"溢出"来源(是直接声明的输入),而它是**常驻成本最大的一份 context** |
| 存储位置被编进层号 | tier 2 = 住项目 repo、tier 3 = 住脑侧机器 ⇒ 同一个主体(project)的两种上下文被劈到两层 |

**溢出这套论证不作废,它降为一条边的特例**:溢出 ≡ C0 撞 `budget` 时向 C1 的上浮。
`context-plane.md` §2.2 那四条 Hermes 边界,现在正确的读法是 **C0 的 budget 说明书**。

## 2. 主体(subject):四层

| | subject | 主体是什么 | 归属 |
|---|---|---|---|
| **C0** | `hand-session` | 手的一次会话(含 turn 与 card run,**合并**) | **OC 之外** —— harness / Hermes 拥有 |
| **C1** | `workitem` | 一次完整业务改变 | OC |
| **C2** | `project` | 一个 repo 的演变 | OC |
| **C3** | `principal` | 一个人及其 agent | OC |

**主体同时承担两件事**:它**消费**这份上下文,且它的**生死界定**这份上下文的生死。
这是 `subject` 这个名字取代 `node`(只说消费)与 `anchor`(只说挂靠)的理由。

> **命名避让**:`宿主` 已被 infra 用作宿主机(`tunnel-gateway-deployment-runbook.md` 等),
> `holder` 已被 `work_lease.holder` 占用(`brain-mcp/kernel/oc_store.py`)。

### 2.1 C0 是**装配点**,不是一层

C0 的 payload 由 harness 组装,OC 绝大部分动不了。按一次真实 CC 会话的 payload 逐段标注 OC 的杠杆:

| payload 段 | 谁拥有 | OC 能不能动 |
|---|---|---|
| System Prompt:harness 指令 / Memory 子系统说明 / Environment / Scratchpad / IDE / **gitStatus** | harness | ❌ |
| 能力清单:核心工具的完整 JSONSchema | harness | ❌ |
| 能力清单:**MCP 工具名录**(brain-mcp 那部分) | OC | ✅ **槽 1** |
| 能力清单:**Skill 名录**(名字 + description,**正文不加载**) | OC 装的 | ✅ **槽 1** |
| 首条 `<system-reminder>`:**`CLAUDE.md` 全文 + `MEMORY.md` 全文** | **OC** | ✅ **槽 2** |
| 首条 `<system-reminder>`:userEmail / currentDate | harness | ❌ |
| 每轮追加:ide_selection / 文件变更 / linter / todo / MCP 状态 | harness | ❌ |
| 每轮追加:**auto recall 出来的 memory 正文** | OC 的内容 | ✅ **槽 3** |

> **C0 是投影面,不是存储面。OC 在 C0 里一个字节都不存,只往三个槽投影 C1–C3 的根与枝。**

于是 C0 在契约里登记的是**槽**,不是条目:

| 槽 | 投什么 | 来源 subject | 谁填 |
|---|---|---|---|
| `slot.catalog` | MCP 工具名 + Skill 名录 | C2(项目)+ 全局 | disclosure compiler([`disclosure-plane.md`](disclosure-plane.md)) |
| `slot.resident` | `CLAUDE.md` 全文 · `MEMORY.md` 全文 | C2 根 · C3 根 | 手侧物化 |
| `slot.recall` | 检索命中的 memory 正文 | C3 枝 | `recall` / `context_read` |

两条直接可执行的推论:

1. **harness 已经在投 `gitStatus`,OC 不得在 `slot.resident` 里重复投 repo 状态。** 今天没有任何东西在看这件事。
2. **"OC 在每只手上的常驻成本"= 三个槽的字节和。** 这个数今天算不出来;槽一旦声明就能算(**不设 CI 门**,创始人裁决 2026-08-08)。

### 2.2 C0 合并的理由

turn 与 session 曾拟分开(trigger 不同:窗口撞顶 vs 收工)。合并的判据是**归属**而非机制:
两者的 truth 都不在 OC,OC 对它们的可观测性同为零,分开只会产生一个永远填不满的层。
**C0 的定义是「手侧 OC 干预不了的部分的统称」**,`truth_owner: federated`。

## 3. 索引树:根与枝

每一层的 context **不是一篇文档,是一棵索引树**:

```
根 root     常驻 / 入口 · 有 budget · 只放结论与指针      增长 = 每次加一行
枝 branch   按需 · 无 budget · 装正文                     增长 = 无界,不影响根
```

**这是"无界增长"与"固定常驻预算"能同时成立的唯一机制。** 它不是 `CLAUDE.md` 的特例——
三条独立证据表明它已经在跑,只是没被命名:

1. **harness 自己对 Skill 就是这么做的** —— 名字 + description 进 payload,**正文不加载**。
2. **`CLAUDE.md` 刚做过一遍** —— 四个常驻段搬进 `.claude/skills/oc-{cross-machine,execution-model,memory-tiering,user-dimension}/`,根只留四行指针。
3. **CLAUDE.md 自己写着** —— 「大脑记忆是索引不是仓库……只放……以及**指针**——指向详情在哪」。

同一形状解释四组东西:

| subject × medium | 根 | 枝 |
|---|---|---|
| C0 · federated | (三个槽,不持内容) | — |
| C1 workitem · memory-center | `spec.md` | `plan.md` · `acceptance.md` · `reports/` · `artifact-index.yaml` |
| C2 project · **git-repo** | `CLAUDE.md` | `oc-*` skills · `docs/design/README.md` · `docs/adr/README.md` · `design/*.md` · `adr/*.md` · `research/*.md` · `product/*.md` |
| C2 project · **memory-center** | 项目记忆 | — |
| C3 principal · **memory-center** | `MEMORY.md` | `runlog` · `global-notes` |
| C3 principal · **federated** | `USER.md`(ADR 0021 红线,OC 不拥有) | — |

> **根按 `(subject, medium)` 数,不按 `subject` 数**(创始人裁决 2026-08-08,见 §5.2)。
> `docs/design/README.md` 与 `docs/adr/README.md` 是**枝**不是根 —— 索引的索引仍是枝;
> C2 的常驻入口只有 `CLAUDE.md` 一个(它四个常驻段刚搬进 `oc-*` skills、只留四行指针,
> 那次瘦身正是"它是根"的证据)。

### 3.1 C1 的根是 `spec`,`ask` 是触发点

**创始人裁决(2026-08-08)。** `ask{verbatim, premises, not_this}`(ADR 0095)住 ② `oc.db`,
是 C1 主体的**创生事件**,不占根位:它由 `/ask` 产出、`/do` 落卡时写,`ledger[].ref` 逐条锚定它。
它进上下文**经由根**(`spec.md` 引它),而不是自己作为一棵树的入口。

推论:**触发点与根不同源是允许的**(一个在 ②,一个在 ③),但根必须唯一。

### 3.2 枝不得孤儿

`root_ref` 是枝的必填字段。**没有根的枝 = 永远不会被读到的正文**,这是本层最便宜的一条机器闸。

## 4. 两个动作:精简(compact)与上浮(promote)

```
compact   根内就地精简          不跨主体    例:design 章节就地更新 · MEMORY.md 精选
promote   枝的结论提炼进上一层的根   跨主体    例:关单汇总 · session 结论上浮
```

### 4.1 为什么必须分开

今天只有 `harvest` 一个 token,把两件事混在一个词里 —— 它同时要求"搬正文"和"改索引",
而没有任何地方说清哪个先、哪个失败了怎么办。这大概率是
[`memory-plane.md`](memory-plane.md) §0 那句「**关单收割一次都没跑通过**」的一部分成因。
`brain-mcp/usecases/harvest_work.py` 今天只做 metadata summary,**不执行搬运**。

两个动作的失败模式完全不同:`compact` 失败 = 根变胖(可见、可回滚);
`promote` 失败 = 结论**静默丢失**(不可见)。混在一个词里就没法分别设闸。

### 4.2 触发器闭集

四种,repo 里四种都已真实存在:

| `trigger` | 现实对应 |
|---|---|
| `budget` | 手侧 `/compact` |
| `subject_end` | 关单汇总 |
| `periodic` | reflux 每周 digest(`brain-mcp/domains/memory/reflux.py`) |
| `manual` | 人工上浮 |

### 4.3 `archive` / `curated` 降为推论

```
accrual: append + compact: never      ≡ archive    adr · research · runlog · reports
accrual: upsert + compact: in-place   ≡ curated    design · spec · CLAUDE.md
accrual: upsert + compact: curate     ≡ 有 promote-gate 的 curated    MEMORY.md
```

**旧词汇全部活下来,但不再是原语。** 依赖它们的既有断言零改动。

## 5. 契约字段

| 组 | 字段 | 取值 | 机器闸 |
|---|---|---|---|
| **定位** | `subject` | `hand-session` · `workitem` · `project` · `principal` | 主体终结 ⟹ 必须命中一条 `promote_to` 或 `evict`(§4) |
| | `role` | `truth` · `projection` · `cache` | `projection`/`cache` 必带 `generated_from`,且**禁止**进备份 |
| | `truth_owner` | `<domain>` · `federated` | 必须 == 所在 `domain.yaml` 的 `truth.owner`,或显式 `federated` |
| **索引树** | `root` | `true` | 每个 **`(subject, medium)`** 的根**恰好一个**(§5.2) |
| | `root_ref` | 枝必填,指回根 | 孤儿枝闸(§3.2) |
| | `budget` | 字节数,**只对根有意义** | 可读出、**不设 CI 门** |
| **积累** | `writer` | **数组**,取自 `human` · `agent` · `machine` | `agent` ⟹ 必须能追溯到一条 `mutations[]`;`machine` ⟹ 必须有 doctor |
| | `accrual` | `append` · `upsert` | 与 `compact` 组合派生 archive/curated(§4.3) |
| **精简** | `compact` | `never` · `in-place` · `curate` | |
| | `promote_to` | 上一层的 `subject` 值 | 只许向寿命更长的主体 |
| | `trigger` | `budget` · `subject_end` · `periodic` · `manual` | 闭集 |
| | `evict` | `retire` · `archive` · `delete` | |
| **存储** | `medium` | 六介质([`storage-plane.md`](storage-plane.md) §3) | `role: truth` ⟹ 必须在备份白名单 |
| | `ref` | uriTemplate | 必须追溯到某 manifest 的 `resources.read[]` |
| | `audience` | `user` · `assistant` | MCP `annotations.audience`,不自造 |
| | `owner` / `visibility` | 见 [`memory-plane.md`](memory-plane.md) §3 | owner 只记录,visibility 才控读 |

**`injection` 字段刻意不存在** —— 它是 `root`/`root_ref` 的推论(根常驻、枝按需),
留着就是第二套词汇。

### 5.1 契约字段 ≠ 登记字段(创始人裁决 2026-08-08)

上表 17 个是**契约字段** —— 它们全部从 §1 的定义四子句推出,是「这份上下文**是什么**」。
另有四个键是「**登记这件事**本身」的属性,推不出定义四子句,但没有它们 `carriers[]` 写不出来:

| 登记字段 | 为什么不在上表 | 谁在用 |
|---|---|---|
| `id` | 不是上下文的属性,是**条目的名字** | `root_ref` 指它;§4.4 根唯一/孤儿枝两条闸靠它 |
| `status` | `implemented` / `planned` / `federated` —— 说的是**实现进度**与归属,不是上下文性质 | 让缺口可被 doctor 看见(同 `context-registry.yaml` 既有约定) |
| `reads_via` | 指向 `resources.read[]` 的模板名 | 协议 §9 不变量 5:不得新写第二份模板表 |
| `schema` | frontmatter 形检文件 | 形检;且是 `form` 的判别式(§5.3) |
| `dir` | 正文落点目录 | `workitem_service._expected_documents()` |
| `template` | 起草模板 | scaffold;前缀须与派生 tier 对齐 |
| `harvest` | 作为**收割目标**时的别名(★ 与 `promote_to` 方向相反) | 关单汇总的去向闭集(ADR 0086 ⑦) |
| `note` | 一句话人读说明 | `status: planned` 必带 |

**判据没有放松,而是分了两层**:§1 那把尺量的是「这份上下文是什么」,量不到「它在册子里怎么记」。
把 `id` 塞进上表会让「全部字段都由四子句推出」这句话变假;把它排除在 schema 之外则 `carriers[]`
根本写不出来。故 `carrier.schema.json` 分两组声明,两组各自闭集,`additionalProperties: false` 不变。

> **推论**:`ref` 与 `reads_via` 不重复 —— 前者是这条 carrier 自己的地址(契约),
> 后者是它经哪条已登记模板被读到(登记)。同时写两份模板表才是协议 §9 不变量 5 要挡的东西。

**`writer` 收成数组**(同裁决):§6 的 `docs/design/*.md` · `docs/adr/*.md` · `docs/research/*.md`
三行本来就写着「agent+human」,单值 enum 表达不了。取值闭集不变,只是形状与
`promote_to` / `audience` 对齐 —— 单写者写 `[agent]`,不再有第二种写法。

### 5.2 根按 `(subject, medium)` 数(创始人裁决 2026-08-08)

原文写的是「每个 `subject` 的根恰好一个」。落 `carriers[]` 时发现**本章自己规定的登记内容
必然让这条闸红**,四处:

| # | 冲突 | 出处 |
|---|---|---|
| 1 | C3 两个根:`MEMORY.md` 与 `USER.md` | §6 两行都打 ✅ |
| 2 | C2 三个根:`CLAUDE.md` · `design/README` · `adr/README` | §3 原树表 |
| 3 | `root_ref: design/README` / `adr/README` 指向**没有登记的条目** | §6 四行 |
| 4 | `project-memory` 的 subject 是 `project`,`root_ref` 却指 `principal` 的根 | brief §4.5 |

**裁定:根的计数粒度改为 `(subject, medium)`。** 理由不是让门变绿,而是 ADR 0100 ⑥ 的论证
本来就是这个 —— 「`(project, git-repo) → 2` 与 `(project, memory-center) → 3` 把两个挤在
旧 tier 3 里的东西干净分开」。既然**索引树本来就按 medium 分叉**,根就该按 `(subject, medium)` 数。

于是 #1 #2 #4 自动消失(见 §3 新树表);#3 靠**补两条枝**解决 —— `docs/design/README.md`
与 `docs/adr/README.md` 登记为 `root_ref: claude-md` 的枝,索引的索引仍是枝。
**brief §4.5 那格 `root_ref: global-memory` 作废,以 ADR 0100 ⑥ 为准**:`project-memory`
是 `(project, memory-center)` 的**根**,不是 `principal` 树的枝。

配套多一条闸:**`root_ref` 必须指向同一 `(subject, medium)` 的根** —— 否则跨树挂靠会静默
通过,而那正是 #4 的形状。

### 5.3 `kind` / `form` 是派生,不是字段(创始人裁决 2026-08-08)

要让 `carriers[]` 完整到**足以取代** `context-registry.yaml`,注册表那六个字段得有归属。
裁下来是三类,不是一类 —— **那把尺不能只用一次**:

| 字段 | 归属 | 判据 |
|---|---|---|
| `kind` | **派生** | ADR 0100 ⑦ 已判:`append + never ≡ archive`、`upsert + in-place ≡ curated`、`upsert + curate ≡ 有 promote-gate 的 curated`。它是推论,声明它就是留第二套词汇 |
| `form` | **派生** | 注册表自己的规则就是判别式:`form: doc ⟹ 必填 schema`、`form: store ⟹ 禁止 schema`。故 **doc ⟺ 有 `schema`**,13 条逐条对得上 |
| `dir` · `template` · `harvest` · `note` | **登记字段**(§5.1) | 都是「登记这件事本身」:落点 / 起草模板 / 收割别名 / 人读说明 |

**为什么不把六个一起塞进登记组**:`kind`/`form` 能从别的字段算出来,声明它们等于给漂移开一道口子。
这比注册表现在的样子**更严**,不是更松。

> **`harvest` 与 `promote_to` 方向相反,别读串**:
> `promote_to` 是**出向** —— 我的结论上浮到哪个主体;
> `harvest` 是**入向** —— 别人可以收割进我,用什么 token 指代我。
> 两者同时存在不是重复。`global-memory` 的 token 是 `learn`(写的是**动作**不是落点),
> 这正是 ADR 0086 ⑦ 说它不能直接复用 `id` 的原因。

**这条同时改掉 M5 的做法**:brief §7.1 要把 `context-registry.yaml` 变成编译产物。
把它做成**永久生成物**是把过渡期四步(加声明 → 加对账门 → 切消费者 → 删旧)的第 4 步
做成了「永远生成」。终态应该是**删掉它**,故本轮做的是**全字段对账门**
(`--registry-parity`):证明 `carriers[]` 已经逐字段覆盖存量 13 条,于是「切消费者」这一步
是安全的。注册表在那之前原样不动。

## 6. 全量登记

| 条目 | subject | root? | writer | accrual | compact | promote_to | trigger | medium |
|---|---|---|---|---|---|---|---|---|
| harness payload(非 OC 段) | C0 | — | machine | — | — | — | — | federated |
| session transcript | C0 | — | agent | append | — | C1 · C3 | `subject_end` | federated |
| Hermes 卡内 / handoff | C0 | — | agent | append | — | C1 | `subject_end` | federated |
| `spec.md` | C1 | ✅ | agent | upsert | in-place | C2 · C3 | `subject_end` | memory-center |
| `plan.md` · `acceptance.md` | C1 | `root_ref: spec` | agent | upsert | in-place | — | `subject_end` | memory-center |
| `reports/` | C1 | `root_ref: spec` | agent | append | never | — | `subject_end` | memory-center |
| `artifact-index.yaml` | C1 | `root_ref: spec` | agent | append | never | — | — | memory-center |
| `CLAUDE.md` | C2 | ✅ | human | upsert | in-place | — | `manual` | git |
| `oc-*` skills | C2 | `root_ref: CLAUDE.md` | human | upsert | in-place | — | `manual` | git |
| `docs/design/*.md` | C2 | `root_ref: design/README` | agent+human | upsert | in-place | C3 | `manual` | git |
| `docs/adr/*.md` | C2 | `root_ref: adr/README` | agent+human | append | **never** | — | — | git |
| `docs/research/*.md` | C2 | `root_ref: design/README` | agent+human | append | never | — | — | git |
| `docs/product/*.md` | C2 | `root_ref: design/README` | human | upsert | in-place | — | `manual` | git |
| semantic catalog | C2 | — | machine | upsert | — | — | — | 编译产物 |
| `MEMORY.md` | C3 | ✅ | agent | upsert | **curate** | — | `periodic` | memory-center |
| `USER.md` | C3 | ✅ | human | upsert | curate | — | `manual` | **federated**(ADR 0021 红线) |
| 项目记忆 | C3 | `root_ref: MEMORY.md` | agent | append | never | — | — | memory-center |
| `runlog` | C3 | `root_ref: MEMORY.md` | machine | append | never | — | — | memory-center |
| 手侧 cache | — | — | machine | — | — | — | — | `role: cache` |

**不是 carrier 的三类**(登记在别处,本表不收):
`record`(回执 = 指向 carrier 的 metadata 索引,正文在别处,协议 §4.10)·
`session`/`identity`(控制面)· `usage`(观测派生)。

## 7. 兼容:`tier` ↔ `C` 与红绿门

`tier` **保留为派生值**,不再声明。理由:`api.doc_ids(tier=…)`、
`plane == "work" ≡ tier == 1 ∧ form == "doc"` 等断言被 ADR 0061/0086(append-only)引着,改不了。

```
tier = f(subject, medium)
```

| subject | medium | tier |
|---|---|---|
| `hand-session` | federated | 0 |
| `workitem` | memory-center | 1 |
| `project` | **git-repo** | 2 |
| `project` | **memory-center** | 3 |
| `principal` | memory-center | 3 |

> **这条同时解掉旧 tier 3 的歧义** —— 它今天挤着"项目长期记忆"与"跨项目全局记忆"两个不同主体。
> 在 `(subject, medium)` 下它们干净分开,而 `tier` 数字保持不变。

**迁移期红绿门(承重)**:派生出的 `tier` 必须与存量 `context-registry.yaml` 13 条**逐条相等**。
同 ADR 0097「authority ≠ 存储形态」的老套路 —— **零行为变更**,新旧模型同时为真才允许下一步。

## 8. 落在哪

按 [`domain-resource-protocol.md`](domain-resource-protocol.md) §9 不变量 10
(「Context registry 只拥有 ref/carrier/lifecycle,不拥有底层正文」):

```
各 domain 的 domain.yaml  ──声明── carriers[]
            ↓
context/ 的 schema + 编译器 ──产出── carrier-catalog.yaml(派生物)
            ↓
disclosure compiler ──消费── C0 三个槽
```

**`context/core/context-registry.yaml` 从"真相"降为"编译产物"。** 这与
`team/core/resources.yaml` → `capability-catalog.yaml` 是**同一个模式的第二个实例**,不是新发明。

**次序**:`carriers[]` 跟 domain-resource-protocol 的 **P1 同批立,不单独排一轮** ——
否则就是先造第二个集中式注册表、再花一轮拆掉它,正是该协议 §1.3 刺 #1 的形状。
今天 `domain.yaml` 与 `capability-catalog.yaml` **一个都还不存在**,是干净的起点。

## 9. 本章不拥有什么

| 那一半 | 归谁 | 为什么不搬 |
|---|---|---|
| A2A / MCP / OC 三层归属 | [`context-plane.md`](context-plane.md) §1 | 讲的是**协议归属**,与分层正交 |
| 本地文件 vs MCP Resource 的读法、fail-closed | 同上 §4 | 讲的是**取法**,与分层正交 |
| 协议映射表(不自造清单) | 同上 §5 | 本章新增字段前必须先过那张表 |
| records 文种规则 / install 分发 | [`idp-standards-layer.md`](idp-standards-layer.md) | canon `doc-standard`,ADR 0080 已裁 |
| 正文住哪、谁能看、怎么读写 | [`memory-plane.md`](memory-plane.md) | 本章只说分层,不说落盘 |
| 六介质 / 派生物 / 备份三层 | [`storage-plane.md`](storage-plane.md) | `medium` 取值来自那里 |
| 一级资源的 truth/ops/manager 协议 | [`domain-resource-protocol.md`](domain-resource-protocol.md) | 上游 |

**本章一份实例正文都不装。**

## 10. 关键不变量 / 边界

- **主轴是主体(`subject`),不是持久度。** `tier` 是 `(subject, medium)` 的派生值,不得回到声明位。
- **OC 只拥有 C1–C3;C0 只有三个投影槽**,一个字节都不存。
- **每个 `(subject, medium)` 的根恰好一个**(§5.2 裁决);枝必带 `root_ref` 且指回**同一格**的根,
  孤儿枝与跨树挂靠都即 bug。`role: projection`/`cache` 与 `truth_owner: federated` 不入索引树,
  故不参与这两条(编译产物与 OC 不拥有的东西都不是索引入口)。
- **`budget` 只约束根。** 枝无界是设计,不是失控 —— 这正是"无界增长 + 固定常驻"能同时成立的机制。
- **`compact` 与 `promote` 是两个动作**,不得再合并成一个 `harvest` token;二者失败模式不同(变胖 vs 静默丢失)。
- **`promote_to` 只许向寿命更长的主体。**
- **`archive`/`curated` 是 `accrual` × `compact` 的推论**,不是原语。
- **`injection` 不存在** —— 是 `root`/`root_ref` 的推论。
- **C0 的 `truth_owner` 恒为 `federated`**;`USER.md` 同(ADR 0021 红线:谁都不碰)。
- **`record` / `session` / `usage` 不是 carrier**,不进本表。
- **本章不拥有正文**,只拥有分层、索引形态、精简/上浮规则(协议 §9 不变量 10)。
- **迁移期派生 `tier` 必须逐条等于存量值** —— 新旧同时为真才允许下一步。

## 11. 现状与缺口(2026-08-08 实测)

**已建**:C1 中心 Memory 空间(`brain-mcp/domains/memory/memory_space.py` 布局唯一解析站点 ·
`memory_center.py` 归属闸 · `bm_engine.py` 引擎 port + 文件系统兜底 · `memory_api.py` 六个工具)·
C2 六文种全套(schema + validator + CI + `install-context.sh`)· `context_read` 读门与
六个 uriTemplate · `work://` **三处登记已齐**(`context-registry.yaml` ·
`brain-mcp/app/context_reader.py:366` · `brain-mcp/kernel/boundary/egress.py:495`)。

**缺口**,按本章模型重新归因:

| # | 缺口 | 本章的归因 |
|---|---|---|
| 1 | `runlog` 写侧从未建(注册表 `status: planned`) | C3 的 `append` 枝**没有落点**;而 CLAUDE.md 曾声称它在跑 |
| 2 | 关单收割一次没跑通 | `compact` 与 `promote` 混在一个 token 里(§4.1) |
| 3 | memory 有写无看 | C3 的根只编译出 agent 那一份,`audience: user` 那一半缺 |
| 4 | memory 双轨:`memory_tools.py` vs `memory_center.py` | 同一主体两个 truth,违反协议 §2.1 |
| 5 | 存量数据未迁(M2-exec,须在核心机跑) | — |
| 6 | `project.members` 5 个项目 0 个写 | `visibility` 闸的声明源是空的 |
| 7 | C0 三个槽未声明 | 常驻成本算不出来 |
| 8 | `area` / `goal` 两个海拔无 subject | 见下 |

**`area` / `goal` 刻意不设 subject**:它们是**注意力声明**(`goal/core/*.yaml`),
不积累正文,不满足 §1 定义里"无界增长"那一句。要加必须先证明它有无界积累的正文
——这是出生控制,不是遗漏。

## 12. 下一步(须立 ADR)

本章推翻了两条 accepted 决策,**落地前必须立一条 ADR**:

1. **ADR 0086** 的「持久度三档是唯一组织轴」→ 改为主体四层 + tier 派生。
2. **`context-registry.yaml`** 的「tier 0 刻意不入表」→ 改为 C0 登记但 `federated`。

ADR 之后按 domain-resource-protocol 的 P1 落 `carriers[]` 骨架 + §7 红绿门。

## 13. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 协议归属(A2A/MCP/OC)、读法、不自造清单 | [`context-plane.md`](context-plane.md) §1 §4 §5 |
| 正文住哪 · 谁能看 · 怎么读写 | [`memory-plane.md`](memory-plane.md) |
| 六介质 · 派生物 · 备份三层 | [`storage-plane.md`](storage-plane.md) |
| 文种规则 · install 分发 | [`idp-standards-layer.md`](idp-standards-layer.md) |
| 一级资源的 truth/ops/manager 协议 | [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| C0 三个槽怎么编译 | [`disclosure-plane.md`](disclosure-plane.md) · [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) |
| 五海拔与两横切 | [`concept-hierarchy.md`](concept-hierarchy.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
