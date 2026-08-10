> 📐 **设计深挖 · 非现行真相源。** 本文接续 [`agent-neutral-kanban-selection.md`](agent-neutral-kanban-selection.md)（选型：采用 Backlog.md），把新变量带回**上下文分层**本身，重画三层并**从零重设计第 2 层**。系统当前状态仍以 [`../design/`](../design/) 为准；当前已接受的 Task/DAG/Run authority 仍是 Hermes Kanban（[ADR-0081](../adr/0081-workitem-business-context-hermes-single-task-authority.md)），单期上下文仍是 [ADR-0061](../adr/0061-records-work-plane-two-planes-one-protocol.md) 的工作面五文种。**本文不是实施规范**（实施见 [`../briefs/workitem-context-layer-redesign-spec-and-plan.md`](../briefs/workitem-context-layer-redesign-spec-and-plan.md)），采纳需另立 ADR。

# 上下文三层重画 · 第 2 层（WorkItem 内通信）从零设计

- **设计日期：** 2026-08-11
- **触发变量：** 选型档决定采用 Backlog.md 作中立 card/spec 底座，其 `<!-- SECTION:X:BEGIN/END -->` 定界符把 markdown 的隔离粒度从**文件**降到**节**
- **结论一句话：** 上下文是三层，不是"两面一协议"。第 2 层不是一族文档，是**一张卡上的四条通信边**；层 1 一个字节不动，两层之间只留**一条单向分流边**。

---

## 0. 一页结论

1. **三层各有主体、各有协议、各有寿命**：层 1 = 项目长期文档（主体 project，住 repo）· 层 2 = WorkItem 内通信（主体 workitem，关单即退役）· 层 3 = 项目上浮记忆（主体 project/principal，跨任务累积）。
2. **层 2 切错了轴。** ADR-0061 按**文种**切（spec/plan/acceptance/report/tasks），文种来自 spec-kit / BMAD 的文档标准本体论。而使命句写的是「在人与 agent 协作的**每一道边界**上管理上下文」——该按**边**切。
3. **按边切只有四条边**：继承（上游卡→下游卡）· 续命（手→下一只手）· 发现（手→人+下游）· 验收（手→人）。四条边 = 一张卡上的四个 SECTION。**`plan` 与 `spec` 两个文种直接消失**，`report` 拆成两半。
4. **意图不在这一层。** `/ask` 是命令面 2×2 的左上格、零存储，与 `/do`/`/result`/`/next` 平级；它的产物 `ask{verbatim,premises,not_this}` 挂 **WorkItem**，不是 Card。ADR-0095 不动。
5. **承重的新机制**：上游卡的 `FINDING` 由 Brain **沿 DAG 编译**成下游卡的 `INHERITED`。这是派生物、可重算、按下游裁剪——治 ADR-0061 开篇诊断的那个病（卡间靠传话失真），而不是靠"另开一个文档目录"。
6. **关单 = 分流器**，不是"汇总清单"。四节确定退役，**只逐条问 `FINDING`**，三个出口全部已存在（`docs/adr/` · `docs/design/` · `learn_deposit()`）。
7. **「两面一协议」正式落幕**——它其实已经断了：0096/0098 把工作面搬出 repo（repo CI 够不着），0101 把它拆成两个 component 各带各的 ops。本文只是把账记清楚：**两层两协议**。

---

## 1. 三层

