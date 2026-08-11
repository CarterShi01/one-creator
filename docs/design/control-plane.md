---
doc: design
title: "控制面 — Brain MCP 能力面 · WorkItem 业务入口 · Hermes 执行单写者"
status: current
summary: "Brain MCP 按 principal×role 暴露三种能力面（48/107/59 个工具，且 hand ⊂ cockpit ⊃ panel 三面嵌套，真相源 kernel/boundary/persona.py）；能力面之外另有一层按 owner 过滤的数据面；WorkItem/Context/Records 归业务控制面，Hermes Card/DAG/Run 是本地执行唯一 authority；规划（team_commit）自 ADR 0089 起不再座舱独占，中心 Memory 六件与 approval_prepare 自 ADR 0098/0099 起进手面"
adrs: ["0112", "0111", "0100", "0099", "0098", "0011", "0008", "0009", "0034", "0041", "0079", "0080", "0081", "0083", "0088", "0089", "0090", "0091"]
last_reconciled: "2026-08-08"
---

# 控制面

Brain MCP 是协议、校验、路由与投影入口，不拥有本地 Task runtime，也不做规划。

## 1. Authority 边界

| authority | 拥有 | 不拥有 |
|---|---|---|
| WorkItem Store | 业务状态、执行约束、Context/Artifact/root Card refs | 成员 Card、DAG、Run |
| Hermes Kanban | Card 状态、`task_links`、`task_runs`、events/comments/attachments | 业务整体验收 |
| Team | Role/Profile 与能力绑定 | 工作状态 |
| Infra | Machine、Hand、Component 与恢复声明 | Card/Run 或 WorkItem 工作状态 |
| Records | metadata-only 结果/证据索引 | 正文与执行状态机 |

## 2. 三个运行面

`kernel/boundary/surface.py::surface_for(principal, role)` 是工具集合真相源：

| 实例 | role / 端口 | 常量 | 工具数 | 能力 |
|---|---|---|---|---|
| `brain-mcp` | worker / `:8930` | `HAND_SURFACE` | **48** | 窄执行 `work_*` 八件、`learn_deposit`、`recall_*` 三件、只读团队四件、WorkItem intake 六件、**规划 `team_commit`（ADR 0089）**、**作废/留痕 `kanban_cancel`·`kanban_comment`·`kanban_unblock` + 验收/整图作废 `workitem_accept`·`workitem_abandon`（创建/撤销对称）**、**中心 Memory 六件 `memory_*`（ADR 0098）**、**`approval_prepare`（ADR 0099）**、`architecture_*` 三件、Project Intent 只读四件（ADR 0109）、**议事 `team_discuss` + 咨询 `profile_ask`（ADR 0111：同步、不建卡，是 `/ask` 视角维的召集档）**、`/brain` 临时问脑 `agent_run_*` 七件；无整板写权、无整板视野 |
| `brain-mcp-orchestrator` | cockpit / `:8932` | `COCKPIT_SURFACE` | **107** | **手面 ∪ Panel 面 ∪ 座舱专属**（另两面都是它的真子集）：WorkItem 全套、声明写、`context_read`、`record_list`、cron 写六件、`squad_get/set`、账号管理 `user_invite`/`user_list`/`user_status`/`user_revoke_sessions` |

> ⚠️ **三个计数于 2026-08-11 重新按 `persona.py` 数过**（原值 39/94/56 已陈，漂移早于本次改动）。
> 同次去掉了 `kanban_claim`·`kanban_sweep` 这两个例子 —— 它们与 `kanban_priority` 一起
> **已随 Hermes kanban 退役**（ADR 0112），不再是"座舱专属"，是不存在。
| `brain-mcp-cockpit-bot` | cockpit-bot / `:8933` | `PANEL_SURFACE` | **56** | 公网 Panel 进程能调到的全集：声明写四件（area/goal/project/team `_upsert`）、`record_append`、WorkItem create/get/list/accept、Board 九件（7 写 + `kanban_card`/`kanban_subgraph`）、`memory_write`、team draft 五件、`notebook_capture`、**笔记读 `recall_notebook`(ADR 0090)**、cron 只读五件、会话五件、`agent_run_*` 七件、登录与自助准入 `user_*`/`hand_*` |

**三面是嵌套的**:`HAND_SURFACE ⊂ COCKPIT_SURFACE`、`PANEL_SURFACE ⊂ COCKPIT_SURFACE`
（实测均为真子集）。`:8932` 是全集,另两个各是它按受众收窄的一份。

`hand_*` 是**用户给自己机器签发准入 token** —— 明文只在签发返回值里出现一次,之后不可复现;
它给的是"已有身份的一把新钥匙",不扩权。`user_invite`/`user_list`/`user_status`/`user_revoke_sessions`
这类开户与管理动作**不进公网 Panel 面**。

