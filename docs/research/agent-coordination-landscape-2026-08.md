> ⚠️ **历史调研档 · 非现行真相源。** 本文是 2026-08-11 对「拆卡 + 卡的协调管理」这一层的开源全景扫描，回答一个问题：**有没有可嵌的协调件，让 OC 不必自建。** 结论是**没有**，据此创始人拍板自建。系统当前状态仍以 [`../design/`](../design/) 为准。

# 协调层开源全景（2026-08）：没有可嵌的协调件 → 自建

- **调研日期：** 2026-08-11
- **数据口径：** GitHub REST API 实测（authenticated），提交数按 `since` 全分页计数；**watchers 列取 `subscribers_count`**（`watchers_count` 是 GitHub 的已知坑，它返回 star 数）
- **结论一句话：** **市面上没有"协调件"，只有"要当主语的 orchestrator"。** `oc.db` 已经是那个部件。A2A TaskStore 经源码级核对**不适配**，只白拿它的状态词汇表。

---

## 1. 上一轮搜错了类别

[`agent-neutral-kanban-selection.md`](agent-neutral-kanban-selection.md) 用「kanban」去搜——**那是视图**。协调是另一回事。本轮拆成四类：

| 类 | 问的是 |
|---|---|
| ① agent orchestrator | 谁能并行跑多只手、隔离 worktree、合并 PR |
| ② 确定性调度器 | 谁把调度决策做成代码而不是 LLM |
| ③ 持久化执行引擎 | 谁解决崩溃恢复、重试、定时 |
| ④ 协议实现 | 谁提供现成的 Task 生命周期，OC 不必手写 |

---

## 2. 实测（15 个仓）

| 仓 | ★ | watch | c30d | c90d | 仓龄 | license | 判 |
|---|---:|---:|---:|---:|---|---|---|
| All-Hands-AI/OpenHands | 83,632 | 475 | 218 | 1058 | 2.4y | MIT | 完整平台，非可嵌件 |
| ruvnet/claude-flow | 67,572 | 434 | 164 | 898 | 14m | MIT | 同上 |
| BloopAI/vibe-kanban | 27,735 | 114 | **0** | **0** | 14m | Apache-2.0 | **确认已死** |
| a2aproject/A2A | 25,277 | 236 | 16 | 43 | 17m | Apache-2.0 | 协议本体，见 §5 |
| temporalio/temporal | 22,219 | 119 | 212 | 609 | 6.8y | MIT | 健康，但类别不匹配 |
| humanlayer/humanlayer | 11,228 | 70 | **0** | 1 | 2y | NOASSERTION | 停滞 |
| ComposioHQ/agent-orchestrator | 9,191 | 30 | 454 | 924 | 6m | Apache-2.0 | worktree 并行跑；**634 open issues** |
| smtg-ai/claude-squad | 8,266 | 31 | **1** | 10 | 17m | AGPL-3.0 | 势头掉 + 许可证 |
| inngest/inngest | 5,707 | 17 | 89 | 393 | 5y | NOASSERTION | 健康，类别不匹配 |
| generalaction/emdash | 5,382 | 22 | 149 | 3142 | 12m | Apache-2.0 | **团队最健康**（top4 均摊 874/853/788/469，114 contributors） |
| restatedev/restate | 4,273 | 18 | 74 | 306 | 3.5y | NOASSERTION | 健康，类别不匹配 |
| stravu/crystal | 3,108 | 17 | **0** | **0** | 14m | MIT | **已废弃**（successor Nimbalyst） |
| a2aproject/a2a-python | 2,069 | 28 | 14 | 43 | 15m | Apache-2.0 | 见 §5 |
| dbos-inc/dbos-transact-py | 1,519 | 10 | 28 | 82 | 2y | MIT | 健康，类别不匹配 |
| **sipyourdrink-ltd/bernstein** | 824 | **9** | 698 | 1681 | **5m** | Apache-2.0 | 见 §4 |
| microsoft/conductor | 377 | **1** | 57 | 122 | 6m | MIT | 太早 |
| ryanmac/code-conductor · mraza007/baton · appsoftwareltd/vscode-agent-kanban | ≤111 | ≤2 | 0 | 0 | — | — | 全死 |

---

## 3. 判决 ①：agent orchestrator 类全部不适配

**不是健康度问题，是它们都要拥有整条流水线**（goal → plan → run → verify → merge）。

而 OC 的手是独立的（CC / Codex / Hermes 分布在不同机器），worktree 隔离与 PR 合并**由手自己管**，OC 不做这件事。

采用其中任何一个 = 替换掉 OC 的组织模型 —— **正是选型档 §5.2 杀掉 Routa 的那把尺子**（「产品意见与 OC 重叠」）。

---

## 4. 判决 ②：Bernstein 是**验证**，不是可采用件

`sipyourdrink-ltd/bernstein`（`chernistry/bernstein`）自述：

> Deterministic orchestrator for CLI coding agents…… **No model in the coordination loop**, so parallel runs in per-task git worktrees **replay byte-identically**.

