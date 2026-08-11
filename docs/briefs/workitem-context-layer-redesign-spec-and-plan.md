# 上下文三层 · 第 2 层重画 + 看板 authority 换人 —— 执行文档

> **设计依据** = [`research/workitem-context-layer-redesign.md`](../research/workitem-context-layer-redesign.md)（三层图 · 第 2 层四条边 · P0 实测 §9）
> **选型依据** = [`research/agent-neutral-kanban-selection.md`](../research/agent-neutral-kanban-selection.md)（Backlog.md + `oc.db` 定序）
> **权威决策** = ⛔ **尚无 ADR。** S0–S1 是为立 ADR 收集证据；S9 才落 ADR 与 `docs/design/`。
>
> **这份文档给谁**：一个逐步照做的实现者。遇到本文没规定的设计选择，回设计档找判据；判据也没覆盖的，**停下来问，不要自己发明**。

---

## 0. 五条不可破的法则

1. **Brain MCP 是唯一写者。** 任何阶段都不许让手直接改卡文件。手绕过 Brain 改 `.md` 必须被检出（文件哈希 / git 状态核对），不能静默生效。
   > 这条不是洁癖：Backlog 的写是 `Bun.write` **就地写、非 tmp+rename**（`file-system/operations.ts:745`），我们直接读文件的方案**全靠单写者**才安全（设计档 §9.5.4）。
2. **先在 `oc.db` 拿租约，再写文件。** 租约是锁，文件是内容。顺序反了就是并发 bug。
3. **`.locks/` 不是定序点。** 它按 task 粒度用 `proper-lockfile`，挡"同时写坏一个文件"，**挡不住"两只手都以为领到了同一张卡"**。
4. **层 1 一个字节不动。** 任何阶段都不许改 `docs/design/` 的六文种、`context/documents/`、`selftest_doc_lifecycle.py`。
5. **ADR 落定（S9）前不改 `docs/design/`。**

---

## 1. 执行次序（按优先级，2026-08-11 定）

> **创始人裁决**：自建。后端 + 前端 + Backlog 作 markdown 承载层，实现**手的平级 task 规划**。
> 依据见 [`research/agent-coordination-landscape-2026-08.md`](../research/agent-coordination-landscape-2026-08.md)——市面上没有可嵌的协调件，全是要当主语的 orchestrator；`oc.db` 已经是那个部件。

**排序判据**（依次应用）：① 先买信息再买实现——能决定"要不要做/做多大"的动作最先做；② 拆弹优先——现在就脆的东西先修；③ 依赖顺序；④ 同批次交付不可分割的东西不许拆开。

```
P0 · 买信息（零改动，两条并行，1–2 天）
     ├ S6-验证   冷 agent 编译 spike（scratchpad）→ 决定层 2 设计成色
     └ S3-1      41 个函数分堆（纯读代码）        → 决定 S4 真实报价
                          │
P1 · 拆弹 + 脱钩（独立价值，不依赖 S4）
     └ S2        修 plan_tools 私有 API ★ + 废 aux planner 老路 + plan://contract
                          │
P2 · 定序面
     ├ S1        窄 spike：并发领取 + 崩溃 reclaim
     ├ S3-2      work_lease 从建议性升格为权威
     └ 词汇裁决  卡状态对齐 A2A 8 态 + 裁 A2A/ACP 归属
                          │
P3 · 换人（最贵；S4 与 S4f 必须同批次交付）
     └ S4 后端 ＋ S4f 前端（hermes-webui 不动，降为存量板视图）
                          │
P4 · 层 2 兑现（到这里才有 Backlog 卡可承载四条边）
     └ S5 卡=信箱 → S6 编译器 → S7 分流器
                          │
P5 · 收敛
     └ S8 声明面 → S9 ADR + docs/design/
```

### 1.1 为什么是这个顺序

| 阶段 | 为什么排在这 |
|---|---|
| **P0** | 两个动作都**零代码改动**，却各自消掉一个最大未知数：S6-验证决定 `FINDING→INHERITED` 值不值（不值则层 2 设计缩水一半，而那时你一行 OC 代码都没改）；S3-1 是 S4 报价的**唯一**前置。**先买信息，再买实现。** |
| **P1** | ★ `plan_tools.py:346-351` 借 Hermes **私有 API** 解析 assignee，**Hermes 一降级就崩**，且改动只有三行换三行。它现在就脆——不该等到 S4 才发现。S2 其余部分（`plan://contract`）**本身就有独立价值**，不换看板也提升拆卡质量 |
| **P2** | S4 要把卡语义与 run 语义分投两处，**词汇必须先定**（状态叫什么、A2A 还是 ACP），否则 S4 写完再改就是二次返工 |
| **P3** | 最贵、最难回退。S4 后端与 S4f 前端**必须同批次交付**（新卡的人面只在座舱）。⚠️ `hermes-webui` **不动**（创始人 2026-08-11 更正）：它读 Hermes 的 `kanban.db`，切换后降为存量板视图，新卡不出现在那里是**预期行为**——但必须让人知道，否则会被当成故障 |
| **P4** | 层 2 的四条边要落在 **Backlog 卡**上，所以必须等 P3。⚠️ 这意味着"最有价值但未验证"的 S6 被排在了昂贵的 P3 之后——**这正是 P0 那个验证 spike 必须先跑的理由**，它让 S6 在你付钱之前就有答案 |
| **P5** | 声明面与 design 是**积分**，等实现稳了再改，避免文档追着代码跑 |

### 1.2 如果要更保守

**在 P2 结束后可以停下来重新决策。** 那时你已经拿到：拆卡脱钩完成 · 定序语义验证通过 · S4 报价精确 · 层 2 设计成色已知。

此时若判断 S4 太贵，有现成的降级路线（记在设计档 §9.5.1b）：**Hermes 留任看板，Backlog 只当 markdown 承载层**——S4/S4f 整个跳过，风险塌一个数量级；代价是 authority 仍锁在 Hermes 的 SQLite、368 行补偿层一条不拆、「不锁死」没解决。

### 1.3 依赖图（同前，供对照）

```
S0 ✅
 ├─ S6-验证 ─┐（P0，零改动）
 ├─ S3-1 ────┤
 │           ▼
 ├─ S2 ──────┼──▶ S1 · S3-2 · 词汇裁决 ──▶ S4 ＋ S4f ──▶ S5 ──▶ S6 ──▶ S7 ──▶ S8 ──▶ S9
 └───────────┘
```

| 阶段 | 干什么 | 阻断谁 |
|---|---|---|
| **S0** | 前置验证（落点 · 编辑粒度 · 运行时 · 接入形态） | ✅ 已完成 |
| **S1** | 窄 spike：并发领取 + 崩溃 reclaim | ✅ **已完成**（落成常驻选测 `selftest_work_claim.py`，21/21） |
| **S2** | 拆卡脱钩：修私有 API 依赖 + 废 aux planner 老路 + 拆卡契约 | ✅ **已完成** |
| **S3** | 定序面就位：41 个函数分堆 + `work_lease` 升格 | ✅ **已完成** |
| **S4** | **authority 换人**：`kanban_tools` 后端换成 Backlog + `oc.db` | 🟡 **实现已就位、切换待有 hermes_cli 的机器**（见 §12.1） |
| **S4f** | **Cockpit 看板前端换数据源**（`hermes-webui` **不动**，见 §6.6） | 🟡 **租约列已落地**；投影重指随 S4 |
| **S5** | 卡 = 信箱：四个 SECTION + 写权闸 + `audience` 双投影 | ✅ **已完成**（23/23） |
| **S6** | `FINDING → INHERITED` 沿 DAG 编译器 | ✅ **已完成**（可重算/可注入/只吃直接依赖） |
| **S7** | 关单分流器（→ adr / design / learn_deposit） | ✅ **已完成**（只问 FINDING、不做硬门） |
| **S8** | carrier 表 / 文种闭集收敛 + 旧文种退役 | ⛔ **刻意未做**——必须在 S4 切换之后（见 §12.2） |
| **S9** | 立 ADR + 改 `docs/design/` | 🟡 **ADR 0110 已立（proposed）**；`docs/design/` 待 S4 落定 |