> **`PANEL_SURFACE` 回答的是"一个被攻陷的公网 panel 进程最多能调到什么"** = panel 的**爆炸半径**。
> 座舱侧不跑模型，所以它下面没有第二层更窄的模型工具面。
> `context_read` **不在**这个面上（只在 `:8932`）——Panel 运行时不读正文。

未授权 principal 请求 cockpit 会降为 worker；请求 cockpit-bot 会得到空面。浏览器不持 MCP 凭据，
Panel 先按 principal 裁剪 snapshot，Brain 再做最终 authority 校验。

三个数字的真相源是 `brain-mcp/kernel/boundary/persona.py`，不是本表：cockpit 侧的闭集由它生成，构建期比对
（`cockpit/contract/brain-surface.gen.ts`·`board-actions.gen.ts`·`mutation-approvals.gen.ts` 都是 `.gen`，
手改即漂）。核数字的一行:

```bash
cd brain-mcp && python3 -c "import _paths, persona; print(len(persona.HAND_SURFACE), len(persona.COCKPIT_SURFACE), len(persona.PANEL_SURFACE))"
```

## 3. 执行写路径

- 结构写：Hermes decomposition / Workflow template 只写原生 Card + `task_links`。
- 手执行：`work_next/context/signal/alive/report`，bridge 透传 run id 到原生完成/阻塞。
  `work_next` 按 owner 过滤**派发**——别人的卡既不进 awaiting 也不进 leased，在那只手的 API 面上
  根本不存在；抢单因此靠"不下发"消除，不靠锁。租约降为同一用户多机防重复，异常时**一张不派**
  （方向与单用户时期相反，见 [`tenancy.md`](tenancy.md) §5，勿当 bug 修回去）。
- 人操作：Cockpit Card 抽屉放行 **7 件写动作** —— comment / complete / block / cancel /
  unblock / reassign / priority；complete 与 block 必带 `expected_run_id`，`stale:true` 禁止自动重试。
  闭集由 `persona.py::BOARD_WRITES` 生成到 cockpit 契约，不在两处各写一遍。
- 业务写：`WORKITEM_MUTATIONS` 六件 —— `workitem_create`/`update`/`accept`/`cancel`/`abandon`/`ledger`
  只改 WorkItem authority；创建/取消通过 saga 操作 root graph。
- 声明写：Area/Goal/Project/Team/Infra 各走自己的公共 API 与 validator。
- **审批回执**（ADR 0099）：需确认的写先经 `approval_prepare` 拿到 approval id，
  确认写再带 `approval_ref` —— id 从 draft payload 派生,故"批的"与"写的"是同一份东西,
  不靠调用方自觉。契约见 `kernel/mutation_contract.py`。

`kanban_claim` 不进 Bot/人的动作闭集，避免与 dispatcher 抢 run；`kanban_sweep` 是 housekeeping，
（⚠️ 2026-08-11：这两件连同 `kanban_priority` **整个退役了**，ADR 0112 —— 判据仍成立，
只是已经没有东西可放行；下面这段留作判据留档，别按"它们还在"来推理。）
改依赖边是改执行计划，均不在公网工作面。

## 4. Context 与正文

快照恒 metadata-only。Memory/runlog/repo/Artifact 正文经 `context_read` 按接收者、Project exposure 和
整轮 byte budget 读取；Card body/comments 只经 `kanban_card` 按需读取，Panel 不缓存、不落盘。

**快照缓存按 principal 分键**（私域与 Panel 两处都是）。不分键的缓存会让 A 先请求、B 在 TTL 内
拿到 A 的那一份——这不是权限判断出错，是缓存把已经判对的结果发给了错的人。

## 5. 不变量

1. 本地 Task/DAG/Run 只有 Hermes 一份 authority。
2. WorkItem 不保存成员列表或第二套进度。
3. Worker 不见整板控制结构，Team 只读目录不等于执行写权。
4. run-id 守卫拒绝取消/改派后的迟到写入；stale 不重试。
5. Brain MCP 不规划；Agent 负责推理，协议层只校验、路由、持久化与投影。
6. 正文不进快照和 Records。
7. 能力面决定"有哪些工具"，数据面决定"捞得到谁的东西"——隔离的承重墙是后者。
   任何按 principal 判出来的结果，其缓存键必须含 principal。

历史 Brain Task Store、A2A Task Plane、Task backend provider 与伪 Agent capability 已在 ADR 0081
W6 中删除。未来真实远端 A2A authority 只增加 agentgateway 后的薄 lane adapter。
