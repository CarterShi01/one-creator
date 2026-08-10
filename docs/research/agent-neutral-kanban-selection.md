> ⚠️ **历史调研档 · 非现行真相源。** 本文接续 [`agent-neutral-kanban-initial-research.md`](agent-neutral-kanban-initial-research.md)，补上初步档缺失的**生态活跃度数据**，并按**使命**（不按现有实现）重估适配性，给出选型建议。系统当前状态仍以 [`../design/`](../design/) 为准；当前已接受的 Task/DAG/Run authority 仍是 Hermes Kanban（[ADR-0081](../adr/0081-workitem-business-context-hermes-single-task-authority.md)）。**本文不是实施规范**，采纳需另立 ADR。

# 中立 Kanban 选型：生态数据 + 按使命重估 → 建议采用 Backlog.md

> 📌 **2026-08-11：标题里的「Kanban」是个误框，保留是为了不改历史，但读的时候要换算。**
> **Backlog.md 不是 kanban** —— 它的原生分类是 `tasks/` `drafts/` `milestones/` `docs/` `decisions/`（`decisions/` 就是 ADR），`MANIFESTO.md` 自称 "Markdown-native **task manager**"，核心循环 `capture intent → review scope → plan → review → execute → verify → preserve the record` **全是"让工作可被审查"，没有一个词是调度**。它是**一个 markdown 的项目工作区**。
> 本文实际做的事是「**换一个 markdown 承载层 + 把定序权收回 `oc.db`**」——§6 的一句话架构早就说清了，只是标题没跟上。
> **「看板」由 `oc.db` + cockpit 演**（2026-08-11 创始人拍板）：它 = `oc.db` 定序 + cockpit 的 `BOARD_ACTIONS` 闭集 + persona 失明 + `pending.py` 的「座舱能力与执行体无关」，四样任何外部看板都给不了，而 OC 已经全有。详见 [`workitem-context-layer-redesign.md`](workitem-context-layer-redesign.md) §9.5.1b。

- **调研日期：** 2026-08-10
- **数据口径：** GitHub REST API 实测（authenticated），提交数按 `since` 全分页计数，非 API 默认截断值
- **结论一句话：** **选 Backlog.md，不选 Veritas Kanban。** 判据从"谁的运行内核最全"改成"谁的**边界物**最好"，生态数据与使命判据同向，且 OC 已经拥有初步档以为需要自建的那层 runtime。

---

## 1. 本文相对初步档修正了什么

初步档做对了现状审计（§3 五项能力逐项审计、§4 Hermes 代码量实测）——那部分本文全盘接受，不重做。本文只改三件事：

| # | 初步档 | 本文 |
|---|---|---|
| 1 | 无任何 star / 活跃度 / 维护者集中度数据 | 补齐 13 个候选的实测数据（§3） |
| 2 | 判据 = "谁替 OC 承担最难重造的**生命周期正确性**"（§5 末） | 判据 = "谁提供最好的**边界物**"——由使命推导（§2） |
| 3 | 建议顺序：Veritas 首选 spike，Backlog 作 fallback（§9.2） | **反转**：Backlog.md 为主，Veritas 不值得 spike（§7） |

另指出初步档的一处事实高估与两处判据不一致（§5）。

---

## 2. 先修判据：kanban 在使命里到底是什么

初步档的选型判据是「谁已经替 OC 承担最难重造的那部分**生命周期正确性**」。这条判据把 kanban 当**调度器**来选。

但按 [`CLAUDE.md`](../../CLAUDE.md) 的第一性，这正是被稀释的那一轴：

> 第一性：AI 会把单点问题、专精人才**完全稀释**——任何"专精"都能被 agent 按需复现。
> 唯一没被稀释的轴，是**在人与 agent 协作的每一道边界上管理上下文**的能力。

claim / lease / attempt / stale reclaim 是一个**定义清晰、有标准解、可被 agent 按需复现**的状态机——它恰好是"专精"的教科书例子。把它当成选型的第一判据，等于押注在被稀释的那一轴上。