> ⚠️ **别把 S6 的「验证」和「实现」混为一谈。** `FINDING → INHERITED` 的**验证**在 P0（scratchpad，零 OC 改动）；它的**实现**在 P4（要有 Backlog 卡才能承载四条边）。这是本计划里唯一一处"验证与实现隔了整整三个阶段"的地方，也正是它必须在 P0 就验的理由。

---

## 2. S0 —— 前置验证 ✅ 已完成（2026-08-11，Backlog.md v1.50.1）

### 2.1 三个问题的结论

| # | 问题 | 结论 |
|---|---|---|
| ① 落点 | ✅ **`BACKLOG_CWD` + `--no-git`**，项目根直接设成 unit 目录。`backlog_directory` 指仓外**不行**（`src/utils/backlog-directory.ts:189-206` 纯词法检查，绝对路径与 `..` 一律忽略）；symlink 逃逸能用但依赖上游缺口，**不采用** |
| ② 编辑粒度 | ✅ **就地改**。`task edit -s` 的 diff 只动 frontmatter 两行，手工加的自定义 SECTION 原样存活 |
| ③ 运行时 | ✅ **核心机不需要 Node**。npm 包只有 44K 零依赖，真正的东西是 `backlog.md-<platform>-<arch>/backlog` 这个 **97MB 静态二进制**（`resolveBinary.cjs` 按平台挑），直接调即可。**镜像 +97MB 要写进部署清单** |

### 2.2 接入形态（定案）

> 触发约束：**未来可能 50 个项目同时进行**，不可能起 50 个进程。

```
读  →  Brain 直接读 markdown + frontmatter        17ms/1000 卡，零常驻进程
写  →  backlog CLI（BACKLOG_CWD 指到该项目）      200ms/次，只在真写时付
MCP →  不接
```

| 方案 | 扫一遍 50 项目 | 常驻进程 |
|---|---|---|
| CLI 每项目一次 | **10.8 s** | 0 |
| **Brain 直接读**（采用） | **17 ms** | **0** |
| 50 个常驻 MCP server | 快 | 50 进程 + 50 个 inotify 实例（本机上限 128） |
| 1 个 server 轮流切 root | 每切一次重建语料；roots 是客户端能力不是每调用参数 | 1 |

**为什么不接它的 MCP**：⚠️ 不是"它不支持多项目"——它支持（README:268：「**A single user-scope server covers every repo**」，靠 roots 跟随 + re-resolve）。**判据是访问模式**：它为**编辑器场景**优化（同一时刻一个活跃项目，切换低频），而 OC 座舱要**并发扫 50 个项目**。用 re-resolve 去做 = 每扫一个项目 dispose + 重建一次 ContentStore，比起进程还慢。

**Backlog.md 不是 kanban**（原生分类 `tasks/` `drafts/` `milestones/` `docs/` `decisions/`；`MANIFESTO.md` 自称 "task manager"）。它在本方案里的角色是 **markdown 承载层**。**「看板」= `oc.db` + cockpit，即 OC 自己**（2026-08-11 拍板，详见设计档 §9.5.1b）。

**写仍然复用它全部**：ID 分配、依赖校验、状态机、lifecycle 文件移动、`.locks`。一行不重写。

### 2.3 S0 带来的四条计划改动

1. **WorkItem = 一整个 Backlog project，不是 milestone。** unit 目录自足 → `work://` 身份不变、存量 106 件零迁移成立、关单退役 = 整个目录 archive。milestone 空出来改作 WorkItem 内部分组。
2. **S5 必须先核对原生字段再造自定义 SECTION。** 上游已有 `implementationPlan` / `implementationNotes` / `finalSummary` / `comments` / `references` / `modifiedFiles`——`implementationNotes` 基本就是 `NOTES` 边。**glue-only：能复用就不造。**
3. **`FINDING` 的写权闸直接建在 diff 检查上**（②的直接后果），不需要 Brain 侧"先读后合并"。
4. **读走直接解析，不走 CLI**（§2.2）。

### 2.4 两个必须实现的护栏

| # | 风险 | 护栏 |
|---|---|---|
| 1 | 直接读可能撞上半截文件（`Bun.write` 就地写，上游自己靠 `utils/task-watcher.ts:91` 重试+延迟兜） | 靠**单写者**关掉：Brain 知道自己何时在写哪张卡，进程内串行化 + `.locks` 兜底。⚠️ 一旦允许手绕过 Brain 写卡，风险立刻回来 |
| 2 | 解析契约归我们了，上游改字段形状会**静默读错** | 只解析稳定字段（`id`/`title`/`status`/`dependencies`/`parent_task_id`/`milestone`/`ordinal`）+ **每次升级跑一次**的对账 selftest（同一项目：直接解析 vs `--json`，比对结果）。不是每次调用付，是每次升级付 |

### 2.5 唯一需要盯的上游依赖点

**`BACKLOG_CWD` 与 `--no-git` 的语义**，以及**卡文件的 frontmatter 形状**。升级前先跑 §2.4 第 2 条那个对账 selftest。

---

## 3. S1 —— 窄 spike ✅ 已完成（2026-08-11）

> **改了落点**：计划写的是「scratchpad 一次性脚本」，实际落成**常驻选测** `brain-mcp/tests/selftest_work_claim.py`（21/21）。理由：S3-2 之后 `acquire`/`verify` 是真代码不是模拟，一次性脚本验完就没了，而这几条正是 S4 换后端时最容易被无声改坏的语义。
>
> **验收结果**：并发 8 只手领同一张卡恰好 1 只拿到（真起线程 + barrier，顺序调用证明不了 `BEGIN IMMEDIATE`）· 崩溃后可 reclaim 且**手1 迟到的 complete 被拒、理由是「手2 持有」而非「已过期」** · 同一 holder 换 run 续租且旧 run 立即失效 · `verify` 只读不续租 · fail-closed · 呈现层与权威层同源无第二条路径。

**目标**：在把 `oc.db` 升格为权威之前，先证明"两只手并发领取 + 崩溃 reclaim"这套语义端到端跑得通。

### 3.1 场景（一次跑完，不拆）

```
一个 WorkItem = 一个 Backlog project（BACKLOG_CWD 指到 unit 目录，--no-git）
  ├─ 卡 A ──┐
  ├─ 卡 B ──┴─▶ 卡 C          （C 的 dependencies = [A, B]）
两只手并发领取 A 与 B
  └─ 手 1 在 A 干到一半崩溃
       └─ 租约过期 → 手 2 reclaim A → 完成
            └─ 手 1 迟到的 complete 被拒
全程 Brain 单写
```

### 3.2 验收（沿用选型档 §7.1，考场从"供应商"换成 `oc.db`）

| # | 断言 |
|---|---|
| 3 | 两只手并发领同一张卡，**只有一个**拿到 lease |
| 4 | 手崩溃后租约到期可被 reclaim；**原持有者迟到的 complete 被拒**（run-id 守卫） |
| 8 | runner 走**同一** claim 契约，不是第二条路径 |
| 13 | **单写者不变式**：手绕过 Brain 直接改 `.md` 被检出，不静默生效 |
| 14 | **上游消失演练**：卸载 `backlog` 二进制后，人仍能读懂并手工推进任务；Brain 降级路径明确 |

第 13、14 条是本方案新增。第 14 条是「不锁死」的实测——**Veritas 路线做不了这个演练**。

### 3.3 明确不做

