# 上下文三层 · 第 2 层重画 —— 实施计划

> **设计依据** = [`research/workitem-context-layer-redesign.md`](../research/workitem-context-layer-redesign.md)（三层图 + 第 2 层从零设计）
> **选型依据** = [`research/agent-neutral-kanban-selection.md`](../research/agent-neutral-kanban-selection.md)（Backlog.md + `oc.db` 定序）
> **权威决策** = ⛔ **尚无 ADR**。本计划的 P0–P2 是**为立 ADR 收集证据**，P3 起才需要 ADR 落定。
>
> **这份文档给谁**：一个逐步照做的实现者。遇到本文没规定的设计选择，回设计档找判据；判据也没覆盖的，**停下来问，不要自己发明**。

---

## 0. 五条不可破的法则

1. **P0 是阻断门。** 前置验证不过就不进 P1，改走 B 方案（只借格式不借 CLI）。**不许"先做着看"**。
2. **Brain MCP 是唯一写者。** 任何阶段都不许让手直接改卡文件。手绕过 Brain 改 `.md` 必须被检出（文件哈希 / git 状态核对），不能静默生效。
3. **先在 `oc.db` 拿租约，再写文件。** 租约是锁，文件是内容。顺序反了就是并发 bug。
4. **层 1 一个字节不动。** 本计划任何一步都不许改 `docs/design/` 的六文种、`context/documents/`、`selftest_doc_lifecycle.py`。
5. **ADR 落定前不改 `docs/design/`。** P7 之前 design 目录只读。

---

## 1. 阶段总览

| 阶段 | 干什么 | 出口 | 阻断后续? |
|---|---|---|---|
| ~~**P0**~~ | ~~前置验证：三个未知数~~ | ✅ **已完成** → 走 A 方案 | — |
| **P1** | 窄 spike：并发领取 + 崩溃 reclaim | 验收 3/4/8 条通过 | ✅ 阻断 P3+ |
| **P2** | `oc.db` `work_lease` 从建议性升格为权威 | 定序面就位 | ✅ 阻断 P3+ |
| **P2c** | **拆卡**：手是规划者（权限面已就绪），修私有 API 依赖 + 建 `plan://contract` | 拆卡脱离 Hermes | ✅ 阻断 P2b |
| **P2b** | **authority 换人**：`kanban_tools` 后端从 Hermes 换成 Backlog + `oc.db` | Hermes kanban 退役 | ✅ 阻断 P6/P7 |
| **P3** | 卡 = 信箱：四个 SECTION + 写权闸 | 层 2 的载体就位 | ✅ 阻断 P4/P5 |
| **P4** | `FINDING → INHERITED` 沿 DAG 编译器 | 卡间通信就位 | — |
| **P5** | 关单分流器（→ adr / design / learn_deposit） | 三层连通 | — |
| **P6** | carrier 表 / 文种闭集收敛 + 旧文种退役 | 声明面对齐 | — |
| **P7** | 立 ADR + 改 `docs/design/` | 成为现状真相 | — |

**P1 与 P2 可并行**（P1 考的是端到端，P2 改的是 `work_lease` 的授权语义）；**P4 与 P5 可并行**。

**P3–P5（层 2 的四条边）与 P2b（authority 换人）是两条独立的线**，且贵的那条可以后付：`FINDING → INHERITED` 值不值，在 Backlog.md 单机上就能验完，不需要先动一行 brain-mcp。P2b 的报价见 §4.5 与附录 A。

---

## 2. P0 —— 前置验证 ✅ 已完成（2026-08-11，v1.50.1）

**结论：A 方案成立，B 方案不启用。** 完整证据见设计档 §9，此处只留结论与它对后续阶段的改动。

| # | 问题 | 结论 |
|---|---|---|
| **① 落点** | ✅ **走 `BACKLOG_CWD` + `--no-git`**，项目根直接设成 unit 目录。`backlog_directory` 指仓外**不行**（`src/utils/backlog-directory.ts:189-206` 纯词法检查，绝对路径与 `..` 一律忽略）；symlink 逃逸能用但依赖上游那个缺口，**不采用** |
| **② 编辑粒度** | ✅ **就地改**。`task edit -s` 的 diff 只动 frontmatter 两行，手工加的自定义 SECTION 原样存活 |
| **③ 运行时** | ⚠️ 开发机通过（`npm i backlog.md` 拉 2 个包）；**核心机部署清单仍待人确认** |