架构：`Goal → LLM Planner → Task Graph → Orchestrator → Agents(parallel) → Janitor(verify) → Git merge`。一次 LLM 调用拆图，**其余全是 Python**。

**它独立收敛到了 OC 的核心论点：协调环里不能有模型。** 这是本轮最有价值的发现——**第三方独立验证了架构方向，你的路子不是孤例。**

但它不能采用：

| | |
|---|---|
| 依赖档案 | 824★ / **9 watchers** / 仓龄 **5 个月** / 90 天 1681 次提交中 1245 次是 `chernistry`，**剔除 renovate+actions 两个 bot 后 = 人类提交的 91%** |
| 判据 | 与 Veritas 同一张面孔，选型档 §3.1「选依赖不是选谁不会死，是选谁死了你还活着」原样适用 |
| 功能重叠 | 它的确定性调度器正是 `oc.db` 已有的那部分 |

---

## 5. 判决 ③：持久化执行引擎，范畴不匹配

Temporal / Inngest / Restate / DBOS 全都健康。但它们解的是 **workflow 函数的确定性重放**，而 OC 的问题是**租约 + 队列**——不是可重放的工作流代码。

依赖面也撞：DBOS 要 Postgres，Restate / Temporal 要 server 进程，而 OC 是 **SQLite-per-home**。

---

## 6. 判决 ④：A2A TaskStore —— 源码级核对后判定**不适配**

> ⚠️ 本节推翻了本轮中途的一个初判。看到 `task_store.py` / `task_manager.py` / `task_updater.py` 这些文件名，容易推断它提供"Task 生命周期管理"。**文件名对，内容不对。**

### 6.1 它到底是什么

`TaskStore` 的**全部**接口（`src/a2a/server/tasks/task_store.py`）：

```python
class TaskStore(ABC):
    async def save(self, task, context) -> None
    async def get(self, task_id, context) -> Task | None
    async def list(self, params, context) -> ListTasksResponse
    async def delete(self, task_id, context) -> None
```

**纯 CRUD 持久化适配器。** 没有 claim、没有 CAS、没有 version、没有 `FOR UPDATE`。

`TaskUpdater` 的 `complete()` / `failed()` / `submit()` / `start_work()` / `cancel()` / `requires_input()` / `requires_auth()` **每个只是调 `update_status(TASK_STATE_X)`**——`grep transition|valid_states|ALLOWED` **零命中，没有状态迁移校验**。对一张已 completed 的卡再调 `complete()`，它不会拒。

`TaskManager` 是把**事件流**物化成 Task 对象（`save_task_event` / `process(event)` / `update_with_message`）——那是**线上协议服务端**的活。

### 6.2 逐条对照

| OC 需要 | A2A TaskStore | OC 现有 |
|---|---|---|
| claim / lease / holder | ❌ | ✅ `work_lease.py` `BEGIN IMMEDIATE` + TTL 45min + holder 身份 |
| 乐观并发 / CAS | ❌ | ✅ `workitem_store.py:180` `expected_revision` |
| 状态迁移校验 | ❌ | ✅ 原生状态机 + run-id 守卫 |
| 崩溃回收 / 心跳 | ❌ | ✅ 租约过期淘汰 + bridge 120s + 7d auto-block |
| DAG / dependencies | ❌ | ✅ Backlog `dependencies[]` |
| append-only 审计 | ❌ | ✅ `record` 表 |

**OC 现有实现在每一根轴上都严格更强。**

### 6.3 采用的代价

基础依赖（非可选）：`protobuf>=5.29.5,<7` · `google-api-core` · `googleapis-common-protos` · `json-rpc` · `httpx` · `pydantic` · `culsans` · `packaging`。

**Task 模型是 protobuf**（`a2a_pb2`）——采用即把 protobuf 对象灌进 OC 内部状态层。`DatabaseTaskStore` 是 SQLAlchemy 的（有 `[sqlite]` extra），引进来就与 `kernel/oc_store.py` 的裸 `sqlite3` 形成**两套 DB 访问层**。

**为一个枚举 + 四个 CRUD 方法，付 protobuf + google-api-core + SQLAlchemy —— 算不过来。**

### 6.4 但白拿它的**词汇表**

A2A 的 8 个状态是标准，OC 的卡本来就要有状态：

```
SUBMITTED · WORKING · COMPLETED · FAILED · CANCELED
INPUT_REQUIRED · REJECTED · AUTH_REQUIRED
```

**对齐命名 = 零成本换未来互操作。抄词汇，不抄库。**

⚠️ **一个必须裁决的分裂**：`domains/execution/pending.py` 自述是 **ACP 形状**（Agent Client Protocol，Zed 那套），与 A2A 不是一回事。若卡状态对齐 A2A、待人项对齐 ACP，系统里会有**两套状态词汇**。**要么现在统一，要么明确写清各管一段——别让它自然长出来。**

### 6.5 A2A 仍然有它的位置

**在真正的线上边界上。** 当 OC 要跟**外部** agent 通信时，SDK 才是对的东西——那才是 CLAUDE.md 协议三角里 A2A 的本意。拿它做**内部**卡状态是范畴错误。

---