- 不迁移任何存量数据。
- 不接 cockpit（S1 只在 CLI 层验证）。
- 不实现四个 SECTION（S1 用裸卡，只考 claim 语义）。
- 不改 OC 代码库（S1 在 scratchpad 里跑）。

---

## 4. S2 —— 拆卡脱钩 ✅ 已完成（2026-08-11）

> **落地摘要**：`plan_tools.py` 现在 **`grep hermes_cli.kanban_decompose` 零命中**；assignee 校验判据源换成 OC 自己的 roster（45 个角色）且**不再依赖 Hermes**——实测裸 host 上校验照常生效；aux-LLM 拆卡老路已废并**响亮报错**；拆卡契约落在 `team://surface` 的 `plan_contract`（546 字符），带防漂移闸。`selftest_planreq` **24/24**、`routing` 守门 **8/8**。

> **先纠一个容易走偏的说法：Hermes 从来没"负责拆卡"。** 拆卡早在 ADR-0089 就切成两半，**且终态在权限面上今天已经成立**。本阶段只做剩下的事。

### 4.1 已经到位的（不用做，别重做）

```python
# kernel/boundary/persona.py:130 · :236
PLAN_INTENTS = frozenset({"team_commit"})
HAND_SURFACE = {...} | READ_TEAM | HAND_WORKITEM_INTENTS | PLAN_INTENTS | UNDO_INTENTS | ...
```

- **任何手都能落卡**（ADR-0089 ①）· **手能看见团队**（`READ_TEAM` 在手面）· **手看不见整板**（`recall_board` 整板失明保持关闭）· **手能作废自己落的卡**（`UNDO_INTENTS`，`persona.py:141`）· **溯源** `planner_ref`

现行模式就是「暴露信息 → 手自己规划」，`team/core/commands/do.md:42-47` 逐字：

> **拆图前先读路由面**：优先读 `team://surface/{project}` 取本项目 roster…… **不需要也不应该**在 `/do` 里再维护一份静态角色目录（**会漂移**；路由面 live 查 roster 已经零漂移）

```
手读 team://surface/{project}   ← 把 team 暴露给它（live，非快照）
   ↓  手自己规划（手是主语，OC 没调任何 planner）
   ↓  给人看草案（一次摊开、一次点头）
team_commit(subtasks=[...], planner_ref=...)   ← OC 只做校验 + 写图
```

### 4.2 逐步操作

| 步 | 文件 | 动作 |
|---|---|---|
| **2-1** | `brain-mcp/domains/execution/plan_tools.py:346-351` | 三个 Hermes **私有 API**（`_kd._build_roster` / `_kd._resolve_default_assignee` / `_kd._normalize_assignee_choice`）→ 换成 OC 自己的 `domains/team/team_tools.py`（`roster_query` / `roster_role_names` / `role_executor` 现成）。⚠️ **这处不在 `kanban_tools` 那 41 个函数里**，是独立接缝，Hermes 一降级直接崩 |
| **2-2** | `plan_tools.py:121-146` | 废掉 `_default_decompose` 老路（那条是"OC 调 aux LLM 去拆"），只保留 `_structural`（在场的手自己拆好的图） |
| **2-3** | `plan_tools.py:10-13` | 删 Engine-① soft warn。**代价已认**：拆卡从便宜引擎（ADR-0002 ①）搬到强模型上，创始人拍板接受。留着它会对每次拆卡报假警 |
| **2-4** | 新建资源 | **`plan://contract`** —— 见 §4.3 |

### 4.3 `plan://contract` —— 把拆卡规则从报错里提进上下文

**本阶段唯一的新建项，杠杆最大的一条。**

手今天从 `team_commit` docstring 只拿到**形状**（`subtasks=[{title, body?, assignee?, depends_on?(0-based)}]`），真正的**约束**只存在于 Python 报错里——手靠撞墙学规则：

| 规则 | 手今天怎么知道 |
|---|---|
| assignee 必须是真 profile，否则卡被 dispatcher 判 nonspawnable **搁死** | 违反后读报错 |
| `depends_on` 不能越界 | 违反后读报错 |
| 不能自环 | 违反后读报错 |
| ~~A→B→A 两步环拦不住~~ | ⚠️ **这条是过期信息，已实测更正**：环检测**完整可用**（两步、三步环都被拦下并报出环路径 `0 → 1 → 0`）。旧注释写于该检测加入之前 |
| 粒度判据（一张卡多大算合适） | 没有 |

换 Backlog 后规则还会变多：原生字段（AC / DoD / milestone / labels / ordinal）拆的时候要不要顺手填、**没有整批原子建图**所以图要能分批落、id 格式与 prefix。

```
手拆图前读一次 team://surface/{project}，一次拿到两样：
  roster          ← 有哪些角色、各自能干什么      （已有）
  plan_contract   ← 拆成什么形状、哪些是硬约束    ✅ 已建
```

✅ **落地决定：不新开 `plan://` scheme。** 新 ref scheme 要五处同时登记（`memory-plane.md` §2 那道闸），而这份内容跟着 roster 走本来就顺路——**同一次读、同一个资源、零新往返**。实现在 `domains/team/routing.py::PLAN_CONTRACT`，由 `routing_surface()` 挂进返回值。

**契约内容**（546 字符，刻意短——它进每一次拆图的上下文）：`shape` · `hard`（四条硬约束）· `checked`（说明会被一次全报，不用来回试）· `granularity`（**新增**，此前完全没有）· `title_matters`（**新增**，来自 S6 实验的发现：编译器按 title 判相关性）。

**防漂移闸**（`selftest_planreq.py::section_c_contract_sync`）：契约里写的每条硬约束，必须真的被校验器拦下。契约是规则的**正面表述**，不是第二份真相——两边漂开会让手按一份不作数的说明书拆卡，而那种错落卡时才暴露。这道闸把漂移提前到 CI。

内容 = 上表的正面表述 + 已知拦不住的坑 + 粒度判据。**不新建概念**，就是 `_normalize_subtasks` 那些报错的正面版本。

⚠️ **新增 ref scheme 必须五处同时登记**（`memory-plane.md` §2 那道闸，`brain-mcp/tests/selftest_ref_schemes.py`）。**不想付这个代价就把内容塞进已有的 `team://surface/{project}`，不新开 scheme。**

### 4.4 验收

- **可量化**：手拆一次，数 `_normalize_subtasks` 的报错次数。今天 > 0，加了 `plan://contract` 之后应**趋近 0**。
- `plan_tools.py` 全文 `grep hermes_cli` **零命中**（除了 §4.5 明确保留的）。
- 拆一张三卡带依赖的图，assignee 全部落到真 profile。

### 4.5 明确不做

- **不做座舱看板上直接触发拆卡** —— ADR-0089 ⑥ 已判：要往 `BOARD_ACTIONS` 闭集加动作，正面撞 ADR-0083 §3「改依赖边 = 改执行计划，风险等级完全不同」，需单独立项。
- **不丢 `planner_ref`。** 平级 ≠ 拆得一样好；某只手拆的图老要返工时，它是唯一能让你看出来的东西。

---

## 5. S3 —— 定序面就位

### 5.1 步骤 3-1：41 个函数分堆（**S4 报价的唯一前置**）

纯读代码、不改行为，但只有做完它才报得准价。

```
brain-mcp/domains/execution/kanban_tools.py  1160 行 / 41 个公开函数
   ├─ 卡语义      → Backlog（create / get / list_cards / comment / complete / block / …）
   ├─ run 语义    → oc.db  （signal / check_run / active_runs / closed_runs / emit_event / …）
   └─ Hermes 独有 → 可弃（连同它的调用方一起评估）
```