使命真正稀缺的是**边界物**：一个对象，人 30 秒读完能决策（人侧分辨率：exception-first、一眼可决），agent 读完能不跑偏地执行（agent 侧分辨率：意图保真、不被淹）。**放大 = 降低边界熵**，而熵降在哪里，就该选在哪里。

于是判据改成：

> **谁提供的介质，能同时对人便宜、对 agent 保真，且在工具消失后仍然成立？**

三项都答得上的介质只有一个：**git 里的 Markdown**。

| 介质 | 人侧 | agent 侧 | 工具消失后 |
|---|---|---|---|
| Markdown in git | 直接读、直接 diff、直接 review | 零 schema 翻译损耗 | **文件仍然完整可用** |
| SQLite 控制面 | 必须经工具投影才能看 | 必须经工具 API 才能读 | **只剩一个没有读取器的二进制** |

第二行正是「不锁死」不成立的样子。**这条判据一改，选型结论就翻了**——因为 Veritas 的强项（运行内核）在新判据下不加分，而它的弱项（真相住在私有 schema 里）在新判据下是致命的。

---

## 3. 生态数据（初步档完全缺失的那半）

GitHub API 实测，2026-08-10。⚠️ 注意 `watchers_count` 是 GitHub 的已知坑（它返回 star 数），下表 **watchers 列取 `subscribers_count`**，即真正订阅通知的人数。

| 项目 | stars | forks | **watchers** | contributors | commits 30d | commits 90d | **头号作者占比(90d)** | license | 仓龄 | 最近 release |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---|
| **Backlog.md** | **6,436** | 384 | **18** | 51 | **243** | 354 | MrLesk 93% | **MIT** | 14 个月 | v1.50.1 **@ 今天** |
| **Veritas Kanban** | 812 | 100 | **2** | 10 | 205 | 533 | BradGroux **95%** | MIT | **6.5 个月** | v6.1.0 @ 07-26 |
| Routa | 1,781 | 248 | 12 | 25 | **7** | 54 | phodal 57% | MIT | 6 个月 | v0.19.0 @ 06-22 |
| Kan | 5,327 | 439 | 17 | 46 | 10 | 78 | hjball 87% | AGPL-3.0 | 2.8 年 | v0.6.0 @ 06-29 |
| vibe-kanban | 27,728 | 2,948 | 114 | 61 | **0** | **0** | — | Apache-2.0 | 14 个月 | **04-24（已死）** |
| Plane | 55,778 | 5,286 | 174 | 100+ | 34 | 103 | 分散 | AGPL-3.0 | 3.7 年 | v1.4.1 @ 08-07 |
| WeKan | 21,027 | 2,997 | 530 | 100+ | 1,716 | 2,895 | xet7 92% | MIT | 12.6 年 | v10.79 @ 今天 |
| Kanboard | 9,785 | 1,986 | 304 | 100+ | 7 | 37 | dependabot | MIT | 12.6 年 | v1.2.53 |
| PLANKA | 12,326 | 1,338 | 80 | 100+ | 11 | 15 | — | NOASSERTION | 6.9 年 | v2.2.1 @ 今天 |
| Focalboard | 26,386 | 2,577 | 156 | — | **0** | **0** | — | NOASSERTION | 5.8 年 | **2024-06（已死）** |
| Huly | 27,288 | 2,095 | 77 | — | 19 | 86 | 分散 | EPL-2.0 | 4.5 年 | v0.7.426 |

### 3.1 三条必须读出来的信号

**① Veritas 是全表**风险最高**的依赖档案，而初步档把它列为首选。**

812 stars 配 **2 个 watcher**。stars 便宜（一条 demo 推文即可），watcher 才代表"我依赖它、它变了我要知道"。4 个 open issue 配 100 个 fork，说明**基本没有人在真跑它**——真在生产跑的项目会持续产 bug 报告。再叠加：仓龄 6.5 个月、10 个 contributor、**90 天 533 次提交里 508 次是同一个人（95%）**。

这不是"年轻但有潜力"，这是**单人高速改写中的原型**。把 OC 的 task authority 押在上面，等于把最难恢复的那份数据交给一个尚未被任何第三方压过的 schema。