### 2.1 P0 带来的三条计划改动

1. **WorkItem = 一整个 Backlog project，不是 milestone。** unit 目录自足 → `work://` 身份不变、存量零迁移成立、关单退役 = 整个目录 archive。milestone 空出来改作 WorkItem 内部分组。**P3 与 P6 按此重算。**
2. **P3 必须先核对原生字段再造自定义 SECTION。** 上游已有 `implementationPlan` / `implementationNotes` / `finalSummary` / `comments` / `references` / `modifiedFiles`——`implementationNotes` 基本就是 `NOTES` 边，`finalSummary` 覆盖 `FINDING` 一部分。**glue-only：能复用就不造。**
3. **`FINDING` 的写权闸可以直接建在 diff 检查上**（②的直接后果），不需要 Brain 侧"先读后合并"。

### 2.2 唯一需要盯的上游依赖点

`BACKLOG_CWD` 与 `--no-git` 的语义 —— 本方案对上游的**唯一**硬依赖。升级前先跑一次 §2 的落点验证。

---

## 3. P1 —— 窄 spike

### 3.1 场景（一次跑完，不拆）

```
一个 WorkItem
  └─ Backlog milestone
       ├─ 卡 A ──┐
       ├─ 卡 B ──┴─▶ 卡 C   （C 的 dependencies = [A, B]）
两只手并发领取 A 与 B
  └─ 手 1 在 A 干到一半崩溃
       └─ 租约过期 → 手 2 reclaim A → 完成
            └─ 手 1 迟到的 complete 被拒
全程 Brain 单写
```

### 3.2 验收（沿用选型档 §7.1，考场换成 `oc.db`）

| # | 断言 |
|---|---|
| 3 | 两只手并发领同一张卡，**只有一个**拿到 lease |
| 4 | 手崩溃后租约到期可被 reclaim；**原持有者迟到的 complete 被拒**（run-id 守卫） |
| 8 | runner 走**同一** claim 契约，不是第二条路径 |
| 13 | **单写者不变式**：手绕过 Brain 直接改 `.md` 被检出，不静默生效 |
| 14 | **上游消失演练**：卸载 `backlog` CLI 后，人仍能读懂并手工推进任务；Brain 降级路径明确 |

第 13、14 条是本方案新增的两条，第 14 条是「不锁死」的实测。

### 3.3 明确不做

- 不迁移任何存量数据。
- 不接 cockpit（P1 只在 CLI 层验证）。
- 不实现四个 SECTION（P1 用裸卡，只考 claim 语义）。

---

## 4. P2 —— `work_lease` 升格为权威

### 4.1 现状

`brain-mcp/domains/work/work_lease.py` 已实现：`BEGIN IMMEDIATE` 内的过期淘汰 + 判定 + 续租/新领、TTL 45min（`OC_WORK_LEASE_SECS`）、holder 身份（`user/hand`）、终态即时 `release()`。

模块 docstring 自述它是**建议性乐观锁**，理由逐字是：**bridge 仍是 run 的唯一持有者（ADR-0010），租约只影响 `work_next` 的呈现，不写 board、不碰原生状态机。**

### 4.2 改什么

**只改授权语义，不改事务实现。** Hermes 降为平级手之后，同一张表、同一段事务自然成为权威 claim：

1. 租约成为**领卡的必要条件**——无 lease 不得写任何 SECTION、不得置终态。
2. 卡状态迁移改由 Brain 在**同一事务**里定序（原先让位给 Hermes 原生状态机）。
3. 保留 `bridge.py` 已有的 120s 心跳 + 7 天沉默 auto-block + run-id 守卫，**接到新的定序点上**。
4. 更新 docstring —— 它现在是权威 claim，旧的自述会误导下一个读代码的人。

### 4.3 验收

- P1 的 3 / 4 / 8 条在**升格后**重跑仍通过。
- `record` 表的 append-only 回执照常产生，无缺口。

### 4.4 明确不做

- **不动 Hermes 的 `kanban.db`**（延续 `runtime-storage-plane.md` §9）。
- 不改 TTL 默认值。
- 不引入第二套 Task 状态。

---

## 4.4b P2c —— 拆卡：手是规划者，OC 编译上下文 + 校验 + 写图