> ⛔ **订正（2026-08-11，ADR 0112 执行时实测）：这一行原本写的是**
> 「已知的死函数（零调用点，直接删）：`find_by_created_by` · `instantiate_template_graph` ·
> `cancel_subgraph`」—— **三个里有两个是错的，照着删会进两个静默故障**。详见附录 B.4 的订正。

**已知的死函数**（零调用点，直接删）：`instantiate_template_graph`
—— 只有这一个是真的死代码（模板图是 Hermes 独有概念）。

**产出**：一张三列表，每个函数一行，标注归属 + 调用点数。写进本文档附录 B。

⚠️ 调用点计数按 `K.<fn>` / `kanban.<fn>` / `kanban_tools.<fn>` 三种别名 grep 得出，量级可信、个位数可能有偏差。**动工前重跑一次。**

### 5.1b 词汇裁决 ✅ 已完成（2026-08-11）—— 结论是**不对齐**

> ⚠️ **本节推翻了调研档 §6.4 的建议**（「对齐命名到 A2A 8 态 = 零成本换未来互操作」）。核实之后：**不是零成本，会丢信息。**

**裁决 1：卡状态不改名。**

| | 值 |
|---|---|
| OC 今天 | `triage · todo · ready · running · blocked · done · archived · unknown` |
| A2A 8 态 | `SUBMITTED · WORKING · COMPLETED · FAILED · CANCELED · INPUT_REQUIRED · REJECTED · AUTH_REQUIRED` |

两边**不是一一对应**，硬对齐会丢的正是 OC 最要紧的那部分：

- `triage`（还没拆）· `ready`（**依赖已满足、可领**）→ **A2A 里没有对应物**，因为 A2A 没有 DAG 概念。丢掉 `ready` 等于丢掉整个依赖语义。
- `unknown` → A2A 没有。而它是 OC 一条**诚实值**：`egress.py::board_status` 认不出就给 `unknown`，**绝不兜进 `ready`**——「把一张 done 卡显示成待办，比显示成 unknown 危险得多」。
- 反向：A2A 的 `AUTH_REQUIRED` / `REJECTED` 在 OC 无对应。
- `BOARD_COLUMNS` 的列序直接是这套值，改名等于改 UI 契约。

**裁决 2：对齐点放在出境边界，不放在内部。**

真要跟外部 agent 通信时，在 `egress.py::board_status` 加一张 A2A 映射表即可——**那里本来就在做同类工作**（Hermes status → 契约闭集 + legacy 归并），且归并「发生在 Brain 投影侧，不在前端——否则每个消费者都要自带一份映射表，漂了都不知道」。同一个位置、同一条纪律。

**裁决 3：A2A / ACP 不存在词汇分裂——先前的担心不成立。**

`pending.py` 照抄的是 ACP 的 **`PermissionOptionKind`**（一次 HITL 请求的选项种类），**不是任务状态枚举**；它对 pending 的定义是**一条规则**——「出现过 `OC_HITL_REQUEST` 且没有同 `request_id` 的 `OC_HITL_RESOLVED`」。**没有第二套状态词汇**，因此没有分裂需要裁。

### 5.2 步骤 3-2：`work_lease` 升格为权威 ✅ 已完成（2026-08-11）

**现状**：`brain-mcp/domains/work/work_lease.py`（192 行）已实现 `BEGIN IMMEDIATE` 内的过期淘汰 + 判定 + 续租/新领、TTL 45min（`OC_WORK_LEASE_SECS`）、holder 身份（`user/hand`）、终态即时 `release()`。

docstring 自述它是**建议性乐观锁**，理由逐字：**bridge 仍是 run 的唯一持有者（ADR-0010），租约只影响 `work_next` 的呈现，不写 board、不碰原生状态机。**

**只改授权语义，不改事务实现**：

1. 租约成为**领卡的必要条件**——无 lease 不得写任何 SECTION、不得置终态。
2. 卡状态迁移改由 Brain 在**同一事务**里定序（原先让位给 Hermes 原生状态机）。
3. 保留 `offline/dispatch/bridge.py` 已有的 120s 心跳 + 7 天沉默 auto-block + run-id 守卫，**接到新的定序点上**。
4. **更新 docstring** —— 它现在是权威 claim，旧的自述会误导下一个读代码的人。

### 5.3 验收

- S1 的 3 / 4 / 8 条在**升格后**重跑仍通过。
- `record` 表的 append-only 回执照常产生，无缺口。
- 附录 B 的三列表填满，每个函数有归属。

### 5.4 明确不做

- **不动 Hermes 的 `kanban.db`**（延续 `runtime-storage-plane.md` §9）。
- 不改 TTL 默认值。
- 不引入第二套 Task 状态。

---

## 6. S4 —— authority 换人（本计划最贵的一步）

### 6.1 接缝比预想窄

| 事实 | 实测 |
|---|---|
| Hermes 的 kanban 入口 | `hermes_native.kb()`，**非测试代码只有 3 个调用点**：`execution_adapter.py` · `housekeeping.py:29` · `bridge.py:83` |
| 真正的大件 | `kanban_tools.py` **1160 行 / 41 个公开函数**，38 个有活调用点 |
| 直接调用方 | **16 个非测试文件** |
| 现成的回归网 | **36 个测试文件**提到 kanban |
| 耦合方式 | `kanban_tools.py:3-6` 自述它 wrap 的是 `hermes_cli.kanban_db` —— **OC 直接读写 Hermes 的 SQLite**，不是调 API。ADR-0033 的纪律只把 import 收成一个口子（`hermes_native`），口子后面仍是 41 个函数对别人的 schema 下 SQL |

### 6.2 方法：换实现，不改调用方

**不要去改那 16 个调用方。** 新建 `brain-mcp/domains/execution/backlog_backend.py`，保住 `kanban_tools` 的函数签名、换掉里面的实现 → 16 个调用方一行不改，**36 个测试文件直接变成回归网**。

```
kanban_tools（签名不变）
   ├─ 卡语义 ──▶ backlog_backend.py
   │              ├─ 读 → 直接解析 markdown（§2.2，17ms/1000 卡）
   │              └─ 写 → 调 backlog 二进制（BACKLOG_CWD=<unit>）
   └─ run 语义 ─▶ oc.db
```

### 6.3 逐步操作

| 步 | 动作 |
|---|---|
| **4-1** | 建 `backlog_backend.py`：读侧解析器（只解析 §2.4 那七个稳定字段）+ 写侧 CLI 封装 |
| **4-2** | 写侧补**原子性** —— `kb.decompose_triage_task` 是「整批原子建图」（`plan_tools.py:289`），Backlog 是一张张 `task create`，建到一半崩会留半张图。两个解法：借 Backlog 原生 `drafts/`（先全建 draft 再批量转 To Do），或在 `oc.db` 记图意图、全建完才标 committed |
| **4-3** | 按附录 B 的分堆，卡语义函数逐个切到 `backlog_backend`，run 语义切到 `oc.db` |
| **4-4** | 拆补偿层（附录 A）。**每删一条先在 commit message 里引它 docstring 的原话，说明伤口已消失** |
| **4-5** | 36 个测试文件全绿 |

**顺带的好消息**：`plan_tools.py:384` 那条**追加路径**（往已拆过的 root 补卡）今天就不调 `decompose_triage_task`，是"直接建子卡 + 连边到 root"——**跟 Backlog 的模型天然一致，一行不用改**。

### 6.4 Cockpit：架构不改，只换数据源

```
今天： cockpit ── kanban_tools ──▶ Hermes SQLite
新的： cockpit ── kanban_tools ──▶ backlog_backend + oc.db
                （签名不变）
```

**`cockpit_api.py` 那 42 处引用一处都不用改**——这是 §6.2「保签名换实现」策略兑现红利的地方。