**② vibe-kanban 是同类目的实证反例。**

27,728 stars——比 Backlog.md 高 4 倍、比 Veritas 高 34 倍——**90 天 0 提交，已停更**。它和 Veritas 是同一个品类（面向 coding agent 的 kanban），同一个时代（2025-06 建仓）。**star 数不预测存活。** 这一行的价值是把"Veritas 有 812 star 说明有人认可"这个直觉直接证伪：认可与存活在这个品类里没有相关性。

**③ Backlog.md 是 agent-native 一档里唯一健康的。**

6,436 star / 384 fork / 51 contributor / 30 个 open issue（有人真在用才有 bug 报）/ **今天发布 v1.50.1**。50 个 minor 版本意味着它已经经历过足够多次 API 演进并且在做版本纪律；npm 分发也让下载量成为可核对的第二信号。

它同样是维护者高度集中（93%）——**这条风险必须诚实记账**。但两者的失败后果完全不同：

> Backlog.md 停更 → 你失去一个 CLI，**任务文件仍是你 repo 里可读可改的 Markdown**。
> Veritas 停更 → 你失去你的任务数据库**唯一的读取器**。

**选依赖不是选谁不会死，是选谁死了你还活着。** 这一条单独就足以定序。

### 3.2 其余候选一句话

Routa 30 天只剩 7 次提交（90 天 54 次），势头在掉；且初步档 §8 对它"产品意见与 OC 重叠大"的判断成立。Kan/PLANKA/Kanboard/Focalboard/Huly 都不解决 agent 侧问题，且 AGPL / NOASSERTION 会额外引入许可证审查。WeKan 12 年老项目但 92% 提交来自 xet7，且它是纯人类看板。**都不进入决赛。**

---

## 4. Backlog.md 实测能力（源码/仓库核对，非 README 转述）

核对对象：`MrLesk/Backlog.md` 默认分支，含其**自举**的 `backlog/tasks/` 真实任务文件。

**任务文件形态**（取自其自身仓库 `backlog/tasks/back-24.02 - ....md`）：

```yaml
---
id: BACK-24.02
title: 'CLI TUI: Add milestone swimlanes to interactive board view'
status: To Do
assignee: []
created_date: '2025-12-17 21:42'
updated_date: '2025-12-17 22:11'
labels: [cli, tui, enhancement]
dependencies: []
parent_task_id: BACK-24
priority: low
ordinal: 22000
---

## Description
<!-- SECTION:DESCRIPTION:BEGIN -->
...
<!-- SECTION:DESCRIPTION:END -->
```

原生具备：

| 能力 | 证据 |
|---|---|
| **DAG** | frontmatter 的 `dependencies[]` + `parent_task_id`（父子 + 依赖两根边都在） |
| **分节可机器编辑** | `<!-- SECTION:X:BEGIN/END -->` 定界符——agent 改一节不会碰坏另一节 |
| 验收判据 + DoD | 原生 acceptance criteria + 可复用 Definition of Done 清单 |
| milestone | 原生，可承载 WorkItem 粒度 |
| **稳定机器契约** | `--json` 在 `task list` / `task view` / `search` 上是**版本化稳定输出** |
| MCP | stdio server：`task_*` / `milestone_*` / `document_*` / `definition_of_done_defaults_*` + dependency tools；其 `src/mcp/README.md` 自述「Everything routes through existing Core APIs so the MCP layer stays a protocol wrapper」 |
| 看板界面 | 终端 Kanban（`backlog board`）+ 本地 Web UI（`backlog browser`，只听 127.0.0.1） |
| 分发 | MIT · npm / brew / nix · local-first · 无服务端 · 无 telemetry |

**明确没有**：原子 claim / lease / heartbeat / attempt / stale reclaim（文件模型，last-write-wins）；身份 / principal / scope / policy / audit；跨机派发。

### 4.1 上游的"存在理由"与 OC 同向——这条比功能表更重要

Backlog.md README 的立论：

> "AI agents can now produce more plausible code in an hour than you can carefully read in a day. The bottleneck is no longer writing code. **It's your attention.** ... you can read a screenful of task specs with acceptance criteria before any code exists"

