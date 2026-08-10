> ⚠️ **历史调研档(初步)· 非现行真相源。** 本文记录 2026-08-10 的问题背景、源码证据、开源候选与架构建议，尚未形成迁移决策。系统当前状态仍以 [`../design/`](../design/) 为准，尤其是 [`workitem-execution.md`](../design/workitem-execution.md) 与 [`execution-model.md`](../design/execution-model.md)；当前已接受的 Task/DAG/Run authority 仍是 Hermes Kanban（[ADR-0081](../adr/0081-workitem-business-context-hermes-single-task-authority.md)）。任何替换都必须另立 ADR，不能把本文直接当实施规范。

# 平级自主 Agent 与中立 Kanban：背景、现状审计及开源候选初步调研

- **调研日期：** 2026-08-10
- **调研对象：** OC `master`、OC 钉住的 Hermes Agent `3c231eb3979ab9c57d5cd6d02f1d577a3b718b43`、候选项目公开仓库与源码快照
- **核心问题：** Hermes、Claude Code（CC）、Codex、Runner 是否已经能作为平级自主 Agent，经 Brain MCP 使用同一套 Kanban，独立完成拆卡、领取、委派、汇总与重新规划；如果没有，是否存在比继续绑定 Hermes Kanban 更合适、真正可自托管的开源内核。

---

## 1. 最初背景与目标

OC 目前通过 Brain MCP 复用 Hermes Kanban，也复用了 Hermes Kanban 的 SQLite 数据与 Task/DAG/Run 生命周期。选择复用 Hermes 的出发点是正确而务实的：

1. 不重复实现拆卡、依赖图、派发、run-id、心跳、失败恢复和 WebUI；
2. 继续获得 Hermes 上游演进带来的能力，而不是在 OC 内形成一套长期分叉的任务内核；
3. 让 Brain MCP 保持薄 glue，而不是逐渐长成新的 agent orchestration framework。

但 OC 真正想要的组织模型不是“Hermes 是脑，其他执行器是它的 worker”，而是：

- Hermes、CC、Codex、Runner 都是平级、可自主决策的“手”；
- 所有手都只经 Brain MCP 使用同一组稳定的工作意图；
- 每只手都能在权限范围内独立拆卡、原子领取、委派、汇总、失败恢复和重新规划；
- Kanban/Task 数据由中立基础设施持有，不因为采用哪个 LLM 或执行器而改变；
- Hermes 的特殊价值收敛为**常驻 LLM 与事件入口**：长期在线，主动或被动接入外部信息，触发 OC 工作；它不再天然拥有任务数据库和调度权。

由此产生了最初的三条探索路径：

1. **Hermes 外壳路线：** 不改 Hermes 上游，只在它外面加一层很薄的适配器，把其 Kanban 单独启动；
2. **自有数据库路线：** OC 持有自己的中立 Task DB，再把 Hermes 能力适配进来；
3. **开源替代路线：** 直接采用一个更中立、可控的 GitHub 开源项目，让 Hermes 退回平级常驻手。

这份档案回答的不是“有没有一个好看的开源看板”，而是“有没有一个可成为多 Agent 协作真相源的开源工作内核”。

---

## 2. 先定义“平级”：同一 API 不等于同等权力

平级不是所有 Agent 都能看到同一个 MCP server，也不是都能 CRUD 卡片。至少要同时满足下列语义：

| 能力 | 平级所要求的真实语义 |
|---|---|
| 拆卡 | 任一获授权 Agent 可产生并提交子卡图；相同 schema、依赖校验、循环检测与审计溯源 |
| 领取 | 通过原子 compare-and-set/lease 竞争 ready 卡；不能先读后写，也不能由某个特权 Agent 代持 run |
| 委派 | 当前协调者可把工作交给另一个身份，接受方能显式接收/拒绝；委派不等于后台写死的 profile routing |
| 汇总 | 父卡/WorkItem 能依据子图终态与 artifacts 汇总；失败、部分完成和重试不会丢上下文 |
| 重规划 | 获授权协调者能增补、替换或作废计划，并以 revision/lease 防止并发覆盖；不只是追加评论 |
| 运行安全 | attempt/run ID、心跳、超时、stale reclaim、幂等完成、取消与重启恢复均有明确契约 |
| 身份与审计 | 每次写入都知道 actor、principal、planner、executor 和 attempt，权限对各执行器采用相同判据 |