**不嵌 `backlog browser`**，四条硬伤：① 它是 per-project 的，50 项目 = 50 个 server；② 只听 127.0.0.1、**无认证**，而座舱有 `X-OC-Principal`、`members_of()` 读门、persona 失明；③ 它不知道 OC 的世界（没有 WorkItem、没有 lease holder、没有 `audience`）；④ `/api/tasks/:id` **可写**，嵌了等于开一条不经 Brain 的写路径，直接破法则 1。

座舱唯一真正的**新**面板是层 2 带来的：把 `FINDING`（`audience: human`）投影成 exception-first 的一列。那个 Backlog 给不了，因为四条边是 OC 的设计。

### 6.5 明确不做

- 不动 `HERMES_HOME`（86 处引用，是家/路径根，与看板无关）。
- 不动 Hermes 的 cron（`cron_jobs` / `cron_scheduler` / `cron_adapter`）、`hermes chat`（ADR-0033 reflux 那条路）、`hermes_acp`。
- **Hermes 不是被删除，是退回常驻事件入口 + 平级手。**

---

## 6.6 S4f —— Cockpit 看板前端：换数据源，不是重建

> 📌 **2026-08-11 创始人更正**:**不是退役 `hermes-webui`,只是不再用它的 kanban;页面先留着。**
> 不停容器、不改镜像、不动挂载。切换之后它变成**存量 Hermes 板的视图**:老卡照常显示,
> 新落在 Backlog 的卡**不出现在那个页面上** —— 这是**预期行为,不是故障**。
> 新卡的人面在座舱(`cockpit/web` 的 `BoardView`),它走 Brain 的投影契约。
> 交接单:[`handoff/2026-08-11-kanban-authority-swap/030-dev-brief.md`](../handoff/2026-08-11-kanban-authority-swap/030-dev-brief.md) §5。


> **2026-08-11 创始人裁决：自建**（后端 + 前端 + Backlog 作 markdown 承载层）。调研依据见 [`research/agent-coordination-landscape-2026-08.md`](../research/agent-coordination-landscape-2026-08.md)：市面上没有可嵌的协调件，全是要当主语的 orchestrator。

### 6.6.1 现状（核实过，别凭印象猜）

| | 真相 |
|---|---|
| `hermes-webui` | vendored、读 Hermes 的 `kanban.db`。**不动它**——切换后它降为存量 Hermes 板的视图，新卡不出现在那里是预期行为 |
| **OC Cockpit 前端** | **已存在且成规模**：`cockpit/web/` **105 个源文件**（`BoardView.tsx` · `BoardCardDrawer.tsx` · `CardGraphView.tsx`）· `panel/` 26 · `contract/` 22 · e2e + 视觉快照 |
| 权威 | ADR-0083 + [`cockpit-board-surface-spec-and-plan.md`](cockpit-board-surface-spec-and-plan.md) |

### 6.6.2 关键性质：契约层是生成物 + 带漂移闸

`cockpit/contract/board-actions.gen.ts` 头注逐字：「生成物，**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 **brain 真相源**产出……由 `persona.py::BOARD_WRITES` 映射而来（`kanban_X` → `board.X`）……改这里只会让下一次 `--check` 报漂」。

**所以：保契约、换契约背后的投影实现**——与 §6.2「保签名换实现」同一条策略，高一层。只要 intent 名不变，`board-actions.gen.ts` **一个字节不用改**。

### 6.6.3 四件事

| # | 做什么 |
|---|---|
| 1 | **重指投影**：`app/board_resources.py` + `cockpit_api.py` 从 Hermes kanban → `backlog_backend` + `oc.db`。`cockpit/contract/board.ts` **不动** |
| 2 | **扩契约（新增，非重写）**：`BoardCardDetail` 加 `FINDING`（`audience: human`）· `BoardCardBrief` 加 lease holder + 过期倒计时 —— **Backlog 没有 lease 概念，这是 OC 独有的那一列** |
| 3 | **跨项目统一视图**：Backlog per-project，50 项目的合并视图只能 OC 自己做 |
| 4 | ~~`hermes-webui` 退役~~ → **不退役**（创始人 2026-08-11 更正）。可选：给页面挂一句「此页为存量 Hermes 板」的横幅；**不做也不影响正确性**，但要确保知道这事的人不止一个 |

### 6.6.4 验收

- e2e（`board.spec.ts` / `board-view.spec.ts`）+ 视觉快照换数据源后**全绿**。
- `gen-cockpit-artifacts.py --check` 无漂移。
- 座舱上能看到 lease holder 与过期倒计时（今天没有的信息）。

### 6.6.5 明确不做

- **不重建通用看板 UI**（`BoardView` / `CardGraphView` / `BoardCardDrawer` 保留）。
- **不放开 `BOARD_ACTIONS` 闭集** —— ADR-0083 §3 逐条判过：`claim` 不放行，认领是执行手的动作，人去 claim 会与 dispatcher 抢同一个 run。
- **不嵌 `backlog browser`**（per-project · 无认证 · 可写 = 绕过 Brain 的写路径）。但**过渡期可用它顶单项目深看**，OC 前端不必第一版全功能。

---

## 7. S5 —— 卡 = 信箱

### 7.1 数据契约

⚠️ **动手前先做 §2.3 第 2 条**：核对哪几节能直接复用原生字段（`implementationNotes` ≈ `NOTES`，`finalSummary` ⊂ `FINDING`），**能复用就不造自定义 SECTION**。下面是不能复用时的形态：

```markdown
---
id: ...            title: ...        status: ...
dependencies: []   parent_task_id: ...   milestone: ...   assignee: []
---

<!-- SECTION:INHERITED:BEGIN -->   <!-- audience:agent derived:true -->
<!-- SECTION:INHERITED:END -->

<!-- SECTION:NOTES:BEGIN -->       <!-- audience:agent -->
<!-- SECTION:NOTES:END -->

<!-- SECTION:FINDING:BEGIN -->     <!-- audience:human append-only:true -->
<!-- SECTION:FINDING:END -->

## Acceptance Criteria             （Backlog 原生 AC + DoD，audience:human）
```

### 7.2 写权闸（每条都要有负例测试）

| 节 | 规则 | 违规行为 |
|---|---|---|
| `INHERITED` | 只有编译器写 | 手写 → 下次重算覆盖，且记一条 warn |
| `NOTES` | 持 lease 的手 | 无 lease → 拒 |
| `FINDING` | 持 lease 的手，append-only | diff 含删除/改写行 → **拒整次写** |
| `ACCEPTANCE` | 判据段建卡写死，证据段手填 | 手改判据段 → 拒 |

⚠️ **不得把 `.locks/` 当作并发正确性的依据**（法则 3）。定序永远是 `oc.db` 的 `BEGIN IMMEDIATE`；`.locks` 只是白拿的第二道保险。

### 7.3 读面：`audience` 双投影

- `work_context`（手侧）→ 只出 `audience: agent` 的节 + WorkItem 级 `ask`
- cockpit / `/next` / `/result`（人侧）→ 只出 `audience: human` 的节
- **同一份卡，零重复真相。** 复用已有的 `@read(audience=)` 概念，不新造词。

### 7.4 验收

- 四条写权闸各有一个负例测试。
- 双投影：同一张卡两种读法，输出**无交集**且并集 = 全卡（除 frontmatter）。
- `work://<project>/<wi_id>-<slug>` 解析仍通，**存量 106 件 ref 零改动**。

### 7.5 明确不做

- 不 fork Backlog.md（glue-only；要什么上游提 issue/PR）。
- 不把 OC 的角色哲学 / Memory / prompt 写进卡——它只承载这四条边。
- 不在卡里存 Hand / Engine / 机器（ADR-0098「位置是常量」，那些进 `oc.db`）。

---

## 8. S6 —— `FINDING → INHERITED` 编译器

> **这是整个设计里唯一的新发明，也是唯一价值未被验证的机制。建议最先跑它的验证。**