对照 [`CLAUDE.md`](../../CLAUDE.md)：

> **人**：带宽固定，要"少"——压到 exception-first、一眼可决。
> **放大的新定义 = 降低边界熵。**

同一条第一性，两处独立写出。它的**三个 review checkpoint**（spec → plan → code）正是编译器的三个输出点——三个把上下文裁到人侧分辨率的位置；它的 **"one task = one context window = one PR"** 正是 agent 侧分辨率——裁到核心意图最显著、恰好不失真。

选型里最被低估的一条判据是：**上游存在的理由，和你存在的理由是否同向。**

- Veritas 的存在理由是 orchestration（自述：*"Lightweight orchestration harness built for your AI agents"*）→ 它会长向**拥有控制面**，即长向与 Brain MCP **对撞**。
- Backlog.md 的存在理由是 reviewable spec → 它会长向**更好的边界物**，即长向 OC 的核心。

依赖一个跟你抢地盘的上游，每次它发版你都要重新划界；依赖一个跟你同向的上游，它发版是在替你干活。

---

## 5. 初步档的一处高估与两处不一致

### 5.1 事实高估：「Backlog 路线仍需自建一个小运行层」——**那层已经存在**

初步档 §7 把 Backlog 路线的代价记为「这仍需自建一个小型 `oc-runtime.sqlite`」。**实测：它已经在生产里跑着。**

[ADR-0097](../adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md) 已把运行期真相源迁进 `oc.db`，[`runtime-storage-plane.md`](../design/runtime-storage-plane.md) §3 的 schema 里逐字写着：

```sql
CREATE TABLE work_lease (
  board TEXT NOT NULL, card_id TEXT NOT NULL,
  holder TEXT, run_id TEXT, acquired_at REAL, expires_at REAL,
  PRIMARY KEY (board, card_id)
);
CREATE INDEX ix_lease_expiry ON work_lease(expires_at);
```

而 [`brain-mcp/domains/work/work_lease.py`](../../brain-mcp/domains/work/work_lease.py) 已实现：`BEGIN IMMEDIATE` 事务内的过期淘汰 + 判定 + 续租/新领、TTL（45min，`OC_WORK_LEASE_SECS` 可覆盖）、**holder 身份**（`user/hand`，同一 holder 断线重连续租）、终态即时 `release()`、以及一次有署名的 **fail-closed** 取舍反转。

再加上 [`bridge.py`](../../brain-mcp/offline/dispatch/bridge.py) 已有的 120s 心跳 + 7 天沉默 auto-block + **run-id 守卫**，以及 `record` 表的 append-only 回执账本、`kernel/boundary/admission.py` 的稳定身份——

**初步档 §10 验收清单里第 3、4、8 条（并发只能一个拿到 lease、崩溃后 reclaim + 迟到 complete 被拒、runner 走同一 claim 契约）考的机制，OC 自己已经写完了。**

那为什么今天它只是"建议性"的？`work_lease.py` 模块 docstring 自己讲明白了：

> 这是**建议性乐观锁**，不是强一致 claim——bridge 仍是 run 的唯一持有者（ADR 0010 不动）；租约只影响 work_next 的**呈现**，不写 board、不碰原生状态机。

**它是建议性的唯一原因，是 Hermes 的 bridge 持有真 run。** 一旦按目标把 Hermes 降为平级手，**同一张表、同一段事务就自然升格为权威 claim**——这不是"自建"，是**把已有机制从让位改成定序**。代价被初步档显著高估了。

### 5.2 判据不一致：同一把尺子，量 Routa 和量 Veritas 的结果相反

初步档 §8 否掉 Routa 的理由是：

> ROUTA/CRAFTER/GATE、lane policy、review gate 和 worktree orchestration 已接近一套完整 OC。采用它更像替换一部分 OC 组织模型。

但 Veritas 的自述就是 *"orchestration harness"*，且初步档 §6.2 自己也警告：

> 功能面很大，不能把其全部 provider orchestration、workflow 和治理机制都引入 OC。