因此需要把三件事分开：

1. **规划推理**：LLM 如何把目标拆成 2–6 个具体任务、如何选择角色；
2. **工作内核**：如何原子保存 DAG、领取、运行、重试、汇总和恢复；
3. **看板界面**：人如何查看和调整卡片。

规划推理可以由每只手自己的模型完成；共享 Kanban 不需要替所有 Agent 统一思考。真正不值得 OC 重造的，主要是第二层的并发与生命周期正确性，而不是那一段拆卡 prompt。

---

## 3. OC `master` 现状：只做到“部分发起权平级”

### 3.1 当前权威边界

[ADR-0081](../adr/0081-workitem-business-context-hermes-single-task-authority.md) 已接受的现行架构明确规定：

- 本地 Task、DAG、Run 的唯一 authority 是 Hermes Kanban；
- Brain Task Store、第二套 Task schema 与相关 MCP 已删除；
- Brain MCP 是边界、意图与适配层，不是独立任务内核；
- CC、Codex 等外部手通过 bridge 处理由 Hermes Card 承载的工作。

历史上的 [ADR-0077](../adr/0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md) 曾提出 Brain-owned peer Task Plane，并把 Hermes Kanban 降为可选 backend；它后来被 ADR-0081 的“删除重复 authority、回归 Hermes 单内核”结论取代。现在重新追求中立 Kanban，实质上是在新的开源候选和更明确的平级语义下重开这个架构问题，而不是延续一项尚未完成的现行设计。

### 3.2 五项能力逐项审计

| 能力 | CC / Codex 等 Brain MCP 手 | Runner | Hermes | 是否已平级 |
|---|---|---|---|---|
| 拆卡 | `team_commit` 已进入 `HAND_SURFACE`；手可提交自己生成的 subtasks/DAG | 理论上可调用同一面，但当前 runner 是卡执行循环，不承担规划 | 有原生 auxiliary decomposer，也可写同一图 | **部分**：提交契约开放，规划实现与运行纪律不同 |
| 领取 | `work_next` 只返回**已经被 bridge 认领**的 running 卡；源码明确写“你不认领” | 同样消费 `work_next.awaiting`，不是原子竞争 ready 卡 | dispatcher/native `claim_task` 持有真实 run | **否** |
| 委派 | 规划阶段可在 `team_commit` 指定 assignee；执行中的 spawned hand 被 `work.md` 明确禁止自建/自拆，只能 `work_report` 建议 | 只消费匹配 executor 的卡 | orchestrator/dispatcher 负责真实路由与派发 | **否** |
| 汇总 | `work_signal(done, result, summary)` 能写回交接摘要，但 bridge 再做原生 complete | 同左；runner 负责传 signal | root Card、原生 completion 与 DAG promotion 负责收口 | **部分**：手能报告，最终状态机不由手持有 |
| 重规划 | 可再次 `team_commit` 追加图，也可 `kanban_cancel/comment`；不能 claim、reassign、priority 或任意改依赖边 | 没有独立重规划循环 | orchestrator 可看整板并使用原生控制面 | **否** |

结论：**当前系统不是四个平级自主 Agent 共享 Kanban，而是“可插拔规划者 + Hermes 单一执行内核 + 外部 hand/runner 执行通道”。**

这不是接口命名问题，而是结构事实：

- [`brain-mcp/app/work_api.py`](../../brain-mcp/app/work_api.py) 的 `work_next` 注释明确说明卡已由 bridge claim，外部手“不认领”；
- [`brain-mcp/kernel/boundary/persona.py`](../../brain-mcp/kernel/boundary/persona.py) 明确把 `kanban_claim`、`kanban_complete`、`kanban_block`、`reassign`、`priority` 排除在手面之外；
- [`brain-mcp/app/dispatch.py`](../../brain-mcp/app/dispatch.py) 允许任何手请求 `team_commit`，但 Brain MCP 仍是 board 单写者；
- [`team/core/commands/work.md`](../../team/core/commands/work.md) 规定 spawned hand 在执行中不能自建卡、自拆卡，只能上报建议，以防递归图爆炸；
- [`team/materialize/client/runner/oc_runner.py`](../../team/materialize/client/runner/oc_runner.py) 当前只有 `hermes-acp` 是 supported driver，`claude-code-acp` 和 `codex-acp` 仍标为 future，且默认 `enabled: false`；
- [ADR-0094](../adr/0094-runner-acp-first-kanban-glue.md) 也把 Runner 定义为消费 Hermes Kanban 的 pull runner，而非另一位任务 authority。