> **先纠一个容易走偏的说法：Hermes 从来没"负责拆卡"。** 拆卡早在 ADR-0089 就切成两半，且**你要的终态在权限面上今天已经成立**。本节只列剩下的四件事。

### 4.4b.1 已经到位的（不用做，别重做）

```python
# kernel/boundary/persona.py:130 · :236
PLAN_INTENTS = frozenset({"team_commit"})
HAND_SURFACE = {...} | READ_TEAM | HAND_WORKITEM_INTENTS | PLAN_INTENTS | UNDO_INTENTS | ...
```

- **任何手都能落卡**：`team_commit` 已从 cockpit-only 移进手面（ADR-0089 ①）
- **手能看见团队**：`READ_TEAM` 在手面 —— 这是"靠对 team 的运用"的前提
- **手看不见整板**：`recall_board` 整板失明保持关闭（ADR-0089 ②「规划一件新活需要看见团队，不需要看见别人的卡」）
- **手能作废自己落的卡**：`UNDO_INTENTS` 随之开放（`persona.py:141`）
- **溯源**：`planner_ref`（非 identity、可变，为了能表达「A 帮 B 拆 B 的活」）

### 4.4b.2 现行模式就是「暴露信息 → 手自己规划」

`team/core/commands/do.md:42-47` 逐字：「**拆图前先读路由面**：优先读 `team://surface/{project}` 取本项目 roster…… **不需要也不应该**在 `/do` 里再维护一份静态角色目录（**会漂移**；路由面 live 查 roster 已经零漂移）」

```
手读 team://surface/{project}   ← 把 team 暴露给它（live，非快照）
   ↓  手自己规划（手是主语，OC 没调任何 planner）
   ↓  给人看草案（一次摊开、一次点头）
team_commit(subtasks=[...], planner_ref=...)   ← OC 只做校验 + 写图
```

**`_default_decompose`（Hermes aux LLM）是另一条老路**——那条才是"OC 调 LLM 去拆"。终态只保留上面这条。

### 4.4b.3 要做的四件事

| # | 做什么 | 大小 | 为什么必做 |
|---|---|---|---|
| **1** | `plan_tools.py:346-351` 借 Hermes **私有 API**（`_kd._build_roster` / `_resolve_default_assignee` / `_normalize_assignee_choice`）解析 assignee → 换成 OC 自己的 `domains/team/team_tools.py`（`roster_query` / `roster_role_names` / `role_executor` 现成） | 三行换三行 | **Hermes 一降级这里直接崩**；且换完拆卡才真的靠 OC 的 team。⚠️ 这处**不在 `kanban_tools` 那 41 个函数里**，是独立接缝 |
| **2** | 废掉 `_default_decompose` 老路 + 删 `plan_tools.py:10-13` 的 Engine-① soft warn | 小 | 留着会对每次拆卡报假警。**代价要认**：拆卡从便宜引擎（ADR-0002 ①）搬到强模型上 —— 已由创始人拍板接受 |
| **3** | 写图原语 `kb.decompose_triage_task` → Backlog `task create --dep` | P2b 里最简单的一个 | 不含 LLM，输入契约（`_normalize_subtasks`）已标准化，lab 实测 `--dep` 通 |
| **4** | **补原子性** —— `decompose_triage_task` 是「整批原子建图」（`plan_tools.py:289`），Backlog 是一张张 `task create`，建到一半崩会留半张图 | 中 | 两个解法：借 Backlog 原生的 `drafts/`（先全建 draft 再批量转 To Do），或在 `oc.db` 记图意图、全建完才标 committed |

**顺带的好消息**：`plan_tools.py:384` 那条**追加路径**（往已拆过的 root 补卡）今天就不调 `decompose_triage_task`，是"直接建子卡 + 连边到 root" —— **跟 Backlog 的模型天然一致，一行不用改**。

### 4.4b.4 新增一件：`plan://contract` —— 把拆卡规则从报错里提进上下文

**这是本节唯一的新建项，也是杠杆最大的一条。**

手今天从 `team_commit` 的 docstring 只拿到**形状**（`subtasks=[{title, body?, assignee?, depends_on?(0-based)}]`），而真正的**约束**只存在于 Python 的报错里 —— 手靠撞墙学规则：