**同一条"产品意见与 OC 重叠"的判据，量 Routa 时是否决项，量 Veritas 时降级成风险备注。** 按 glue-only 总纲，杀掉 Routa 的那把尺子同样应该把 Veritas 降级。

### 5.3 判据不一致：引了 ADR-0089，却没让它约束结论

初步档 §3.3 自己引用：

> [ADR-0089](../adr/0089-pluggable-planner-fifth-axis-hand-surface-team-commit.md) 的核心发现仍然成立：**规划者可以平级，状态写入仍应单点定序。**

如果状态写入本就该单点定序（Brain MCP 定序），那么"后端是否提供分布式 claim 语义"就**不是核心需求**——因为并发根本不会到达后端。这条恰恰是 Backlog.md 文件模型最大顾虑（last-write-wins）的解药，初步档引了它却没用它，反而把 claim 语义当成 Veritas 的决定性优势。

---

## 6. 建议方案：**SQLite 定序，Markdown 承载**

```text
Hermes(常驻/事件入口) ─┐
Claude Code ───────────┤
Codex ─────────────────┼── Brain MCP 稳定意图 ──┬── oc.db        ← 定序：lease/attempt/身份/审计
Runner ────────────────┘   身份·策略·审计·幂等   └── Backlog.md  ← 承载：spec/DAG/验收/计划/摘要
                                                     (git Markdown)
```

**一句话架构：`oc.db` 决定"谁现在能动"，Backlog.md 承载"这件事是什么、算不算完成"。** 前者是瞬时控制事实（本就不该进 git，ADR-0097 已定"lease 永不导出"），后者是需要被人 review、被 diff、被下一个 agent 读的边界物。

### 6.1 两类真相的归属

| 真相 | authority | 为什么在这边 |
|---|---|---|
| task spec / 依赖 / 验收 / 计划 / 最终摘要 | **Backlog.md（git Markdown）** | 它要被人读、被 diff、被下一个 agent 无损吃进去 |
| claim lease / attempt / heartbeat / 幂等 / session | **`oc.db`（已存在）** | 瞬时、高频、需强一致；恢复一个过期租约比没有更糟 |
| 身份 / scope / policy / 审计回执 | **Brain MCP + `oc.db` `record`** | 租户不变式与 append-only 台账不能住在可被重写的文件里 |

### 6.2 OC 概念 → Backlog.md 落点

| OC 概念 | 落点 | 备注 |
|---|---|---|
| WorkItem | Backlog.md **milestone**（或父 task）+ `oc.db` `workitem` 表存身份/revision | manifest 身份仍在 DB，不下沉进文件 |
| Card / Task | 一个 `.md` 文件 | |
| Task DAG | `dependencies[]` + `parent_task_id` | 原生，不需扩展 |
| `success_criteria` | 原生 acceptance criteria | |
| `ask.verbatim` / `premises` / `not_this` | 专属 `<!-- SECTION:ASK:BEGIN/END -->` 区 | 定界符正好实现「一字不改」——**agent 禁写该节** |
| `ledger[]`（只追加、四态、须锚定） | **留 `oc.db` `record`** | 文件可被重写 → 放不住 append-only 语义 |
| Role / Profile | `assignee[]`（原生就是列表） | |
| **Hand / Engine / 机器** | **`oc.db`，不进文件** | ADR-0098「位置是常量不是状态」——git 里的文件不该带"这份在哪台机上" |
| claim / lease / heartbeat | `oc.db` `work_lease`，**升格为权威** | §5.1 |
| Context 正文 | **已经**在中心 Memory 的 markdown（`work://`，ADR-0098） | 见下 |

### 6.3 一处顺带的收敛（这条是白拿的）

ADR-0098 已把 WorkItem 正文搬进**中心 Memory 空间的 markdown**。Backlog.md 也是 markdown。

于是 **spec 半边与 context 半边第一次落在同一种介质里**——而今天它们是劈开的：正文在 markdown、卡在 Hermes SQLite。跨这道缝的每一次读写都是一次翻译，而翻译就是熵。**消掉它，正好是使命的度量本身。**

### 6.4 并发：不靠后端挡，靠单写者挡