### 3.3 已经做对、应保留的部分

现状并非全部推倒重来。以下设计已经接近目标，可迁移到任何后端：

- `team_commit` 把**谁规划**与**谁写图**分开；
- `planner_ref` 已能记录拆卡来源；
- Hermes 的 `decompose_triage_task(...)` 是不含 LLM 的原子写图原语；
- Brain MCP 已承担 principal、project scope、能力面、审计、反腐与意图命名；
- `work_signal` 的 result/summary、run-id 守卫与冷恢复语义值得保留；
- Runner 已经按 `work_next → work_context → execute → work_signal` 形成可替换 driver 的雏形。

[ADR-0089](../adr/0089-pluggable-planner-fifth-axis-hand-surface-team-commit.md) 的核心发现仍然成立：规划者可以平级，状态写入仍应单点定序。目标不应是多个 Agent 直接并发写同一 SQLite，而应是**存算分离、统一服务写入、对称的能力与租约语义**。

---

## 4. Hermes Kanban 到底有多大，薄壳能摘到什么程度

本次按 OC 当前钉住的 Hermes Agent commit `3c231eb3979ab9c57d5cd6d02f1d577a3b718b43` 统计专用文件：

| 文件 | 行数 | 主要职责 |
|---|---:|---|
| `hermes_cli/kanban_db.py` | 7,648 | schema、事务、DAG、claim、run、状态迁移、事件、上下文、附件等核心 |
| `hermes_cli/kanban.py` | 2,830 | CLI 与操作编排 |
| `tools/kanban_tools.py` | 1,431 | Agent tool surface、worker/orchestrator 模式与 run 透传 |
| `hermes_cli/kanban_diagnostics.py` | 1,107 | 诊断与修复辅助 |
| `hermes_cli/kanban_decompose.py` | 477 | 拆卡 prompt、roster、LLM 调用、响应归一化与写图 |
| `hermes_cli/kanban_specify.py` | 271 | 单卡规格化 |
| `hermes_cli/kanban_swarm.py` | 279 | swarm 辅助 |
| **专用 Python 合计** | **14,043** | 不含测试、WebUI 和 gateway 集成 |