| 规则 | 手今天怎么知道 |
|---|---|
| assignee 必须是真 profile，否则卡被 dispatcher 判 nonspawnable **搁死** | 违反后读报错 |
| `depends_on` 不能越界 | 违反后读报错 |
| 不能自环 | 违反后读报错 |
| **A→B→A 两步环拦不住**（`plan_tools.py:308` 自己承认） | **谁都不知道**，落进去就是坏图 |
| 粒度判据（一张卡多大算合适） | 没有 |

ADR-0089 ④ 把静默丢弃改成显式报错是改进，但仍是**事后告知**。这是一道没被压住的边界熵，且正在人机协作最核心的那条边上。

换 Backlog 后规则还会变多：原生字段（AC / DoD / milestone / labels / ordinal）拆的时候要不要顺手填、没有整批原子建图所以图要能分批落、id 格式与 prefix。

**建一个手在拆之前就读到的资源，与 `team://surface/` 并列**：

```
手拆图前读两样：
  team://surface/{project}   ← 有哪些角色、各自能干什么     （已有）
  plan://contract            ← 拆成什么形状、哪些是硬约束   （待建）
```

内容 = 上表的正面表述 + 已知拦不住的坑 + 粒度判据。**不新建概念**，它就是 `_normalize_subtasks` 那些报错的正面版本。

⚠️ 新增 ref scheme 必须**五处同时登记**（`memory-plane.md` §2 那道闸，`selftest_ref_schemes.py`）—— 若不想付这个代价，就把内容塞进已有的 `team://surface/{project}`，不新开 scheme。

**验收（可量化，不靠感觉）**：手拆一次，数 `_normalize_subtasks` 的报错次数。今天 > 0，加了之后应趋近 0。

### 4.4b.5 明确不做

- **不做座舱看板上直接触发拆卡** —— ADR-0089 ⑥ 已判：那要往 `BOARD_ACTIONS` 闭集加动作，正面撞 ADR-0083 §3「改依赖边 = 改执行计划，风险等级完全不同」，需单独立项。
- **不丢 `planner_ref`。** 平级 ≠ 拆得一样好；某只手拆的图老要返工时，它是唯一能让你看出来的东西。

---

## 4.5 P2b —— authority 换人（本计划最贵的一步）

### 4.5.1 接缝比预想窄

| 事实 | 实测 |
|---|---|
| Hermes 的 kanban 入口 | `hermes_native.kb()`，**非测试代码只有 3 个调用点**：`execution_adapter.py` · `housekeeping.py:29` · `bridge.py:83` |
| 真正的大件 | `domains/execution/kanban_tools.py` **1160 行 / 41 个公开函数**，其中 **38 个有活调用点**（死的只有 `find_by_created_by` · `instantiate_template_graph` · `cancel_subgraph`） |
| 直接调用方 | **16 个非测试文件** |
| 现成的回归网 | **36 个测试文件**提到 kanban |
| 耦合方式 | `kanban_tools.py:3-6` 自述它 wrap 的是 `hermes_cli.kanban_db` —— **OC 直接读写 Hermes 的 SQLite**，不是调它的 API。ADR-0033 的纪律只把 import 收成一个口子（`hermes_native`），口子后面仍是 41 个函数对别人的 schema 下 SQL |

⚠️ 上述调用点计数按 `K.<fn>` / `kanban.<fn>` / `kanban_tools.<fn>` 三种别名 grep 得出，量级可信，个位数可能有偏差。动工前重跑一次。

### 4.5.2 方法：换实现，不改调用方

**不要去改那 16 个调用方。** 保住 `kanban_tools` 的函数签名，换掉里面的实现 → 16 个调用方一行不改，36 个测试文件直接变成回归网。这把这一步从"重构半个 brain-mcp"降成"重写 1 个模块 + 让 36 个测试变绿"。

### 4.5.3 真正的难点：41 个函数不是同一种东西

`signal` / `check_run` / `active_runs` / `emit_event` / `closed_runs` 是 **run 语义**，Backlog.md 没有对应物，必须落 `oc.db`。所以替身是**两个后端的合流**（Backlog 管卡、`oc.db` 管 run/lease/事件），不是一对一映射。

**第一刀必须是分堆**，纯读代码、不改行为，但只有做完它才报得准价：

```
41 个函数 ─┬─ 卡语义      → Backlog CLI --json
           ├─ run 语义    → oc.db
           └─ Hermes 独有 → 可弃（连同它的调用方一起评估）
```