## 7. 净结论：协调层的缺口已经关闭

| 需求 | 谁已经有 |
|---|---|
| claim / lease / reclaim | `oc.db` `work_lease`（**生产中**） |
| DAG ready 计算 | Backlog `dependencies[]` + 拓扑判断 |
| 心跳 / 崩溃恢复 / 迟到拒绝 | `bridge.py` 120s + 7d auto-block + run-id 守卫 |
| 审计台账 | `record` append-only |
| worktree 隔离 + PR 合并 | **OC 不做这件事**，手自己管 |
| 拆卡 | 手用 team 上下文拆（ADR-0089），S2 收尾 |

**本轮最大的产出是一个负面结论**：市面上没有可嵌的协调件——所有 orchestrator 都要当主语。

---

## 8. 创始人裁决（2026-08-11）

> **自建。** OC 里自己实现前后端 + 引入 Backlog 作 markdown 承载层，实现**手的平级 task 规划**。

三条落点：

1. **后端** = `backlog_backend`（卡语义）+ `oc.db`（run 语义 + 定序），见 briefs S3/S4
2. **前端** = OC 自己的看板面 —— ⚠️ **这是新范围**，见 §9
3. **手的平级规划** = 已在权限面成立（ADR-0089），剩 S2 收尾（脱 Hermes 私有 API + `plan://contract`）

---

## 9. 前端：不是从零，是**换数据源**

**核实结果（2026-08-11）**：

| | 真相 |
|---|---|
| `hermes-webui` | vendored（`vendor/hermes-webui`，pinned commit）→ `one-creator/hermes-webui:cc`，**读 Hermes 的 kanban.db**。📌 **2026-08-11 创始人更正：不退役**——只是不再用它的 kanban，页面留着；切换后它降为**存量 Hermes 板的视图**，新卡不出现在该页是**预期行为**。原执行文档曾把它写成"随 authority 一起死"，那是我的理解偏差 |
| **OC Cockpit 前端** | **已存在且成规模**：`cockpit/` 下 5 个包，`web/` **105 个源文件**（`BoardView.tsx` · `BoardCardDrawer.tsx` · `CardGraphView.tsx` · `board-scope.ts`）· `panel/` 26 · `contract/` 22 · e2e（`board.spec.ts` / `board-view.spec.ts`）+ 视觉快照 |
| 权威 | [ADR-0083](../adr/0083-board-capability-projection-into-cockpit.md)（看板切能力）+ [`briefs/cockpit-board-surface-spec-and-plan.md`](../briefs/cockpit-board-surface-spec-and-plan.md) |

### 9.1 关键性质：契约层是**生成物 + 带漂移闸**

`cockpit/contract/board.ts` 已经是一份完整的投影契约：

```
BOARD_CARD_STATUS · BOARD_COLUMNS
BoardCardBrief · BoardColumnCard · BoardProjection
CardGraphNode · CardGraph · BoardCardDetail
BOARD_ACTIONS · BoardActionRequest · BoardActionResult
```

而 `cockpit/contract/board-actions.gen.ts` 的头注逐字写着：

> 生成物，**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 **brain 真相源**产出……公网放行的看板**写**动作闭集，由 `persona.py::BOARD_WRITES` 映射而来（`kanban_X` → `board.X`）……改这里不会改变 brain 的行为，只会让下一次 `--check` 报漂。

**这意味着前端的改动量远小于"重建"**：契约是 brain 与 UI 之间的接缝，**换后端 = 保契约、换契约背后的投影实现**——与 S4「保签名换实现」是同一条策略，只是高一层。且 `BOARD_ACTIONS` 从 `persona.py::BOARD_WRITES` 生成，只要 intent 名不变，**生成物一个字节都不用改**。

### 9.2 前端实际要做的四件事

| # | 做什么 |
|---|---|
| 1 | **重指投影**：`app/board_resources.py` + `cockpit_api.py` 从 Hermes kanban → `backlog_backend` + `oc.db`。`cockpit/contract/board.ts` **不动** |
| 2 | **扩契约（新增，非重写）**：`BoardCardDetail` 加 `FINDING`（`audience: human`）· `BoardCardBrief` 加 lease holder + 过期倒计时（Backlog 没有 lease 概念，这是 OC 独有的） |
| 3 | **跨项目统一视图**：Backlog 是 per-project 的，50 个项目的合并视图只能 OC 自己做 |
| 4 | **回归网**：e2e（`board.spec.ts` / `board-view.spec.ts`）+ 视觉快照就是现成的回归网，换数据源后必须全绿 |

### 9.3 明确不做

- **不重建通用看板 UI。** 已有的 `BoardView` / `CardGraphView` / `BoardCardDrawer` 保留。
- **不放开 `BOARD_ACTIONS` 闭集**（ADR-0083 §3 逐条判过：`claim` 不放行——认领是执行手的动作，人去 claim 会与 dispatcher 抢同一个 run）。
- **不嵌 `backlog browser`**：它 per-project、无认证、可写（会开一条不经 Brain 的写路径）。但**过渡期它可以顶单项目深看**，OC 前端不必第一版就全功能。