### 8.1 触发点

下游卡拿到 lease 的**同一次调用**里（`work_next` 拿到 lease 之后、返回之前，不新增往返），Brain：

1. 读本卡 `dependencies[]`；
2. 取每张上游卡的 `FINDING` 全文；
3. 按本卡 title + acceptance criteria **裁剪**；
4. **整节覆写**本卡 `INHERITED`（派生物，不合并、不追加）。

### 8.2 验收 —— ⚠️ 判据已改（2026-08-11 实验结果驱动）

- 上游 `FINDING` 变更后重新领取下游卡，`INHERITED` 随之更新（可重算）。
- 手改 `INHERITED` 后重算被覆盖，且产生 warn。
- **DAG 边界**：只吃直接 `dependencies[]` 的 FINDING，不串到无关卡。
- ~~**裁剪有效性**：`INHERITED` 应显著短于上游 `FINDING` 全文~~ → **作废，换成下面这条**：
- ★ **分区正确性**：被**丢弃**的每一条，都要能说出一个成立的丢弃理由；被**保留**的每一条，都要对本卡的执行产生可指认的影响。**不看留几条，看分区对不对。**

**为什么换判据**：见 §8.3 —— 实验两次都表明保留率稳定在**一半左右**（5/9、7/15），而那些保留下来的条目**全都是对的**。裁剪率低不等于"不淹"，裁剪率高也不等于"漏"。**同一件 WorkItem 内，底座类发现天然影响几乎所有下游卡**，所以"与上游完全无关的下游卡"这种理想反例，在真实 DAG 里可能根本不存在。

### 8.3 已跑过的验证（2026-08-11，两轮）

材料是本次讨论的**真实产出**（15 条 finding、5 张卡），不是造的数据。

| 下游卡 | 候选 | 我编译 | 冷 agent（厚 desc） | 冷 agent（**薄 desc**） |
|---|---:|---:|---:|---:|
| 写权闸 | 15 | 3 | **7** | — |
| 删 kanban_export | 6 | 2 | — | — |
| cockpit 人面读面 | 9 | **0**（我的预测） | 5 | **5** |

**三条结论：**

**① 冷条件下没退化，反而更好。** 冷 agent 多留的 4 条里至少 3 条是真信号，其中两条是我漏掉的关键连接（`work_lease` 是建议性锁 → 写权闸不能默认它兜底；`kanban_tools` 直接读写别人 SQLite → 存量写路径可绕开应用层校验）。**最大的偏差（我带着全部会话记忆）已消除。**

**② 我的"≈0"预测被证伪，而且薄/厚两次都是 5 条。** 先前记的第 4 条偏差（「cockpit 那次因我加厚 description 而作废」）**不成立**——薄版重跑同样是 5 条。**错的是我的预测，不是实验。**

**③ 编译器的实际选择规则是「读侧留、写侧丢」，而且是对的。** 薄版丢掉的 F1.1/F1.2/F1.4/F1.6 全是写侧（落点安全、已否方案、编辑粒度、并发领卡），留下的 5 条全是读侧约束，且推理不平凡——例如从 F1.7 推出「`finalSummary` 天然是人面摘要位、`modifiedFiles` 天然是"这张卡动了什么"」，从 F1.3 推出「unit 目录里没有 `.git` → 读面不能靠 git 拿历史」。

> **净判决：机制成立。** 冷 agent 能在只看卡文本 + 上游 FINDING 的条件下做出**正确分区**，且能做出人没做出的推理。S6 值得实现。

**仍然成立的两条局限**（不阻断，但要在 P4 复核）：

1. finding 和卡都出自同一次讨论，相关性边界可能比真实场景干净
2. 样本仍小：3 张卡、15 条 finding、**单跳 DAG**——多跳传递（A→B→C）是否失真完全没测

### 8.4 由此产出的一条硬约束（写进 S5/S2）

> **卡的 description 决定编译器能不能判断相关性。**

⚠️ **本条的论据要更正**：原先用「薄 desc 得 0 条、厚 desc 得 5 条」来论证，**那个对比不成立**（薄版重跑也是 5 条）。

但结论本身仍然成立，只是理由换成正面的：薄版那次，编译器是**靠卡的 title「给 cockpit 加人面读面」**完成分区的——`title` 里有"人面读面"四个字，它才能判定"写侧的都不相关"。**如果 title 和 description 都含糊（比如叫"处理一下座舱"），这个分区就做不出来。**

**`FINDING → INHERITED` 不是白拿的，它的前提是上游把卡写清楚**——这条是 `plan://contract`（§4.3）里"粒度判据"那一行存在的理由。

### 8.5 明确不做

- 不跨 WorkItem 编译（只沿本 project 内的 DAG）。
- 不做双向（下游的发现不回流上游）。

---

## 9. S7 —— 关单分流器

### 9.1 动作

关单时产出一份清单，**逐条**问，判断权在人（ADR-0062，**不做硬门**）：

```
输入 = ledger.shifted ∪ ledger.new ∪ FINDING 各条
每条四选一：
  这是个决策       → 起草 ADR（docs/adr/）
  现状变了         → 改 docs/design/ 对应章节
  跨任务还成立     → learn_deposit(content, role=卡的 assignee)
  就这件活的       → 随卡 archive
```

`role` 取**卡的 assignee**，不靠 LLM 猜——沿用 `reflux.py` 的既有纪律。

**与 `ledger[]` 的分工（不合并）**：`ledger` 是机器账本（四态闭集、锚定 `success_criteria`、住 `oc.db`、由 `/result` 产）；`FINDING` 是手写的散文（住卡的 SECTION、随时 append）。

### 9.2 验收

- 一张真卡跑通全链：`FINDING` 三条 → 一条进 `learn_deposit`、一条进 `docs/design/`、一条 archive。
- `learn_deposit` 落进 `<center>/memory/<project>/*.md` 且带 `[slug][role]` 标签，能被 `memory_find` 检出。
- 卡 archive 后 `<unit>/backlog/tasks/` 为空 —— **层 2 稳态近乎空**。

### 9.3 明确不做

- 不做硬门（不许"没分流完就不让关卡"）。
- 不碰策展的 `MEMORY.md` / `USER.md`（上浮那步留人工，`cockpit_api.py:290` 的既有纪律）。

---

## 10. S8 —— 声明面收敛

| 改哪 | 怎么改 |
|---|---|
| `context/workitem/materialize/templates/single/` | 删 `spec.md` `plan.md` `acceptance.md` `report.md` `artifact-index.yaml`，换成一个卡模板 |
| `context/workitem/core/work-doc.schema.json` | 换成卡的 SECTION 契约 |
| `context/workitem/ops/selftest_workitem_docs.py` | 断言换成四个 SECTION + 写权闸 |
| `context/workitem/materialize/create-context.py`（495 行） | **删**（净减代码） |
| 各域 `domain.yaml` 的 `carriers[]` | `flowed` 档四条（`spec`/`plan`/`report`/`artifact-index`）→ 一条 `card`；artifact 指针改进 `oc.db` |
| `memory_space.frontmatter_errors()` | 文种闭集 `spec\|plan\|acceptance\|report\|note` → `card\|note` |
| `context/workitem/ops/gen-work-index.py` | 索引源换成直接解析（§2.2） |

**闸**：`context/ops/validate_carriers.py` 五条规则全绿；`promote_to`/`evict` 孤儿闸对新的 `card` carrier 必须命中（关单分流即它的 `promote_to`）。

⚠️ 本阶段**不新增 ref scheme**（`work://` 复用），但 `read_schemes()` 从 `templates[].uriTemplate` 派生，若变要一并核（`selftest_ref_schemes.py`）。

---

## 11. S9 —— ADR + design

### 11.1 立 ADR（一篇或两篇，选型与分层可拆）

必须显式记账：