Backlog.md 是 last-write-wins 的文件模型——初步档对此的担心是对的。但解法是结构性的，不是英雄主义的：

1. **Brain MCP 是唯一写者**：只有它调 `backlog task edit`，手一律不碰文件。这本来就是 OC 的架构（ADR-0089：状态写入单点定序）；Backlog.md 的 local-first 文件模型**兼容**单写者，只是不强制——**由 OC 在 Brain 边界强制**，而 OC 本来就在那里强制所有别的东西。
2. **定序点已经有了**：`oc.db` 的 `BEGIN IMMEDIATE`。**先在 SQLite 拿租约，再写文件。** 租约是锁，文件是内容。

### 6.5 集成方式：走 CLI `--json`，不走 MCP client

Backlog.md 是 TypeScript/Bun，OC 是 Python。两条路：

| 方式 | 取舍 |
|---|---|
| **CLI `--json`（建议）** | 它是上游**版本化**的稳定契约；进程隔离，崩了不拖累 Brain；无需在 Brain 里养长连接 MCP client |
| MCP stdio | 需要 Brain 维持 client 生命周期；且其 MCP 自述为 Core 的 protocol wrapper，能力是 CLI 的子集 |

⚠️ **真实成本记账**：核心机要多一个 Node/Bun 运行时依赖。这是普通运维成本，但要写进部署清单，不能装看不见。

> **📌 2026-08-11 修订：本节结论（不走 MCP）站得住，但上表给的判据不是真判据。**
>
> 「不想在 Brain 里养长连接 MCP client」只是运维偏好，不足以否掉一条上游明确为 agent 提供的接口（`src/mcp/README.md` 开篇：「so **local agents** can work with backlog.md」）。
>
> **真判据是访问模式。** ⚠️ 不是"它不支持多项目"——它支持，而且是刻意设计的（README:268：「**A single user-scope server covers every repo**」，靠 roots 跟随 + re-resolve）。
>
> 但它服务的是**编辑器场景**：同一时刻**一个**活跃项目，切换是人的动作、低频。而 OC 座舱要的是**并发扫 50 个项目**——不是"切换活跃项目"，是"同时看全部"。用 re-resolve 去做 = 每扫一个项目 dispose + 重建一次 ContentStore（`src/mcp/server.ts:174-187` 命中第一个有效 root 即 `return`，内部只有一个 `filesystem.rootDir`）。
>
> 于是 50 个并行项目下只有三条路，全部不可取：50 个常驻进程（吃掉 40% 的 inotify 实例配额）· 1 个进程轮流 re-resolve（每次重建语料）· 每次调用起一个 CLI 进程（**实测扫 50 项目 10.8 秒**）。
>
> **正确解是读根本不走它**：Brain 直接读 markdown + frontmatter，实测 1000 张卡 **17ms**，比 CLI 路线快 **635 倍**，且零常驻进程。**写仍走 CLI**（复用 ID 分配 / 依赖校验 / 状态机 / lifecycle 移动），200ms/次只在真写时付。
>
> 一并纠正一处：那 200ms 的大头是 **97MB Bun 二进制的进程启动**，不是它干的活——所以"慢"不是换成常驻进程的理由，是**别把读放进进程**的理由。
>
> 另：npm 包只有 44K、零依赖，真正的东西是 `backlog.md-<platform>-<arch>/backlog` 这个**静态二进制**（`resolveBinary.cjs` 按平台挑）。所以上面那句"要多一个 Node/Bun 运行时"**过重了**——直接调那个二进制即可，Node 只是 npm 包的 launcher。

---

## 7. 建议与下一步

**采用 Backlog.md 作为中立 card/spec 底座；`oc.db` 升格为权威运行内核；Brain MCP 作唯一写者与稳定意图面。Hermes 退回常驻事件入口 + 平级手。**

对初步档 §9.2 的顺序**做反转**，理由如下：