### 4.5.4 净账里有一笔隐藏的贷方

换掉 Hermes kanban 会**删掉**为补它缺口而写的补偿层——见**附录 A**。这不是要迁移的代码，是换完可以拆掉的绷带。

### 4.5.5 明确不做

- 不动 `HERMES_HOME`（86 处引用，是家/路径根，与看板无关）。
- 不动 Hermes 的 cron（`cron_jobs` / `cron_scheduler` / `cron_adapter`）、`hermes chat`（ADR-0033 reflux 那条路）、`hermes_acp`。
- **Hermes 不是被删除，是退回常驻事件入口 + 平级手。**

---

## 5. P3 —— 卡 = 信箱

### 5.1 数据契约

一张卡 = Backlog task 文件 + 四个 SECTION：

```markdown
---
id: ...            title: ...        status: ...
dependencies: []   parent_task_id: ...   assignee: []
---

<!-- SECTION:INHERITED:BEGIN -->   <!-- audience:agent derived:true -->
<!-- SECTION:INHERITED:END -->

<!-- SECTION:NOTES:BEGIN -->       <!-- audience:agent -->
<!-- SECTION:NOTES:END -->

<!-- SECTION:FINDING:BEGIN -->     <!-- audience:human append-only:true -->
<!-- SECTION:FINDING:END -->

## Acceptance Criteria                （Backlog 原生 AC + DoD，audience:human）
```

### 5.2 写权闸（每条都要有测试）

| 节 | 规则 | 违规行为 |
|---|---|---|
| `INHERITED` | 只有编译器写 | 手写 → 下次重算覆盖，且记一条 warn |
| `NOTES` | 持 lease 的手 | 无 lease → 拒 |
| `FINDING` | 持 lease 的手，append-only | diff 含删除/改写行 → **拒整次写** |
| `ACCEPTANCE` | 判据段建卡写死，证据段手填 | 手改判据段 → 拒 |

⚠️ **不得把 Backlog.md 的 `.locks/` 当作并发正确性的依据。** 它按 task 粒度用 `proper-lockfile`（`src/file-system/operations.ts:570,626`），挡的是「同时写坏一个文件」，**挡不住「两只手都以为自己领到了这张卡」**。定序永远是 `oc.db` 的 `BEGIN IMMEDIATE`（法则 3）；`.locks` 只是白拿的第二道保险。

### 5.3 读面：`audience` 双投影

- `work_context`（手侧）→ 只出 `audience: agent` 的节 + WorkItem 级 `ask`。
- cockpit / `/next` / `/result`（人侧）→ 只出 `audience: human` 的节。
- **同一份卡，零重复真相。** 复用已有的 `@read(audience=)` 概念，不新造词。

### 5.4 验收

- 四条写权闸各有一个负例测试。
- 双投影：同一张卡两种读法，输出无交集且并集 = 全卡（除 frontmatter）。
- `work://<project>/<wi_id>-<slug>` 解析仍通，**存量 106 件 ref 零改动**。

### 5.5 明确不做

- 不 fork Backlog.md（glue-only；要什么上游提 issue/PR）。
- 不把 OC 的角色哲学 / Memory / prompt 写进卡——它只承载这四条边。
- 不在卡里存 Hand/Engine/机器（ADR-0098「位置是常量」，那些进 `oc.db`）。

---

## 6. P4 —— `FINDING → INHERITED` 编译器

### 6.1 触发点

下游卡拿到 lease 的**同一次调用**里，Brain：

1. 读本卡 `dependencies[]`；
2. 取每张上游卡的 `FINDING` 全文；
3. 按本卡 title + acceptance criteria **裁剪**（只留相关的）；
4. 整节覆写本卡 `INHERITED`（派生物，不合并、不追加）。

### 6.2 验收

- 上游 `FINDING` 变更后重新领取下游卡，`INHERITED` 随之更新（可重算）。
- 手改 `INHERITED` 后重算被覆盖，且产生 warn。
- **裁剪有效性**：给一张与上游发现无关的下游卡，`INHERITED` 应显著短于上游 `FINDING` 全文——**这条量的是"不淹"，是本机制存在的理由**。若裁不动，退回人工挑选转发并记进设计档 §9。

### 6.3 明确不做

- 不跨 milestone 编译（只沿本 WorkItem 内的 DAG）。
- 不做双向（下游的发现不回流上游）。