此外，`gateway/run.py` 本身约 19,935 行，其中有大量 dispatcher、worker launch 和 Kanban watcher 集成；不能把整文件都算作 Kanban，但它说明运行时并非只靠一张数据库表。对应源码可从 [Hermes `kanban_db.py`](https://github.com/NousResearch/hermes-agent/blob/3c231eb3979ab9c57d5cd6d02f1d577a3b718b43/hermes_cli/kanban_db.py)、[`kanban_decompose.py`](https://github.com/NousResearch/hermes-agent/blob/3c231eb3979ab9c57d5cd6d02f1d577a3b718b43/hermes_cli/kanban_decompose.py)、[`kanban_tools.py`](https://github.com/NousResearch/hermes-agent/blob/3c231eb3979ab9c57d5cd6d02f1d577a3b718b43/tools/kanban_tools.py) 和 [`gateway/run.py`](https://github.com/NousResearch/hermes-agent/blob/3c231eb3979ab9c57d5cd6d02f1d577a3b718b43/gateway/run.py) 复核。

这里最重要的成本判断是：

- **“拆卡思考”本身没有想象中巨大。** Hermes 的专用 decomposer 是 477 行，核心是一个明确 prompt、profile roster、JSON 解析、assignee fallback 和输入清洗；
- **真正大的轮子是任务运行内核。** 原子写图、循环检测、依赖推进、claim、attempt/run、心跳、完成守卫、阻塞恢复、事件与 worker context 主要集中在 7,648 行 DB 内核及 gateway/工具集成中；
- 因此完全自建一套可靠内核代价不小，但“为了复用拆卡 prompt 而永久把 Hermes 设为系统 owner”也不是合理交换。

### 4.1 能否完全不改 Hermes，只在上面加薄壳

**技术上可以，架构上只能作为过渡。**

可行的薄壳形态是：把 Hermes Kanban 当一个现成服务启动，Brain MCP 作为唯一公开入口，把 `team_commit/work_*` 映射到它的 Python/API 原语。OC 已经大体这么做，而且 Hermes 的 LLM planning 与 `decompose_triage_task` 写图原语也已分离。

但薄壳无法改变下面的事实：

- 数据库、schema、状态枚举与迁移仍由 Hermes 定义；
- dispatcher、真实 claim、root wake-up 和 worker lifecycle 仍由 Hermes 拥有；
- 外部手仍是 bridge 后面的执行者，不是直接参与同一领取协议的 peer；
- 上游一旦调整私有 Python API、DB schema 或 gateway 生命周期，壳仍需跟随适配。

所以“原样 Hermes + 薄壳”适合**短期少改代码、验证业务流**，但它实现的是“Hermes 内核服务化”，不是“中立 Kanban + Hermes 平级化”。如果终态明确要求 DB 和任务 authority 脱离 Hermes，就不应把该过渡状态误认为终态。

---

## 5. 开源候选：先按“Agent 工作内核”筛，不按 UI 筛

商业公司提供托管版并不等于项目不是开源。初筛采用更严格的三项判据：

1. 仓库有 OSI 常见许可证，能够自行 fork、构建和长期自托管；
2. 关键执行语义不被付费版挡住；
3. API/MCP、数据模型和升级边界足以由 Brain 做反腐适配。

### 5.1 候选总览

| 候选 | 许可证/形态 | Agent/DAG/运行语义 | 可控性 | 初步判断 |
|---|---|---|---|---|
| [Veritas Kanban](https://github.com/BradGroux/veritas-kanban) | MIT，自托管 | MCP/REST、依赖图、agent registry、heartbeat、attempt、admission lease、恢复与 supervisor | 强，但项目年轻且控制面较大 | **首选 Agent-native spike** |
| [Backlog.md](https://github.com/MrLesk/Backlog.md) | MIT，repo-native | MCP/CLI、父子任务、依赖、验收、milestone、TUI/Web Kanban；无完整 run lease | 极强，Markdown 可读可迁 | **首选可控 fallback** |
| [Routa](https://github.com/phodal/routa) | MIT，自托管 | workspace/session/task/trace/review，MCP/ACP/A2A/REST/SSE，多 Agent lane | 强，但产品意见与 OC 重叠大 | 值得借鉴，暂不首选内核 |
| [Kan](https://github.com/kanbn/kan) | AGPL-3.0，自托管 | 官方 MCP、卡片/评论/checklist/成员/活动；运行语义偏弱 | 中等 | 好看板，不是现成 Agent scheduler |
| [Plane CE](https://github.com/makeplane/plane) | AGPL-3.0 Community Edition，open-core 产品 | 成熟项目管理/API，Agent/MCP 能力在演进 | 部署和产品边界较重 | 可用，但对 OC 过重 |
| [WeKan](https://github.com/wekan/wekan) / [Taiga](https://github.com/taigaio) | 真开源、自托管 | 成熟人类项目管理，缺 agent attempt/lease/recovery | 强 | 需要较厚运行层，不优先 |
| [Kanboard](https://github.com/kanboard/kanboard) | MIT | 传统 Kanban/API | 强，但官方处于 maintenance mode | 不作为新内核起点 |
| [PLANKA](https://github.com/plankanban/planka) | Fair Use + Pro/Enterprise | 现代 Kanban | 源码可见但非本次严格开源口径 | 排除 |
| [Vibe Kanban](https://github.com/BloopAI/vibe-kanban) | Apache-2.0 | coding-agent workspace/执行器 | 项目已公告 sunsetting | 不作为长期依赖 |

这张表的核心不是“谁功能最多”，而是谁已经替 OC 承担最难重造的那部分生命周期正确性。

---

## 6. 首选候选 A：Veritas Kanban

本次源码快照：`da78f22fd6c58783ee1c2e3f0f041d1b0edaefee`（仓库记录为 v6.1.0 发布证据）。它不是只有宣传页的看板；源码和类型层已经出现 OC 所需的一批运行原语：

- 任务依赖图与 cycle detection；
- 多 attempt 与 attempt-bound 完成；
- agent registry、capability 与 heartbeat；
- admission reservation、lease、heartbeat、idempotency key、expired/released reclaim；
- supervisor、restart recovery、dead-letter/失败治理；
- REST、CLI 与约 42 个 MCP tools；
- Codex、Claude Code、ACP stdio、Hermes 等 provider adapter；
- Markdown task 与 SQLite runtime/desktop 迁移路径。

关键证据入口：

- [功能清单](https://github.com/BradGroux/veritas-kanban/blob/main/docs/FEATURES.md)
- [admission/lease 类型](https://github.com/BradGroux/veritas-kanban/blob/main/shared/src/types/admission-control.types.ts)
- [run supervisor](https://github.com/BradGroux/veritas-kanban/blob/main/server/src/services/run-supervisor-service.ts)
- [task routes 与 attempt 守卫](https://github.com/BradGroux/veritas-kanban/blob/main/server/src/routes/tasks.ts)
- [Agent provider 边界](https://github.com/BradGroux/veritas-kanban/blob/main/docs/AGENT-PROVIDERS.md)

### 6.1 为什么它最接近 OC 的终态

Veritas 已经把“卡片管理”和“Agent run 控制”放在同一套显式契约里。与在 Kan/Plane 之上自行补 claim、lease、attempt 和恢复相比，Brain 只需要做稳定意图适配与 OC 权限治理，少造的正是最危险的并发状态机。

推荐拓扑不是让每只手直连 Veritas 的全部 MCP，而是：

```text
Hermes resident ─┐
Claude Code ─────┤
Codex ───────────┼── Brain MCP stable intents ── Veritas adapter ── Veritas Task/Run store
Runner ──────────┘        identity / policy / audit       │
                                                         └── board UI / events
```

Brain 继续拥有 OC 语义与安全边界，Veritas 只拥有通用 Task/DAG/Attempt/Lease 事实。这样以后替换 Veritas，不要求所有手同时换工具和 prompt。

### 6.2 不能忽略的风险

- 项目较年轻、变化快、维护者集中，升级契约必须通过 pin + contract tests 管住；
- 功能面很大，不能把其全部 provider orchestration、workflow 和治理机制都引入 OC；
- 官方文档中的 Hermes cutover 模式仍把 Hermes Gateway 描述为 active execution control plane；OC 不应照搬该拓扑，只取中立 Task/Run authority；
- 当前 Hermes provider 是 one-shot process，官方明确写明 session resume 未实现。OC 的常驻 Hermes 应继续作为外部 resident agent/Gateway 接入，而不是被 Veritas 降成一次性 CLI provider；
- 它的 task Markdown 与 SQLite runtime/desktop 数据边界正在演进，需要先确认实际部署时唯一 authority、备份和迁移方式；
- “支持多个 provider”不自动等于“外部自主 Agent 可直接竞争同一 lease”。必须用 spike 证明 external claim/adopt/complete 路径，不接受只验证内建 launcher。

因此建议：**不 fork、不改上游，先固定版本在 Brain 后面做 2–3 天契约 spike。** 若必须修改其核心状态机才能让外部 Agent 平级，则优势会快速缩水。

---

## 7. 首选候选 B：Backlog.md + 极薄 OC runtime

本次源码快照：`32d7948b3e80b0fcd3015612ec53f44399816cac`。Backlog.md 的定位更克制：每张任务是项目仓库里的 Markdown 文件，原生提供依赖、父子任务、验收条件、milestone、CLI、MCP、终端/Web Kanban，并明确支持 Claude Code 与 Codex。

它的优势是：

- MIT，数据是人类可读的 Markdown，fork 和迁移成本低；
- 任务、计划、验收、最终摘要都能与代码一起 review、diff 和备份；
- Brain adapter 可以很薄，失败时人仍可直接阅读和修复任务文件；
- 它不试图成为完整 Agent OS，不会与 OC/Hermes 的常驻服务、记忆、事件入口争夺产品边界。

但它没有可直接证明的中心化 attempt/claim lease/heartbeat/stale reclaim 内核。其 MCP 是本地 stdio，多个客户端各自操作 Markdown 时，不能把“文件最后写成功”当成可靠的并发认领。

若选择它，建议明确拆成两类真相：

| 真相 | authority |
|---|---|
| Task spec、依赖、验收、计划、最终摘要 | Backlog.md / Git Markdown |
| claim lease、attempt、heartbeat、idempotency、短期运行事件 | OC 自有小型 `oc-runtime.sqlite`，只由 Brain MCP 写 |

这仍需自建一个小运行层，但范围被严格限制为瞬时控制事实，不再重造项目管理、看板和任务文档。它是**长期可控性最高**的路线，也是 Veritas 过重或外部 Agent lease 不成立时最好的 fallback。

---

## 8. 其他候选为何暂不优先

### Routa

Routa 是真正面向多 Agent 软件交付的 MIT 项目，统一 workspace、session、task、trace、codebase、worktree 与 review，并同时提供 MCP、ACP、A2A、REST、SSE。它的板不是纯 UI，每个 lane 还带 specialist prompt 与 evidence contract。

问题也正在这里：ROUTA/CRAFTER/GATE、lane policy、review gate 和 worktree orchestration 已接近一套完整 OC。采用它更像替换一部分 OC 组织模型，而不是换 Kanban 后端。现阶段更适合借鉴其 API contract、lane recovery 和 evidence gate，而不是作为最薄的任务内核。

### Kan / Plane / WeKan / Taiga / Kanboard

这些项目可以提供成熟人类看板、权限、评论、活动与 API，有些也已有官方 MCP。但它们普遍不提供 OC 真正缺的 attempt-bound claim、lease heartbeat、stale reclaim、幂等完成和 Agent run recovery。选它们不会消灭自研，只会把自研位置从“看板”移动到“隐藏的调度内核”。

其中 Plane CE 的 AGPL 社区版确实是开源项目，不能因为有商业产品就误判为闭源；只是其部署体量与 open-core 产品边界对 OC 当前需求偏重。PLANKA 当前则明确采用 Fair Use 与 Pro/Enterprise license，属于 source-available，不纳入严格开源候选。

---

## 9. 架构建议

### 9.1 建议终态

建议接受用户提出的方向：**让 Hermes 从 Task authority 退回一只具有常驻特性的平级手，让 Kanban 成为中立基础设施。**

各层职责应固定为：

| 层 | 只负责什么 | 不负责什么 |
|---|---|---|
| Hermes | 常驻 LLM、cron/webhook/channel/external event 接入、主动触发、可参与规划与执行 | 不天然拥有全部 Task DB、claim 和调度特权 |
| CC / Codex | 交互式规划、执行、审查，可在授权范围内领取/委派/重规划 | 不直写后端 DB，不依赖后端私有工具名 |
| Runner | 常驻 pull/execute host，driver 可插拔；身份和能力与其他手同构 | 不把某个 engine 写死为任务 authority |
| Brain MCP | 身份、scope、policy、审计、幂等、稳定意图与后端反腐层 | 不重新实现第二套通用 Kanban UI/任务管理产品 |
| Kanban backend | Card/DAG/Attempt/Lease/Event 的一致性与持久化 | 不拥有 OC 角色哲学、Memory、LLM prompt 与外部事件入口 |

Brain 对所有手公开的长期契约可收敛为：

- `work_plan`：创建/替换一张带 revision 的子图；
- `work_claim`：原子领取并返回 attempt/lease；
- `work_heartbeat`：续租；
- `work_delegate`：变更下一责任主体，保留交接与审计；
- `work_complete` / `work_block`：attempt-bound 终态写入；
- `work_replan`：在 expected revision 下修改未来图；
- `work_context` / `work_changes`：获得授权上下文与增量事件。

这些是 OC 语义，不应直接等同于某个后端的 42 个 MCP tool。后端适配器负责映射，contract tests 负责防止升级漂移。

### 9.2 推荐顺序

1. **先做 Veritas 契约 spike**：因为它最可能直接复用完整运行内核，最符合“不重复造轮子”；
2. **保留 Backlog.md + 小 runtime 作为明确 fallback**：因为它最可控、数据最可迁，并把自研范围压到最小；
3. spike 前不 fork Veritas、不迁生产数据、不改 Hermes；
4. spike 通过后另立 ADR，显式 supersede ADR-0081 的 authority 结论，并同步改 `docs/design/`；
5. 迁移期可继续用当前 Hermes 薄壳，但只把它视为旧 backend adapter。

这条路径比“立即完全自建”小，也比“永久把 Hermes 套壳后假装中立”诚实。

---

## 10. 必须通过的 spike 验收

候选后端只有同时通过以下场景，才算实现了平级，而不是展示了四个不同名字：

1. Hermes、CC、Codex、Runner 注册为四个不同 principal/agent identity；
2. 任一身份可在授权 scope 内创建一个 parent + 3 children 的 DAG，依赖与 cycle validation 正确；
3. 两只手同时领取同一卡，只能有一个获得 attempt lease；
4. 领取者崩溃、心跳过期后，另一只手能 reclaim；旧 attempt 的迟到 complete 必须被拒绝；
5. CC 拆卡后可委派给 Codex，Codex 完成后 Hermes 能读到交接并汇总；反向路径同样成立；
6. 执行中发现计划错误，当前协调者能在 expected revision 下增补/作废/改依赖；并发 replan 有明确冲突；
7. Hermes 作为常驻 Gateway 接收外部事件后，只通过 Brain 创建工作，不绕过 Brain 直写后端；
8. Runner 不依赖 Hermes bridge 预先持有 run，而是使用与其他手相同的 claim/heartbeat/complete 契约；
9. 重复 webhook、MCP retry、进程重启不会创建重复卡或重复完成；
10. 备份、恢复、版本升级、后端不可用与降级行为都有演练结果；
11. 所有手只看见 Brain MCP 稳定意图，不需要知道 Veritas/Backlog/Hermes 的私有 schema；
12. 不修改候选核心源码即可完成上述闭环。若必须打核心 patch，要重新估算长期 fork 成本。

### 决策闸

- **Veritas 无核心 patch 通过全部关键场景** → 采用 Veritas 作为中立 Task/Run backend；
- **卡/DAG 成立，但外部手不能平级 claim/recover** → 不把“内建 provider launcher”包装成平级；评估是否接受其 control plane，或转 Backlog 路线；
- **Veritas 体量/升级漂移超过收益** → 采用 Backlog.md + 严格限域的 runtime SQLite；
- **两者都不通过** → 再讨论自建内核，届时已有完整验收集，不会凭抽象想象造轮子。

---

## 11. 初步结论

1. **现在没有达成 Hermes、CC、Codex、Runner 的完整平级。** OC 已打平规划发起权和部分报告/验收能力，但 claim、真实生命周期、执行中委派与图修改仍以 Hermes dispatcher/bridge 为中心；Runner 也尚未成为 engine-neutral autonomous peer。
2. **Hermes 的拆卡算法不是最昂贵部分。** 专用 decomposer 约 477 行；真正昂贵的是约万行级的 DB、DAG、attempt、claim、恢复、工具与 gateway 集成。应复用运行内核，但不必为了复用一个 prompt 永久接受 Hermes 特权。
3. **Hermes 外加薄壳可行，但只能得到“Hermes Kanban 服务化”。** 它是低成本过渡方案，不是 DB 与 authority 真正中立的终态。
4. **GitHub 上存在更符合目标的真开源候选。** Veritas Kanban 是最值得先验证的 Agent-native 内核；Backlog.md 是最可控、可迁移的基础，代价是补一个很小且边界明确的 runtime store。
5. **建议让 Hermes 退回“常驻触发手”。** 这是其不可替代的价值；Task authority 则应放到独立中立后端，经 Brain MCP 对所有手提供对称契约。
6. **下一步不是迁移，而是 spike。** 用本档第 10 节验收把“平级”变成可执行证据，再用 ADR 决定是否替换 ADR-0081。

---

## 12. 调研边界与待查问题

这是初步架构调研，不是生产选型报告。尚需通过 spike 或进一步源码审计回答：

- Veritas external/unmanaged agent 是否能原生 acquire 同一 admission lease，还是必须由内建 launcher 创建 attempt；
- Veritas 的 Markdown 与 SQLite 在 server/desktop 各模式下究竟谁是唯一写 authority，哪种模式最适合核心机；
- Hermes resident Gateway 如何保持长会话，同时把 task lifecycle 完全交给外部后端；
- CC/Codex ACP 在目标部署环境何时可用，Runner driver 应以 ACP、A2A 还是 Brain work protocol 为边界；
- 单核心机 SQLite 是否足够，还是未来存在真正多节点 writer；在没有该需求前不提前引入分布式共识；
- MIT/AGPL 许可证对 OC 的分发、自托管与可能的网络服务形态分别有什么合规要求；正式采用前需要单独做 license review。

本文保留这些未知项，避免把“项目 README 宣称支持”写成“OC 场景已经验证”。