- **supersede** ADR-0081 的 authority 结论（Hermes Kanban → Backlog.md + `oc.db`）
- **supersede** ADR-0061 的**容器与文种**那半，**继承**其生命周期与积分边
- 显式回答 ADR-0096/0098 的落点归属（`work://` 身份不变，unit 内布局换）
- 声明 ADR-0095 **不动**（`/ask` 零存储、`ask{}` 挂 WorkItem、`ledger[]` 留 db）
- **显式废止 ADR-0002 那条「拆卡必须在 ① 上推理」的成本纪律**（S2 步 2-3）
- 记 S0 的四个答案与接入形态定案

### 11.2 改 design（此前一律不许动）

| 文档 | 改什么 |
|---|---|
| `context-plane.md` | §2.4 持久度表 · §3.2 六步（②去 spec、④改 ACCEPTANCE+db）· §2.3 溢出判据**降级到层 1** |
| `context-layers.md` | 19 条 carrier 表的 `flowed` 档收敛 |
| `memory-plane.md` | §2 布局（unit 内 `backlog/tasks/`）· §4 文种闭集 |
| `workitem-execution.md` · `execution-model.md` | authority 换人 |
| `command-surface.md` | 确认 `/ask` `/result` 描述仍逐字为真（预期无改动） |

---

## 12. 迁移与回退

- **存量**：106 件 `work://` ref **零迁移**（身份不变）。旧的五文种单元保持可读，不批量转换——关单后自然退役。
- **过渡期**：现有 Hermes 路径当**旧 backend adapter 保留**，直到 S1+S3 验收通过且跑满一个真实 WorkItem 周期。
- **回退**：S4 之前任何阶段回退 = 停用新路径、adapter 切回 Hermes，无数据损失（卡文件本身仍是可读 markdown——这正是 §3.2 第 14 条验收在保的东西）。

---

## 附录 A · Hermes kanban 补偿层清单（S4 的贷方）

**为什么单列**：OC 里有一批模块**只因为 Hermes kanban 缺某个原语而存在**。它们不是要迁移的资产，是换完之后可以拆掉的绷带。

好消息是**不用猜**：每一处的 docstring 都自己写明了绷带是为哪个伤口打的。

| 模块 | 行数 | 代码自述的存在理由 | 换完之后 |
|---|---|---|---|
| `domains/work/workitem_boards.py` | 176 | `:6`「Hermes **没有任何删除或归档看板的原语**（全仓零命中）」；`:15` 自称「**唯一诚实的补偿**」 | **部分死**。`live_boards()`（`:42`）的伤口消失（Backlog 有 `milestone archive`、unit 目录可整体 archive）；`board_projects()`（`:80`）与 `pickup_boards()`（`:124`，业务判断，见 `kanban_tools.py:874`）**要留**。⚠️ `live_boards` 有 **6 处调用方**（`housekeeping_tick` · `pull_next` · `board_resources` · `recall_api` · `work_api` · `adapters/kanban`），删它要一并改 |
| `domains/work/work_lease.py` | 192 | `:9-10`「**建议性乐观锁**，不是强一致 claim —— bridge 仍是 run 的唯一持有者」 | **不删，升格**（S3 步 3-2）。改的是 docstring 里那段自我限制，不是事务实现 |
| `domains/execution/kanban_export.py` | 192 | `:3-9`「`hermes-home/kanban/` 今天**完全没有备份**（129 板 · 1231 张卡 · 411 条 run · 约 30MB）」 | **大概率整个死**（卡本身就是 markdown）。⚠️ 它在 brain-mcp 里**零 Python 生产消费者**（只有 selftest 引用）——删之前先确认它不是由脚本/cron 调起的 |
| `app/adapters/kanban.py` `scan_boards()` | — | `:26`「`known_boards()` 随历史线性增长且**永不回落**（Hermes 没有删板原语）」 | 同第 1 条，随 `live_boards` 一起简化 |
| `domains/execution/pending.py` | 245 | 「格式住在 **runner 私有模块**里、座舱侧没有；`pending → resolved` 的状态判定**根本没有实现**」 | ❌ **要留，别误删**。它治的是「座舱能力与执行体无关」，**与谁当看板无关** |

**小计**：约 **368 行**大概率可删；`work_lease` 192 行语义升格但代码基本不动；`pending` 245 行与本次无关。

**动工纪律**：每删一条补偿层，**先在 commit message 里引它 docstring 的原话**，说明伤口已消失。不要静默删除——那些自述是下一个人判断「这是绷带还是必需品」的唯一依据。

---

## 附录 B · `kanban_tools` 41 个函数分堆表 ✅ S3-1 已完成（2026-08-11）

**最重要的发现：不是三堆，是四堆。** 有 11 个函数是**混合**的——一次调用里同时做「卡状态迁移」和「run 守卫」。它们不能整体归边，**必须拆成两次调用**（先 `oc.db` 判 run，再写 Backlog 卡），这才是 S4 的真实复杂度所在，不是函数个数。

### B.1 卡语义 → Backlog（15 个）

| 函数 | 调用点 | 落点 |
|---|---:|---|
| `get` | 15 | `task view --json` + 直接解析 |
| `create` | 12 | `task create`（⚠️ 需原子性补偿，见 §6.3 步 4-2） |
| `list_cards` | 8 | 直接解析 + 按 status 分桶 |
| `list_for_roles` | 7 | 按 `assignee` 过滤 |
| `comment` | 5 | Backlog 原生 comments |
| `boards` | 5 | Backlog project 枚举（目录扫描） |
| `subgraph` | 9 | `dependencies[]` + `parent_task_id` 闭包 |
| `list_cards_by_status` | 3 | 同 `list_cards` |
| `known_boards` | 3 | 目录扫描 |
| `comments_of` | 3 | 原生 comments |
| `list_ready` | 2 | 直接解析 + 拓扑判 ready |
| `board_known` | 2 | 目录存在性 |
| `board_activity` | 2 | 从卡的 `updated_date` 算 |
| `graph_roots` | 1 | DAG sink |
| `set_priority` | 1 | 原生 `priority` + `ordinal` |
| `reassign` | 1 | 原生 `assignee` |
| `comments_since` | 1 | 原生 comments |
| `blocked_cards` | 1 | 按 status 过滤 |

### B.2 run 语义 → `oc.db`（8 个）

| 函数 | 调用点 | 落点 | 现状 |
|---|---:|---|---|
| `claim` | 14 | `work_lease` | ✅ **已在生产**，S3-2 升格即可 |
| `signal` | 8 | 新表或 `record` | 手→bridge 信号 |
| `emit_event` | 6 | OUTBOX 表 | 幂等事件日志 |
| `check_run` | 5 | `work_lease` 查询 | cooperative-cancel |
| `events_since` | 3 | OUTBOX 读 | reconcile 游标 |
| `active_runs` | 3 | `work_lease` join | 座舱只读投影源 |
| `closed_runs` | 2 | attempt 历史 | Records 投影 |
| `read_signal` | 1 | 同 `signal` | bridge 侧 |
| `events_after` | 1 | OUTBOX 按时间 | |

### B.3 ★ 混合 —— 必须拆成两次调用（11 个）

**这一堆是 S4 的真实工作量。** 每个都要改造成「先在 `oc.db` 的同一事务里判 run/lease，再写 Backlog 卡」——即法则 2「先拿租约，再写文件」的具体落地。

