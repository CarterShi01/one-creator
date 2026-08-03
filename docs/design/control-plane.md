---
doc: design
title: "控制面 — Brain MCP 能力面 · WorkItem 业务入口 · Hermes 执行单写者"
status: current
summary: "Brain MCP 按 principal×role 暴露三种能力面（15/66/36 个工具，真相源 gate/persona.py）；WorkItem/Context/Records 归业务控制面，Hermes Card/DAG/Run 是本地执行唯一 authority"
adrs: ["0011", "0008", "0009", "0034", "0041", "0079", "0080", "0081", "0083", "0088"]
last_reconciled: "2026-08-04"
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

`surface.surface_for(principal, role)` 是工具集合真相源：

| 实例 | role / 端口 | 常量 | 工具数 | 能力 |
|---|---|---|---|---|
| `brain-mcp` | worker / `:8930` | `HAND_SURFACE` | **15** | 窄执行 `work_*`、`learn_deposit`、`recall_*`、只读团队三件、WorkItem intake 三件；无整板写权 |
| `brain-mcp-orchestrator` | cockpit / `:8932` | `COCKPIT_SURFACE` | **66** | 手面 ∪ 座舱专属：WorkItem 全套、声明写、`context_read`、Records、团队编排、cron 读写、座舱原语 |
| `brain-mcp-cockpit-bot` | cockpit-bot / `:8933` | `PANEL_SURFACE` | **36** | 公网 Panel 进程能调到的全集：声明写、`record_append`、WorkItem create/get/list/accept、Board 九件（7 写 + 2 读）、`memory_write`、`notebook_capture`、cron 只读四件、会话五件、`agent_run_*` 七件 |

> **`PANEL_SURFACE` 回答的是"一个被攻陷的公网 panel 进程最多能调到什么"** = panel 的**爆炸半径**。
> 座舱侧不跑模型，所以它下面没有第二层更窄的模型工具面。
> `context_read` **不在**这个面上（只在 `:8932`）——Panel 运行时不读正文。

未授权 principal 请求 cockpit 会降为 worker；请求 cockpit-bot 会得到空面。浏览器不持 MCP 凭据，
Panel 先按 principal 裁剪 snapshot，Brain 再做最终 authority 校验。

三个数字的真相源是 `brain-mcp/gate/persona.py`，不是本表：cockpit 侧的闭集由它生成，构建期比对。

## 3. 执行写路径

- 结构写：Hermes decomposition / Workflow template 只写原生 Card + `task_links`。
- 手执行：`work_next/context/signal/alive/report`，bridge 透传 run id 到原生完成/阻塞。
- 人操作：Cockpit Card 抽屉放行 **7 件写动作** —— comment / complete / block / cancel /
  unblock / reassign / priority；complete 与 block 必带 `expected_run_id`，`stale:true` 禁止自动重试。
  闭集由 `persona.py::BOARD_WRITES` 生成到 cockpit 契约，不在两处各写一遍。
- 业务写：`workitem_create/update/accept/cancel` 只改 WorkItem authority；创建/取消通过 saga 操作 root graph。
- 声明写：Area/Goal/Project/Team/Infra 各走自己的公共 API 与 validator。

`kanban_claim` 不进 Bot/人的动作闭集，避免与 dispatcher 抢 run；`kanban_sweep` 是 housekeeping，
改依赖边是改执行计划，均不在公网工作面。

## 4. Context 与正文

快照恒 metadata-only。Memory/runlog/repo/Artifact 正文经 `context_read` 按接收者、Project exposure 和
整轮 byte budget 读取；Card body/comments 只经 `kanban_card` 按需读取，Panel 不缓存、不落盘。

## 5. 不变量

1. 本地 Task/DAG/Run 只有 Hermes 一份 authority。
2. WorkItem 不保存成员列表或第二套进度。
3. Worker 不见整板控制结构，Team 只读目录不等于执行写权。
4. run-id 守卫拒绝取消/改派后的迟到写入；stale 不重试。
5. Brain MCP 不规划；Agent 负责推理，协议层只校验、路由、持久化与投影。
6. 正文不进快照和 Records。

历史 Brain Task Store、A2A Task Plane、Task backend provider 与伪 Agent capability 已在 ADR 0081
W6 中删除。未来真实远端 A2A authority 只增加 agentgateway 后的薄 lane adapter。