---

## 7. P5 —— 关单分流器

### 7.1 动作

关单时产出一份清单，**逐条**问，判断权在人（ADR-0062，**不做硬门**）：

```
输入 = ledger.shifted ∪ ledger.new ∪ FINDING 各条
每条四选一：
  决策         → 起草 ADR（docs/adr/）
  现状变了     → 改 docs/design/ 对应章节
  跨任务成立   → learn_deposit(content, role=卡的 assignee)
  就这件活的   → 随卡 archive
```

`role` 取**卡的 assignee**，不靠 LLM 猜——沿用 `reflux.py` 的既有纪律。

### 7.2 验收

- 一张真卡跑通全链：`FINDING` 三条 → 一条进 `learn_deposit`、一条进 `docs/design/`、一条 archive。
- `learn_deposit` 落进 `<center>/memory/<project>/*.md` 且带 `[slug][role]` 标签，能被 `memory_find` 检出。
- 卡 archive 后 `<unit>/tasks/` 为空 —— **层 2 稳态近乎空**。

### 7.3 明确不做

- 不做硬门（不许"没分流完就不让关卡"）。
- 不碰策展的 `MEMORY.md` / `USER.md`（上浮那步留人工，`cockpit_api.py:290` 的既有纪律）。

---

## 8. P6 —— 声明面收敛

| 改哪 | 怎么改 |
|---|---|
| `context/workitem/materialize/templates/single/` | 删 `spec.md` `plan.md` `acceptance.md` `report.md` `artifact-index.yaml`，换成一个卡模板 |
| `context/workitem/core/work-doc.schema.json` | 换成卡的 SECTION 契约 |
| `context/workitem/ops/selftest_workitem_docs.py` | 断言换成四个 SECTION + 写权闸 |
| 各域 `domain.yaml` 的 `carriers[]` | `flowed` 档四条（`spec`/`plan`/`report`/`artifact-index`）→ 一条 `card`；artifact 指针改进 `oc.db` |
| `memory_space.frontmatter_errors()` | 文种闭集 `spec|plan|acceptance|report|note` → `card|note` |
| `context/workitem/ops/gen-work-index.py` | 索引源换成 `backlog task list --json`（或 B 方案的 parser） |

**闸**：`context/ops/validate_carriers.py` 五条规则全绿；`promote_to`/`evict` 孤儿闸对新的 `card` carrier 必须命中（关单分流即它的 `promote_to`）。

⚠️ **加/改 ref scheme 必须五处同时登记**（`memory-plane.md` §2 那道闸，`selftest_ref_schemes.py`）。本计划**不新增 scheme**（`work://` 复用），但 `read_schemes()` 的 `templates[].uriTemplate` 若变要一并核。

---

## 9. P7 —— ADR + design

### 9.1 立 ADR

一篇（或两篇，选型与分层可拆）ADR，必须显式记账：

- **supersede** ADR-0081 的 authority 结论（Hermes Kanban → Backlog.md + `oc.db`）；
- **supersede** ADR-0061 的**容器与文种**那半，**继承**其生命周期与积分边；
- 显式回答 ADR-0096/0098 的落点归属（`work://` 身份不变，unit 内布局换）；
- 声明 ADR-0095 **不动**（`/ask` 零存储、`ask{}` 挂 WorkItem、`ledger[]` 留 db）；
- 记 P0 的三个答案与所选方案（A/B）。

### 9.2 改 design（此前一律不许动）

| 文档 | 改什么 |
|---|---|
| `context-plane.md` | §2.4 持久度表、§3.2 六步（②去 spec、④改 ACCEPTANCE+db）、§2.3 溢出判据**降级到层 1** |
| `context-layers.md` | 19 条 carrier 表的 `flowed` 档收敛 |
| `memory-plane.md` | §2 布局（unit 内 `tasks/`）、§4 文种闭集 |
| `workitem-execution.md` · `execution-model.md` | authority 换人 |
| `command-surface.md` | 确认 `/ask` `/result` 描述仍逐字为真（预期无改动） |

---

## 10. 迁移与回退

