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
7. **P0 前置验证已完成**（§9，2026-08-11 实测 v1.50.1）：落点走 `BACKLOG_CWD` + `--no-git`（不用 symlink、不依赖任何缺口）；`task edit` 就地改、自定义 SECTION 安全；**WorkItem = 一整个 Backlog project，不是 milestone**（这条修正了本文原稿）。
8. **「两面一协议」正式落幕**——它其实已经断了：0096/0098 把工作面搬出 repo（repo CI 够不着），0101 把它拆成两个 component 各带各的 ops。本文只是把账记清楚：**两层两协议**。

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
│  WorkItem = 一整个 Backlog project(§9.1)← ask{verbatim,premises,not_this} 挂此级│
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
  <wi_id>-<slug>/                   ← WorkItem = 一整个 Backlog project（§9.1 修正）
    backlog/                        ←   BACKLOG_CWD 指这一级，--no-git
      config.yml
      tasks/<card-id>.md            ← 卡 = 信箱（四个 SECTION）
      archive/                      ← 关单后卡去这里
  *.md                              ← 层 3 项目记忆（已有，不动）
  _global/                          ← 跨项目（已有，不动）
```

**实测落点**（§9.1）：`BACKLOG_CWD=<unit> backlog init --no-git` 之后，卡文件落在 `<unit>/backlog/tasks/`，unit 目录里不含 `.git`，不需要 symlink。

四条不变量：

1. **`work://` 是身份，位置是常量**（0096 + 0098）。
2. **Brain MCP 是唯一写者**；手一律不碰文件（0089 状态写入单点定序）。
3. **先在 `oc.db` 拿租约，再写文件**；租约是锁，文件是内容。
4. **层 2 稳态近乎空** —— 卡关完就 archive，和旧设计「`docs/work/` 空是设计稳态」同理，这条继承。

---

## 9. P0 前置验证结果（2026-08-11 实测，Backlog.md v1.50.1）

三个未知数全部有实测答案。**A 方案成立，B 方案不启用。**

### 9.1 ① 落点：能，而且有比预想更干净的路

三条路逐一实测：

| 路 | 结论 | 证据 |
|---|---|---|
| `backlog_directory` 直接指仓外 | ❌ **不行** | `src/utils/backlog-directory.ts:189-206` 是**纯词法检查**：绝对路径（`:194`）与 `..`/`../` 前缀（`:202`）一律返回 `null` 被忽略。上游 `ADVANCED-CONFIG.md:65` 逐字写明 |
| 相对路径 + symlink 逃逸 | ⚠️ **能用但不推荐** | 上游文档明说「a relative path that symlinks outside the repository is accepted」，实测卡文件确实落在仓外。但它靠的是"只做词法检查"这个缺口，**上游一次收紧就断** |
| **`BACKLOG_CWD` + `--no-git`** | ✅ **采用** | 把 Backlog 的项目根直接设成中心 Memory 的目录。不需要 repo、不需要 symlink、不依赖任何缺口。实测落在 `…/<unit>/backlog/tasks/*.md`，目录里连 `.git` 都没有 |

**这条同时纠正了本文一个隐含错误**：原稿假设 Backlog 的"项目"必须是代码仓，于是把 WorkItem 映射成 milestone。实测它的项目根是**任意目录** ——

> **修正：WorkItem = 一整个 Backlog project（根在 unit 目录），不是 milestone。**

理由：这样 `work://<project>/<wi_id>-<slug>` 仍解析到一个**自足**的目录（ADR-0096「ref 是身份」保住、存量零迁移的承诺才成立），关单退役 = 整个目录 archive。代价是没有跨 WorkItem 的原生看板——但**跨 WorkItem 的人面视图本来就是 cockpit 的职责**，不该外包给 Backlog。milestone 因此空出来，留给 WorkItem 内部的分组。

### 9.2 ② 编辑粒度：就地改，自定义节安全

手工往卡里追加一个 `<!-- SECTION:FINDING -->` 节，再跑 `backlog task edit TASK-1 -s "In Progress"`，完整 diff 只有 frontmatter 两行（`status` + 新增 `updated_date`），**自定义节原样存活**。