- 初步档让 Veritas 先 spike，是因为它判断「最可能直接复用完整运行内核」。但（a）那层 OC 已经有了（§5.1），（b）在使命判据下它不加分（§2），（c）它的依赖档案是全表最差（§3.1）。**三条同时成立时，spike 的期望收益接近零**——即使 spike 通过，得到的也是"把最难恢复的数据交给一个 2 watcher、95% 单人、6.5 个月的 schema"。
- 初步档 §12 自己列了 6 条关于 Veritas 的未决问题（谁是唯一写 authority、外部 agent 能否原生 acquire lease、Markdown 与 SQLite 边界等）。**那是一份资格审查清单，不是一份采纳清单。**

### 7.1 验收清单：留下来，但换考场

初步档 §10 的 12 条验收是好东西，**保留**——只是把 3 / 4 / 8 条（并发 claim、崩溃 reclaim + 迟到 complete 被拒、runner 同契约）**从"考供应商"改成"考 `oc.db`"**。这是更好的归属：它考的是**你自己的代码**，通过与否你能修；考供应商则通不过只能换供应商。

新增两条针对本方案的：

13. **单写者不变式**：任何手绕过 Brain 直接改 `.md`，必须被检出（文件哈希 / git 状态核对），不能静默生效。
14. **上游消失演练**：卸载 `backlog` CLI 后，人仍能读懂并手工推进任务；Brain 的降级路径明确。—— 这条是"不锁死"的实测，Veritas 路线**做不了这个演练**。

### 7.2 明确不做

- 不 fork Backlog.md（glue-only；要什么上游提 issue/PR）。
- 不把 OC 的角色哲学 / Memory / prompt 写进任务文件——它只承载 spec。
- 不迁移存量数据，直到 §7.1 验收通过。
- 不动 Hermes 的 `kanban.db`（延续 `runtime-storage-plane.md` §9）。
- 在 ADR 落定前不改 `docs/design/`。

### 7.3 下一步

1. 按 §7.1 跑一次窄 spike：**一个 WorkItem → Backlog.md milestone + 3 张 task（带 dependencies）→ 两只手并发领取 → 一只崩溃 → 另一只 reclaim**。全程 Brain 单写。
2. 通过后立 ADR，显式 supersede ADR-0081 的 authority 结论，同步改 `docs/design/workitem-execution.md` 与 `execution-model.md`。
3. 迁移期把现有 Hermes 路径当旧 backend adapter 保留。

### 7.4 什么情况下我会改口

诚实记账，以下任一成立则本建议需重估：

- spike 中发现 Brain 单写者假设站不住（例如必须允许手直接写文件才能满足延迟要求）；
- Backlog.md 的 `--json` 契约在一次 minor 升级里破坏性变更（说明版本纪律不可信）；
- 核心机无法接受 Node/Bun 运行时；
- MrLesk 停更**且**无人接手——但即便如此，§7.1 第 14 条的演练结果决定了这只是"失去一个 CLI"。

---

## 8. 结论

1. **判据错了会选错。** 初步档按"谁的运行内核最全"选，选出 Veritas；按使命的"谁的边界物最好"选，选出 Backlog.md。使命说得很清楚：运行内核是被稀释的专精，边界上下文才是没被稀释的那一轴。
2. **生态数据与使命判据同向。** Backlog.md 6,436★ / 51 contributor / 今天发版；Veritas 812★ / **2 watcher** / 95% 单人 / 6.5 个月。vibe-kanban 用 27,728★ 配 0 提交，证明这个品类里 star 不预测存活。
3. **初步档高估了 Backlog 路线的代价。** `oc.db` 的 `work_lease` 表与事务实现**已在生产**，只是因 Hermes bridge 持 run 而被刻意保持"建议性"。Hermes 一降级，它自然升格——是**改归属**，不是**造轮子**。
4. **选依赖要选死了你还活着的那个。** Backlog.md 停更你失去一个 CLI，任务还在你 repo 里；Veritas 停更你失去数据库唯一的读取器。
5. **顺带白拿一次收敛**：ADR-0098 已把正文搬进中心 Memory 的 markdown，Backlog.md 也是 markdown——spec 与 context 首次同介质，少一次翻译就是少一份边界熵。
6. **下一步是窄 spike + ADR，不是迁移。**