- **存量**：106 件 `work://` ref **零迁移**（身份不变）。旧的五文种单元保持可读，不批量转换——它们关单后自然退役。
- **过渡期**：现有 Hermes 路径当 **旧 backend adapter 保留**，直到 P1+P2 验收通过且跑满一个真实 WorkItem 周期。
- **回退**：P3 之前任何阶段回退 = 停用新路径、adapter 切回 Hermes，无数据损失（卡文件本身仍是可读 markdown——这正是第 14 条验收在保的东西）。

---

## 附录 A · Hermes kanban 补偿层清单

**为什么单列**：OC 里有一批模块**只因为 Hermes kanban 缺某个原语而存在**。它们不是要迁移的资产，是换完之后可以拆掉的绷带 —— 这构成 P2b 报价里的贷方。

好消息是**不用猜**：每一处的 docstring 都自己写明了绷带是为哪个伤口打的。以下每条都可核对到 `file:line`。

| 模块 | 行数 | 代码自述的存在理由 | 换完之后 |
|---|---|---|---|
| `domains/work/workitem_boards.py` | 176 | `:6`「Hermes **没有任何删除或归档看板的原语**（全仓零命中）：`accept()`/`cancel()` 只归档卡，板目录留着，`kb.list_boards()` 会**永远**把它列出来」；`:15` 自称「在没有回收原语的前提下，**唯一诚实的补偿**」 | **部分死**。`live_boards()`（`:42`）的伤口消失（Backlog 有 `milestone archive`，unit 目录可整体 archive）；但 `board_projects()`（`:80`）与 `pickup_boards()`（`:124`，「谁的活、哪个项目」的业务判断，见 `kanban_tools.py:874`）**是业务逻辑，要留**。⚠️ `live_boards` 有 **6 处调用方**（`housekeeping_tick` · `pull_next` · `board_resources` · `recall_api` · `work_api` · `adapters/kanban`），删它要一并改 |
| `domains/work/work_lease.py` | 192 | `:9-10`「这是**建议性乐观锁**，不是强一致 claim —— bridge 仍是 run 的唯一持有者（ADR 0010 不动）；租约只影响 `work_next` 的**呈现**，不写 board、不碰原生状态机」 | **不删，升格**。伤口（bridge 持真 run）随 Hermes 降级消失 → 同一张表、同一段事务成为权威 claim。改的是 docstring 里那段自我限制，不是事务实现（选型档 §5.1：**改归属，不是造轮子**） |
| `domains/execution/kanban_export.py` | 192 | `:3-9`「`hermes-home/kanban/` 今天**完全没有备份**（129 板 · 1231 张卡 · 411 条 run · 约 30MB，被 `.gitignore` deny-by-default 排除）…… 业务层活着、执行层归零」 | **大概率整个死**。卡本身就是中心 Memory 里的 markdown，备份问题自动消失。⚠️ 它在 brain-mcp 里**零 Python 生产消费者**（只有 `selftest_kanban_export.py` 引用）——删之前先确认它不是由脚本/cron 调起的 |
| `app/adapters/kanban.py` `scan_boards()` | — | `:26`「`known_boards()`（= 存在过的所有板）会随历史线性增长且**永不回落**（Hermes 没有删板原语）。热路径必须只扫**活板**」 | 同第 1 条，随 `live_boards` 一起简化 |
| `domains/execution/pending.py` | 245 | 「格式（`OC_HITL_REQUEST` marker）住在 **runner 私有模块**里、座舱侧没有；`pending → resolved` 的状态判定**根本没有实现**，只写在 `/next` 的提示词里」 | ❌ **要留，别误删**。它治的是「座舱能力与执行体无关」这条不变式，**与谁当看板无关** |

**小计**：约 **368 行**（`workitem_boards` 的 `live_boards` 那部分 + `kanban_export`）大概率可删，`work_lease` 192 行语义升格但代码基本不动，`pending` 245 行与本次无关。

**动工纪律**：每删一条补偿层，先在 commit message 里引它 docstring 的原话，说明伤口已消失。**不要静默删除**——那些自述是下一个人判断"这是绷带还是必需品"的唯一依据。

---

## 11. 立刻可做的第一步

P0 已过，第一步变成 **P1 的窄 spike**（§3）：一个 WorkItem → 一个 `BACKLOG_CWD` 根在 unit 目录的 Backlog project → 三张带 `dependencies` 的卡 → 两只手并发领取 → 一只崩溃 → 另一只 reclaim，全程 Brain 单写。

P2（`work_lease` 升格）可并行开工。