→ append-only 的 `FINDING` **不需要** Brain 侧"先读后合并"，P3 的写权闸可以直接建在 diff 检查上。

### 9.3 ③ 运行时：开发机通过，核心机待人确认

`npm i backlog.md` 只拉 2 个包，v1.50.1 在本机 node 下直接可跑。**核心机的部署清单仍需人确认**——这条不是技术问题，是运维决定。

### 9.4 顺带查到的五件事（会改 P3 的形状）

1. **`--json` 带 `schemaVersion: 1` + `kind`** —— 版本化契约坐实，不是 README 吹的。
2. **原生字段比预想多**：`implementationPlan` / `implementationNotes` / `finalSummary` / `comments` / `references` / `modifiedFiles`。**`implementationNotes` 基本就是本文设计的 `NOTES` 边**，`finalSummary` 覆盖 `FINDING` 的一部分。**P3 必须先核对能不能直接复用原生字段，少造自定义 SECTION** —— glue-only。
3. **`milestone add / archive` 齐全**，`task edit --milestone` 实测通过。按 §9.1 的修正，milestone 改作 WorkItem 内部分组。
4. **Backlog.md 里没有任何数据库 —— 这条必须写死，因为它最容易被误读成"markdown + db 一体"。**
   实测两遍：`package.json` **零** sqlite / better-sqlite3 / drizzle / prisma 依赖；`src/` 下**没有一个** `.ts` 文件提到 sqlite；实跑之后 unit 目录里只有 `config.yml` + `.md` 文件 + 几个空目录，**一个数据库文件都没有**。

   > **`oc.db` 是 OC 自己的（ADR-0097），与 Backlog.md 无关，Backlog.md 也不知道它存在。**

   「SQLite 定序，Markdown 承载」描述的是 **OC 把两个独立的东西拼起来**，不是 Backlog.md 的内部结构：

   ```
   Backlog.md（上游给的）  → markdown 卡：spec · DAG · 验收 · 四条边
   oc.db（OC 早就有的）    → lease · attempt · ledger · 身份 · 审计
   Brain MCP               → 唯一写者，把两边缝在一起并定序
   ```

   **这正是选它的理由**：它自带数据库就跟 Veritas 一个毛病了——真相住进别人的私有 schema，上游一停更你失去唯一的读取器。它没有 db，所以它停更你只失去一个 CLI（选型档 §3.1 那条定序判据）。
5. **它有自己的文件锁，但不能拿来定序。** `src/file-system/operations.ts:570,626`：`.locks/` 目录，用 `proper-lockfile`，按 task 粒度加锁（`.locks/task-<id>`）。
   这是**顺手的第二道保险**——即使有东西绕过 Brain 直接调 CLI，文件级别也不会写坏。但它挡的是「同时写坏一个文件」，**挡不住「两只手都以为自己领到了这张卡」**。定序仍然只能是 `oc.db` 的 `BEGIN IMMEDIATE`（§3.3 / 选型档 §6.4）。**P3 不得把它当成并发正确性的依据。**

### 9.5 接入形态：读不走进程，写走 CLI（2026-08-11 实测）

> 触发这次调研的约束：**未来可能有 50 个项目同时进行**，不可能起 50 个进程。

#### 9.5.1 不接它的 MCP —— 判据是**访问模式**，不是"它不支持多项目"

⚠️ **先撤回一个错误说法**：本文初稿写过「它只服务一个 project」，这会误导。**它支持多项目，而且是刻意设计的。**

上游 README:268 原话：

> The server finds the active project from your client's MCP roots, and **re-resolves when you switch workspace or worktree. A single user-scope server covers every repo.**

「多项目」要拆成三个不同的问题：

| 问题 | 答案 |
|---|---|
| 能维护多个项目、任意目录吗？ | ✅ **完全可以**。`--cwd` / `BACKLOG_CWD` 指到任意目录，无状态 |
| 一个 MCP server 能覆盖多个 repo 吗？ | ✅ **上游明确支持**，靠 roots 跟随 + re-resolve |
| 一个 server 能**并发**服务 50 个项目吗？ | ❌ 不行。它是「跟随当前活跃 workspace」，一次一个活跃项目 |