| 函数 | 调用点 | run 那半（`oc.db`） | 卡那半（Backlog） |
|---|---:|---|---|
| `complete` | **17** | 校验 `expected_run_id`（**迟到的 complete 必须被拒**） | `task edit -s Done` |
| `block` | 7 | 待人项入 `pending` | `task edit -s Blocked` |
| `cancel` | 4 | 关 run（`current_run_id→NULL`） | 卡归档 |
| `board_digest` | 4 | 事件游标 | 板快照 |
| `card_observation` | 3 | 最新事件游标 | 卡正文 |
| `awaiting_hand_multi` | 3 | `run_id` + 等待判定 | running 卡列表 |
| `unblock` | 2 | 清 pending | `task edit` + 重算 ready |
| `awaiting_hand` | 2 | 同 multi | 同 multi |
| `attachment_get` | 6 | —— | 附件字节（⚠️ Backlog 有 `assets/`，需核对是否够用） |

### B.4 可弃（订正后：2 个，不是 4 个）

> ⛔ **本节于 2026-08-11 订正（ADR 0112 执行时实测）。原表把 `find_by_created_by` 与
> `cancel_subgraph` 判成「0 调用点 · 死代码」，两条都不对。** 上一程按那张表删过一次，
> 结果是把两个**静默故障**送进生产：
>
> - 删 `cancel_subgraph` ⇒ 作废一件活只改 WorkItem 的状态，**卡全留在板上继续跑**；
> - 删 `find_by_created_by` ⇒ `bind_root` 那个 saga 失去崩溃恢复入口，
>   **崩在「建完卡」与「写绑定」之间的重试会建出第二张 root 卡** —— 两张都合法，活静默分叉。
>
> 两个都已在 `kanban_backlog_run` 补回（commit `f0a95acf`）。
> **别再信原来那两行。** 教训:调用点计数是 grep 出来的（见 §「动工前重跑一次」那句），
> 而这两个的真调用方走的是**端口注入**（`app/wiring.py` 的 `cancel_subgraph` 端口）
> 与**跨域方法调用**（`workitem_service.bind_root` → `self.kanban().find_by_created_by`），
> 三种 `K.<fn>` 别名一个都不匹配。**grep 数不出来的调用点，不等于没有调用点。**

| 函数 | 调用点 | 为什么可弃 |
|---|---:|---|
| `instantiate_template_graph` | **0** | 真·死代码；且模板图是 Hermes 独有概念 |
| `open_connection` | 6 | **Hermes 连接语义**（ADR-0097 W5 的连接复用优化）。新后端无"连接"概念——读是直接解析文件、写是起进程，**这个抽象整个消失**。6 个调用点随之简化 |

**订正为「不可弃」的两个**（实现已在 `kanban_backlog_run`）：

| 函数 | 真调用方 | 少了它会怎样 |
|---|---|---|
| `cancel_subgraph` | `app/wiring.py` 的同名端口 → `workitem_cancel` | 作废一件活只改状态，卡继续在板上跑 |
| `find_by_created_by` | `workitem_service.bind_root`（saga 崩溃恢复） | 重试建出第二张 root 卡，活静默分叉 |

**另一个不该弃的**：

| 函数 | 调用点 | 处置 |
|---|---:|---|
| `register_role_executor` | 1 | 端口注入，与后端无关，保留在 `kanban_tools` 外层。2026-08-11 改成**转发**到 `kanban_backlog_run.register_run_plane(role_executor=)` —— 改造前两处各写各的状态，只更新一处就会让门面与执行面对同一个角色给出不同答案 |

### B.5 对 S4 报价的影响

- **B.1 那 18 条**是直接翻译，最简单
- **B.2 那 9 条**里 `claim` 已在生产，其余是新写但语义清晰
- **★ B.3 那 11 条是真正的工作量**——每条都要重新设计成两段式事务，且 `complete`（17 个调用点）是全表最密的一个
- **B.4 那 5 条净减代码**，其中 `open_connection` 的消失会顺带简化 6 个调用点

> **修正一个先前的说法**：原文说「38 个有活调用点」，按本表实际是 **37 个有活调用**（3 个死函数 + `open_connection` 虽有 6 个调用点但抽象整体消失）。分堆合计 18 + 9 + 9 + 5 = 41 ✅

---

## 13. 立刻可做的第一步

**两条线各有一个起点，建议同时开：**

- **线 A（便宜、决定设计成色）**：重跑 S6 §8.3 那个被作废的证伪实验——用**原始薄 description** 的卡，让冷 agent 编译，看是否输出接近空。零 OC 代码改动。
- **线 B（决定报价）**：S3 步 3-1，把 41 个函数分三堆填进附录 B。纯读代码，不改行为。


---

## 12. 收尾状态（2026-08-11 自动执行完毕）

### 12.1 已落地(全部带常驻选测)

| 交付 | 选测 |
|---|---|
| `work_lease` 权威 claim（`acquire`/`verify`/`held_by`/`held_map`） | `selftest_work_claim` **21/21** |
| `backlog_backend`（读直接解析 / 写走 CLI / 整批建图原子性 / 对账） | `selftest_backlog_backend` **24/24** |
| `card_mailbox` 四条边 + DAG 编译器 + 关单分流器 | `selftest_card_mailbox` **23/23** |
| `kanban_backlog_facade` 卡语义 18 个（签名逐字对齐 kanban_tools） | `selftest_kanban_facade` **20/20** |
| 拆卡脱钩 + `plan_contract` 防漂移闸 | `selftest_planreq` **24/24** |
| 座舱租约列（`CardLease`） | `selftest_projection_board` **63/63** 无回归 |

**S4 的实现已经全部就位**——`kanban_backlog_facade` 的 18 个函数**参数名与顺序逐字对齐**
`kanban_tools`（由 `ast` 源码解析比对，常驻断言）。**切换塌成一行 import**：

```python
# kanban_tools.py 里最终只需要这一段
if os.environ.get("OC_CARD_BACKEND") == "backlog":
    from kanban_backlog_facade import *   # 卡语义 18 个
```

### 12.2 刻意未做（不是遗漏，是判断）

| # | 未做 | 为什么 |
|---|---|---|
| 1 | **在 `kanban_tools` 里落那行 import** | 该模块在裸 host 上**根本 import 不了**（`execution_adapter` 模块级就 `kb = hermes_native.kb()`，需 `hermes_cli`），而那 **36 个测试文件正是换后端的回归网**。跑不了回归网就改 41 个函数是盲改，不做。**留给有容器/vendor 的机器**，届时先跑那 36 个再切 |
| 2 | **混合那 9 个函数的两段式改造** | 同上——它们要改成「先 `oc.db` 判 run，再写卡」，正是回归网最该守的地方 |
| 3 | ~~`hermes-webui` 退役~~ | **不退役**（创始人更正）。只是不再用它的 kanban，页面留着。切换后新卡不出现在该页 = 预期行为 |
| 4 | **S8 声明面收敛** | 旧五文种模板**现在还在被活着的 Hermes 路径用**。在切换之前删它们会打断在跑的系统。必须在 1 之后 |
| 5 | **改 `docs/design/`** | 法则 5：ADR 落定前不改。ADR 0110 目前是 `proposed`，转 `accepted` 的前提就是 1–4 |

### 12.3 顺带修掉的既有问题

- `work_lease` 的 `expires_at` 列**INSERT 时一直在写却从没被读过**；旧判据 `acquired_at < now - TTL` 用**当前** TTL 回算，改一次 `OC_WORK_LEASE_SECS` 会追溯性改变已存在租约的有效期。已改走 `expires_at` 并加常驻断言。
- `_apply_profile_landing` 整段裹在 `except Exception: pass` 里——Hermes 不可导入时 assignee 校验**完全不发生且完全静默**。现在判据源是 OC 自己的 roster，**总是会跑**。
- briefs 里「A→B→A 两步环拦不住」是**过期信息**：实测环检测完整可用（两步、三步都拦下并报出环路径）。已更正并写进防漂移闸。
- 三篇调研档缺去锚定 banner 的字面（校验器要「历史调研档」/「设计深挖」），已修；ADR 校验器错误数 37 → **33**，剩余全是他人文件。