```
   人 ──/ask──▶ 推敲(零存储)      ┌──────────── 命令面 2×2 · 层外 ────────────┐
      ──/do───▶ 落 WorkItem+DAG   │ 编译列 /ask /result · 收敛列 /do /next    │
      ◀─/result 按关注点汇报      │ 详见 design/command-surface.md            │
      ◀─/next  压成可决项         └──────────────────────────────────────────┘

┌── 层 1 · 项目长期文档 ──────────────────────── 住 项目 repo `docs/` ──────────┐
│  design · adr · research · product · runbook · reference                     │
│  主体 project  ·  寿命 系统存续  ·  exposure documented                      │
│  协议 records 标准(frontmatter + context/documents/ops + repo CI)            │
└──────────────────────────────▲───────────────────────────────────────────────┘
                               │ ① 这是个决策      → docs/adr/
                               │ ② 现状变了        → docs/design/
                               │   （关单时逐条分流，判断权在人）
┌── 层 2 · WorkItem 内的通信 ───┴──── 住 `<center>/memory/<project>/<unit>/` ───┐
│                                                                              │
│  WorkItem = Backlog milestone   ← ask{verbatim,premises,not_this} 挂这一级    │
│  Card     = 一个 .md 文件 = 一只信箱                                          │
│                                                                              │
│     ┌─────────────────── card.md ────────────────────┐                       │
│     │ frontmatter  id/status/dependencies/parent/... │ Backlog 原生          │
│     │ ── INHERITED ──  上游卡 → 本卡      audience:agent │ Brain 编译·派生   │
│     │ ── NOTES ─────   手 → 下一只手      audience:agent │ 持 lease 的手     │
│     │ ── FINDING ───   手 → 人 + 下游     audience:human │ append-only  ★    │
│     │ ── ACCEPTANCE ─  手 → 人            audience:human │ 判据建卡写/证据手填│
│     └────────────────────────────────────────────────┘                       │
│              │                              ▲                                │
│              └──── 沿 DAG 编译 ──────────────┘                                │
│                 上游 FINDING ──▶ 下游 INHERITED                               │
│                                                                              │
│  主体 workitem · 寿命 关单即退役 · 协议 Backlog.md(`--json` + SECTION)        │
└──────────────────────────────┬───────────────────────────────────────────────┘
                               │ ③ 跨任务还成立 → learn_deposit()
                               ▼
┌── 层 3 · 项目上浮记忆 ─────────────────── 住 `<center>/memory/<project>/*.md` ┐
│  project-memory(各手 deposit) · global-notes · runlog 🚧planned              │
│  主体 project/principal · 寿命 跨任务累积                                     │
│  写口 learn_deposit → reflux L3   读口 recall_memory / memory_find            │
│  每周 digest → reflect 沉淀成各角色自己的 skill(ADR-0021)                     │
└──────────────────────────────────────────────────────────────────────────────┘

        ┌──────────── oc.db · 定序面，不是一层 ────────────┐
        │ work_lease · attempt · ledger[] · artifact-index │
        │ 身份/scope/policy · record(append-only 回执)      │
        └──────────────────────────────────────────────────┘
```

| | 层 1 | 层 2 | 层 3 |
|---|---|---|---|
| 有哪些 | 六文种 | **四条边（四个 SECTION）** | project-memory · global-notes · runlog🚧 |
| 主体 | project | workitem | project / principal |
| 住哪 | 项目 repo `docs/` | `<center>/memory/<project>/<unit>/` | `<center>/memory/<project>/*.md` |
| 寿命 | 系统存续 | **关单即退役** | 跨任务累积 |
| 协议 | records 标准 | **Backlog.md 契约** | Memory frontmatter + `members_of()` 读门 |
| 谁写 | 人 + agent | 持 lease 的手 · Brain 编译器 | 手（`learn_deposit`） |
| 到 LLM | `documented` | `flowed` | `flowed` |

**层 2 与层 3 住同一个中心 Memory 空间的相邻目录。** 这不是巧合——它让 `learn_deposit` 那条上浮边从「跨物理面搬运」降成「同一棵树里改 `tier: 1 → 3`」，正是 [`memory-plane.md`](../design/memory-plane.md) §4 指出的修法，也是「关单收割一次都没跑通」的直接解。

---

## 2. 层 2 为什么必须重画：它切错了轴

ADR-0061 立工作面时按**文种**切：`spec` / `plan` / `tasks` / `report-*`，模板 vendor 自 spec-kit（GitHub 官方）+ BMAD story。这套文种来自**文档标准本体论**——它回答的是"一份规范文档长什么样"。

[`context-plane.md`](../design/context-plane.md) §2.3 自己已经发现推导不闭合，原话：

> 这一刀解释了为什么 `genres.yaml` 的 `divisions` / `external` / `dir` 是死字段：
> 它们源自 spec-kit / BMAD 的**文档标准本体论**，不是从溢出推导来的。从溢出推，一个都推不出来。

它诊断对了，但**只删了字段，没换轴**——留下的 `spec`/`plan`/`report` 同样推不出来。

而 [`CLAUDE.md`](../../CLAUDE.md) 的使命句写的是：

> 唯一没被稀释的轴，是**在人与 agent 协作的每一道边界上管理上下文**的能力。

**边界，不是文种。** 第 2 层该问的是「**谁在给谁传什么**」，不是「这是一份什么文档」。

### 2.1 穷举：WorkItem 内到底有几条边

| # | 边 | 方向 | 今天靠什么 | 旧文种 |
|---|---|---|---|---|
| — | 意图 | 人 → **WorkItem** | `ask{verbatim,premises,not_this}`（ADR-0095，**层外**） | ~~spec.md~~ |
| 1 | **继承** | 上游卡 → 下游卡 | ❌ handoff summary（0061 开篇诊断的病） | 无 |
| 2 | **续命** | 手 → 下一次进同一张卡的手 | ❌ 无（会话散了就没了） | 无 |
| 3 | **发现** | 手 → 人 + 下游 | `report.md`（无读者） | report |
| 4 | **验收** | 手 → 人 | acceptance | acceptance |

结论刺眼：**旧的五个文种里，两个对应的边根本不存在（继承、续命无承载物），而 `plan` 一条边都不对应。**

- `plan` 不是通信，**plan 是卡的分解本身** = DAG。旧设计抄第二份，是因为 Hermes 的 DAG 人看不见；Backlog 的 DAG（`dependencies[]` + `parent_task_id`）本身就是 markdown，抄的理由消失。
- `spec` 是 WorkItem 的意图 + 卡的 title/description/acceptance criteria，被层外的 `ask` 与 Backlog 原生字段两头吃掉。
- `artifact-index.yaml` 装的是产物 uri/hash/run_id——**运行期事实**，该进 `oc.db`。它是 yaml 文件纯属 ADR-0097 之前没有运行期存储的历史。

### 2.2 新变量的真正杠杆：SECTION，不是 markdown

Backlog.md 值钱的不是"任务是 markdown"（层 3 的 Basic Memory 早就是 markdown-truth 了）。是这个：

```markdown
<!-- SECTION:FINDING:BEGIN -->
<!-- SECTION:FINDING:END -->
```

**它把隔离粒度从"文件"降到"节"。** 旧设计必须为每类东西开一个文件，是因为当时 markdown **文件**是唯一的隔离单位——两只手写同一个文件会互相踩。有了定界符，一张卡可以是**多方共同书写的信箱**，每条边占一节，各写各的、互不覆盖。

于是那句推翻：**单期上下文不需要一个目录，它需要一张卡。**

---

## 3. 设计：卡就是信箱

### 3.1 四个节，每节一条边

| 节 | 边 | 谁写 | 谁读 | `audience` | 关单去向 |
|---|---|---|---|---|---|
| `INHERITED` | 继承 | **只有 Brain 编译器**（派生物） | 本卡的手 | `agent` | 退役 |
| `NOTES` | 续命 | 持 lease 的那只手 | 下一个持 lease 的手 | `agent` | 退役 |
| `FINDING` | 发现 | 持 lease 的那只手，**append-only** | 人 + 下游卡 | `human` | ★ **分流** |
| `ACCEPTANCE` | 验收 | 判据建卡时写、证据手填 | 人 | `human` | 决定能不能关 |

`ACCEPTANCE` 直接复用 Backlog.md 原生的 acceptance criteria + Definition of Done，不新造。

### 3.2 `audience` 是使命句的落点，不是装饰

同一张卡，**两种分辨率、零重复真相**：

- **cockpit / `/next` / `/result`** 只投影 `audience: human` 的两节 —— `FINDING` + `ACCEPTANCE`，恰好是「exception-first、一眼可决」。
- **手（`work_context`）** 只吃 `audience: agent` 的两节 + WorkItem 级的 `ask` —— 意图保真、不被过程噪音淹没。

这正是「上下文编译器：给定接收者 + 任务，编译出恰好保真、恰好不淹的上下文」的最小实现。`@read(audience=)` 已在系统里（commit `10c96de8`），概念不用新造。

### 3.3 写权按边定死，Brain 是唯一写者

| 节 | 写权 | 闸 |
|---|---|---|
| `INHERITED` | 只有 Brain 编译器 | 手写了下次重算即覆盖；卡上标 `derived` |
| `NOTES` | 持 `work_lease` 的手，经 Brain | 无 lease 写 → 拒 |
| `FINDING` | 持 lease 的手，经 Brain，**append-only** | Brain 拒绝 diff 里的删除/改写行 |
| `ACCEPTANCE` | 判据段建卡时写死，证据段手填 | 手改判据段 → 拒 |

**并发不靠后端挡，靠单写者挡**（沿用选型档 §6.4）：先在 `oc.db` `BEGIN IMMEDIATE` 拿租约，再写文件。租约是锁，文件是内容。

---

## 4. 承重机制：`FINDING` 沿 DAG 编译成 `INHERITED`

这是本设计里唯一的新发明。

```
上游卡.FINDING ────── Brain 编译 ──────▶ 下游卡.INHERITED
   （手写的散文，append-only）            （派生、可重算、按下游裁剪）
```

下游卡被领取（`work_next` → 拿 lease）时，Brain 读其 `dependencies[]` 上游卡的 `FINDING`，编译一份写进 `INHERITED`。

三条性质：

1. **派生，不是转发。** 手改了下次重算就没了 → **不产生第二份真相**（继承 ADR-0095 的承重句）。
2. **编译，不是复制。** 按下游卡的 title / acceptance criteria 裁剪，只留相关的 —— 这就是"恰好保真、恰好不淹"落在一个具体动作上。
3. **它治的是 0061 自己诊断的病。** ADR-0061 开篇原话：「长程任务多 session/多手/多角色协作时，**卡间瞬时信息（handoff summary）装不下任务的权威状态**」。它开了一个文档目录来治，**药比病贵**，所以从没跑通。真正的解是让那条边有一个**结构化、可重算的承载物**。

---

## 5. 关单：从"一次汇总"改成"只问 FINDING"

旧设计 §3.1「关单时一次统一判断」+ §3.3「刻意不做硬门」→ 实测**一次都没跑通**（[`memory-plane.md`](../design/memory-plane.md) §0 自述）。

诊断：它把五类东西合成一次判断，而人面对混合清单只会敷衍。

新的：**三节确定退役，只逐条问 `FINDING`。**

```
FINDING 逐条（它天生就是"跑起来才发现的"= 已过滤的候选集）
  ├─ 这是个决策       → docs/adr/            层 1，已有
  ├─ 现状变了         → docs/design/         层 1，已有
  ├─ 跨任务还成立     → learn_deposit()      层 3，已有且接线完整
  └─ 就这件活的       → 随卡 archive，git 留史
```

**第 2 层的关单动作 = 层 2 → 层 1/层 3 的分流器。这是它存在的全部理由。**

收割的输入从"重读全部卡"降成"`FINDING` 的条目列表"——这才是收割能跑通的形状。

**与 `ledger[]` 的分工**（不合并）：

| | `ledger[]` | `FINDING` |
|---|---|---|
| 是什么 | 机器账本，四态闭集 `met/shifted/broken/new`，锚定 `success_criteria` | 手写的散文 |
| 住哪 | `oc.db` | 卡的 SECTION |
| 谁产 | `/result` | 干活的手，随时 append |

关单清单 = `ledger.shifted ∪ ledger.new ∪ FINDING`。ADR-0095 已论证前两档「恰好就是最可能值得留长期的那两类」；`FINDING` 补上「不锚定任何 success_criteria、但重要」的那一类。

---

## 6. 判死清单（全部属层 2；层 1 六文种一个字节不动）

| 死掉 | 理由 |
|---|---|
| `spec.md` | 意图归层外 `ask`（WorkItem 级），其余 = 卡的 title/description/acceptance criteria |
| `plan.md` | plan 就是 DAG。抄第二份的理由（Hermes DAG 人看不见）消失 |
| `tasks.md` | Backlog task 文件本身就是 |
| `report.md` | 拆两半：给人那半 = `FINDING`（卡内、例外优先），给项目那半 = `learn_deposit`。**中间那份"报告文档"没有读者**，这就是收割跑不通的机械原因 |
| `acceptance.md` | 并进卡的 `ACCEPTANCE` 节（Backlog 原生 AC + DoD） |
| `artifact-index.yaml` | 运行期事实 → `oc.db` 表 |
| **§2.3「溢出才写文档」判据在层 2 作废** | 见下 |

### 6.1 最大胆的一条：溢出判据降级

它的前提是「**写文档很贵**，所以要有个阈值决定值不值得写」。SECTION 把写的成本塌到"往卡里 append 一节"，阈值就没有意义了——**四个节恒定存在，可以为空**。

而保留阈值的代价是卡间靠传话、失真——恰是 0061 要治的病。

**溢出这把尺子留给层 1**（什么值得进 `design/` / `adr/`），它在那里仍然完全成立。这不是删掉一个概念，是把它归位到它真正为真的那一层。

---

## 7. 与既有 ADR 的账（逐条）

| ADR | 结论 |
|---|---|
| **0061** 两面一协议 | **容器与文种作废**（五文种 → 四个 SECTION）；**生命周期与积分边继承**（`draft→…→integrated` + 退役必经积分边）。「一协议」正式落幕——但它**已经断了**：0096/0098 把工作面搬出 repo（那道「integrated 后滞留即 CI 红」的门够不着中心 Memory），0101 又把它拆成 `context/documents/ops/` 与 `context/workitem/ops/` 两套机器。本文只是把账记清楚：**两层两协议** |
| **0081** Hermes 单一 Task authority | 由选型档 supersede（Backlog.md + `oc.db`），本文不重复 |
| **0095** `/ask` `/result` 编译前后端 | **完全不动。** `/ask` 零存储、`ask{}` 挂 WorkItem、`ledger[]` 留 `oc.db`。上一轮草案曾拟把 `ask` 下沉成卡的 SECTION，**已撤销**——那是把 WorkItem 级的东西塞进 Card 级 |
| **0096** `work://` scheme | **身份保住**，`work://<project>/<wi_id>-<slug>` 一个字节不改，**存量 106 件零迁移**；换的只是 unit 内部布局（5 个文件 → `tasks/*.md`） |
| **0098** 位置是常量 | 完全继承：中心 Memory 落点、`oc-work-bus`/`locations` 保持退役、Hand/Engine/机器不进文件 |
| **0091** owner × visibility | 完全继承：`members_of()` 唯一判据源，卡的可见性走它 |
| **0101** context 总-分-分 | `context/workitem/` component 保留，内容换成 Backlog 卡的 schema 与编译器；`context/documents/` 不动 |
| **0021** reflux | **层 3 的既有出口**，本设计直接接上去，不改它 |
| **0062** 判断权在人 | 继承：关单分流**不做硬门**，产清单、人来判 |

**不撞 `/workspace:ro`**：落点在中心 Memory（Brain 可写），不在项目 repo。这同时是 ADR-0095 当年把 `ask` 落 store 的第一条理由——它在新落点下自然消解，所以 `ask` 留 store 或挂 milestone 都不再受这条约束，可按 WorkItem 级归属单独定。

---

## 8. 落点与不变量

```
<center>/memory/<project>/          ← Brain 可写；层 2 与层 3 相邻
  <wi_id>-<slug>/                   ← WorkItem = Backlog milestone
    tasks/<card-id>.md              ← 卡 = 信箱（四个 SECTION）
    archive/                        ← 关单后卡去这里，git 留史
  *.md                              ← 层 3 项目记忆（已有，不动）
  _global/                          ← 跨项目（已有，不动）
```

四条不变量：

1. **`work://` 是身份，位置是常量**（0096 + 0098）。
2. **Brain MCP 是唯一写者**；手一律不碰文件（0089 状态写入单点定序）。
3. **先在 `oc.db` 拿租约，再写文件**；租约是锁，文件是内容。
4. **层 2 稳态近乎空** —— 卡关完就 archive，和旧设计「`docs/work/` 空是设计稳态」同理，这条继承。

---

## 9. 硬前置与改口条件

**必须先验证（阻断门）**：Backlog.md 的 task 目录能否配置到项目 repo 之外、指向 `<center>/memory/<project>/<unit>/tasks/`。

- 能 → 按本文落地。
- 不能 → 退到 **B 方案**：只借它的**文件格式与 SECTION 约定**，自己写一个薄 parser 直接读写 markdown，不用它的 CLI。glue-only 仍成立（借的是格式不是引擎），但白拿的东西少一半（失去 `--json` 契约、board/browser 界面、版本纪律），且要自己养一个 parser 的维护成本。**这是取舍，不是灾难**——四条边的设计与落点在 B 方案下逐字不变。

以下任一成立则本设计需重估（诚实记账）：

- SECTION 的并发编辑在 Brain 单写者之外仍有漏洞（例如 `backlog task edit` 重写整个文件而非就地改节）；
- `FINDING → INHERITED` 的编译实测产出的是噪音（下游被上游发现淹没）→ 退回"人工挑选转发"，那样第 2 层就只剩"信箱"，没有"编译器"，本设计的一半价值消失；
- 关单分流实测里，人对 `FINDING` 清单同样敷衍 → 说明问题不在"清单太杂"，判据要重找；
- 核心机无法接受 Node/Bun 运行时 → 走 B 方案。

---

## 10. 结论

1. **上下文是三层，不是两面。** 层 1 项目长期文档 / 层 2 WorkItem 内通信 / 层 3 项目上浮记忆，各有主体、协议、寿命。
2. **层 2 按边切，不按文种切。** 四条边 = 一张卡的四个 SECTION；`spec`/`plan`/`tasks` 三个文种直接消失，`report` 拆两半。
3. **意图在层外。** `/ask` 与 `/do`/`/result`/`/next` 平级，产物挂 WorkItem 不挂 Card，ADR-0095 完全不动。
4. **一条新机制承重**：`FINDING` 沿 DAG 编译成下游 `INHERITED` —— 卡间通信第一次有了结构化、可重算的承载物。
5. **一条边连接三层**：关单时 `FINDING` 逐条分流到 `adr` / `design` / `learn_deposit` / archive。层 2 存在的全部理由就是当这个分流器。
6. **层 1 一个字节不动。** 六文种、`documented` 那道闸、`selftest_doc_lifecycle.py` 全部原样。
7. **下一步是前置验证 + 窄 spike + ADR，不是迁移**（见 briefs）。