机制在 `src/mcp/server.ts:174-187`：遍历客户端 roots，命中第一个有效项目就 `return`；内部只有一个 `filesystem.rootDir`（`:236`），切换靠 `reinitializeProjectRoot()`（**dispose ContentStore + 重建**）。

**真判据是两种访问模式不匹配**：

- **编辑器场景**（它为之优化）：同一时刻**一个**活跃项目，切换是人的动作，低频，re-resolve 一次没问题。
- **OC 座舱**：每次刷新要**并发扫 50 个项目**。这不是"切换活跃项目"，是"同时看全部"。用 re-resolve 去做 = 每扫一个项目重建一次语料，**比起进程还慢**。

而后者根本不需要进程 —— 直接读 markdown，17ms 扫完 1000 张卡。

#### 9.5.1b 顺带修正一个更大的命名错误：**Backlog.md 不是 kanban**

它的原生目录分类是：

```
tasks/  drafts/  completed/  archive/    ← 任务
milestones/                              ← 分组
docs/                                    ← 文档
decisions/                               ← 决策（就是 ADR：status + ## Context + ## Decision）
```

`MANIFESTO.md` 自称 **"Markdown-native task manager for humans and AI agents"**，核心循环是：

```
capture intent → review scope → plan → review → execute → verify → preserve the record
```

**全是"让工作可被审查"，没有一个词是调度。** 它的真实形状是**一个 markdown 的项目工作区**，不是看板。

选型档标题叫「中立 Kanban 选型」，这个框架从一开始就偏了 —— 它把这件事框成"换一个看板"，而实际做的是「**换一个 markdown 承载层 + 把定序权收回 `oc.db`**」。选型档 §6 的一句话架构其实早就说清了：`oc.db` 决定"谁现在能动"，Backlog.md 承载"这件事是什么、算不算完成"。**Backlog 从来没被安排当 kanban。**

**那"看板"由谁演？** 2026-08-11 创始人拍板：**`oc.db` + cockpit，即 OC 自己**。理由 —— 看板在 OC 里从来不是可采购的部件，它 = `oc.db` 的定序 + cockpit 的 `BOARD_ACTIONS` 闭集 + persona 失明 + `pending.py` 的「座舱能力与执行体无关」。这四样任何外部看板都给不了，而 OC 已经全有。

被否掉的两条：

- **把 Veritas 拉回来当看板** —— 买回来的正是被稀释的那一轴（claim/lease 状态机，`oc.db` 已在生产），代价是任务真相进入 2 watcher / 95% 单人 / 6.5 个月的私有 schema，且与 Brain MCP 争控制面、产生两个真相源。§3.1 那条「选谁死了你还活着」直接否掉。
- **Hermes 留任看板** —— 最短路径（S4 整个跳过、风险塌一个数量级），但 authority 仍锁在 Hermes 的 SQLite，368 行补偿层一条不拆，「不锁死」没解决。**作为降级方案记在这里，不作为当前计划。**

> 📌 **顺带记一笔（本轮不做）**：Backlog 的 `docs/` + `decisions/` 正好压在 OC 的**层 1**（六文种，`adr` ≈ `decisions`）——它**跨层 1 和层 2**。本轮范围仍是「层 1 一个字节不动」，但层 1 将来有被它收编的可能，那是另一个决策。

#### 9.5.2 四个方案的实测

| 方案 | 扫一遍 50 项目 | 常驻进程 |
|---|---|---|
| CLI 每项目一次 | **10.8 s**（10 项目实测 2.16s 外推） | 0 |
| **Brain 直接读 markdown + frontmatter** | **17 ms**（200 卡实测 3.4ms 外推 1000 卡） | **0** |
| 50 个常驻 MCP server | 快 | 50 进程 + **50 个 inotify 实例**（本机 `max_user_instances=128`，吃掉 40%） |
| 1 个常驻 server 轮流切 root | 每切一次重建语料；且 roots 是**客户端能力**不是每调用参数 —— 逆着设计用 | 1 |

**635 倍差距（17ms vs 10.8s）。读不该走进程。**

⚠️ 一处自我更正：200ms 的大头是 **97MB Bun 静态二进制的进程启动**，不是它干的活。所以"CLI 慢"不是"换常驻进程"的理由，是**"别把读放进进程"**的理由。

#### 9.5.3 定案

```
读  →  Brain 直接读 markdown + frontmatter        17ms/1000 卡，零常驻进程
写  →  backlog CLI（BACKLOG_CWD 指到该项目）      200ms/次，只在真写时付
MCP →  不接
```

**写仍然复用它全部的东西**：ID 分配、依赖校验、状态机、lifecycle 文件移动、`.locks`。一行不重写。只是不把**读**路由进它的进程。写是 agent 节奏（一张卡一次），200ms 无感；读是控制面节奏（座舱每次刷新扫全量），必须快。

**这条同时解除了 §9.1 布局决定上的压力**：既然读不需要"一个 root 装得下全部"，布局就不再被进程模型绑架，**WorkItem = 一个 Backlog project 的结论维持不变**。

#### 9.5.4 两个必须记的风险

**① 直接读可能读到半截文件。** `file-system/operations.ts:745` 等处是 `await Bun.write(filepath, content)` —— **就地写，不是 tmp+rename**。上游自己知道，`utils/task-watcher.ts:91` 的应对是重试 + settle 延迟。

**我们这边它是关的，因为 Brain 是唯一写者**：它知道自己何时在写哪张卡，进程内串行化即可，`.locks` 再兜一层。

> 反过来说：**哪天允许手绕过 Brain 直接写卡，这个风险立刻回来。** 这给 P3 的「单写者不变式」验收加了一条真实后果，不只是洁癖。

**② 解析契约归我们了。** 走 `--json` 时 frontmatter 变形由上游吸收；直接读 = **我们自己拥有解析器**，上游改了字段形状我们会**静默读错**。

缓解（便宜）：只解析稳定字段（`id` / `title` / `status` / `dependencies` / `parent_task_id` / `milestone` / `ordinal`）+ 一个**每次升级跑一次**的对账 selftest（同一项目，直接解析 vs `--json`，比对结果）。**不是每次调用付，是每次升级付。**

### 9.6 改口条件（仍然有效）

- 上游收紧 symlink 的词法检查 → 不影响，我们没走那条路；
- `BACKLOG_CWD` 或 `--no-git` 在某次 minor 升级里语义变更 → 落点要重议（这是本方案对上游的**唯一**硬依赖点，值得单独盯）；
- `FINDING → INHERITED` 的编译实测产出的是噪音（下游被上游发现淹没）→ 退回"人工挑选转发"，那样第 2 层就只剩"信箱"、没有"编译器"，本设计一半价值消失；
- 关单分流实测里人对 `FINDING` 清单同样敷衍 → 问题不在"清单太杂"，判据要重找；
- 核心机拒绝 Node 运行时 → 退 **B 方案**（只借文件格式与 SECTION 约定，自己写薄 parser）。四条边的设计与落点在 B 方案下逐字不变，只是失去 `--json` 契约、board/browser 界面与上游的版本纪律。

---

## 10. 结论

1. **上下文是三层，不是两面。** 层 1 项目长期文档 / 层 2 WorkItem 内通信 / 层 3 项目上浮记忆，各有主体、协议、寿命。
2. **层 2 按边切，不按文种切。** 四条边 = 一张卡的四个 SECTION；`spec`/`plan`/`tasks` 三个文种直接消失，`report` 拆两半。
3. **意图在层外。** `/ask` 与 `/do`/`/result`/`/next` 平级，产物挂 WorkItem 不挂 Card，ADR-0095 完全不动。
4. **一条新机制承重**：`FINDING` 沿 DAG 编译成下游 `INHERITED` —— 卡间通信第一次有了结构化、可重算的承载物。
5. **一条边连接三层**：关单时 `FINDING` 逐条分流到 `adr` / `design` / `learn_deposit` / archive。层 2 存在的全部理由就是当这个分流器。
6. **层 1 一个字节不动。** 六文种、`documented` 那道闸、`selftest_doc_lifecycle.py` 全部原样。
7. **前置验证已过**（§9）：A 方案成立，落点 `BACKLOG_CWD` + `--no-git`，WorkItem = Backlog project。**下一步是窄 spike + ADR，不是迁移**（见 briefs）。
