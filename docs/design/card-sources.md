---
doc: design
title: "Backlog Card 的输入源 — WorkItem 绑定 · 手侧规划 · 显式写卡"
status: current
summary: "OC Card authority 只有 Storage work.unit 内 Backlog markdown；WorkItem root、手侧规划与显式写卡均经 Brain 的 Backlog 单写链，board_ref 与 work_ref 同构为 <project>/<unit>。Workflow 作为独立卡源已随 ADR 0116 退役。"
canon: card-sources
domains: [workitem]
adrs: ["0116", "0113", "0112", "0110", "0020", "0019", "0004", "0081", "0089"]
last_reconciled: "2026-08-14"
---

# Backlog Card 的输入源

> 本章只回答“Card 从哪里产生、如何进入同一 authority”。Card 产生后怎样领取/执行见
> [`execution-model.md`](execution-model.md)，WorkItem 边界见
> [`workitem-execution.md`](workitem-execution.md)。

## 0. 先问是否需要 Card

WorkItem 与 Card 都不是每句对话的副作用：

| 工作形态 | 做法 |
|---|---|
| 单人、当场、一气呵成 | 不建 WorkItem/Card，当前 Hand 直接完成 |
| 跨时间、需共享 Context 或整体验收 | 建 WorkItem + Work Unit + root Card |
| 跨 Role/Hand 或有依赖 | 在同一 Work Unit 写 Card DAG |
| 周期/事件触发的可复用流程 | 与上同 —— 触发方式正交，不产生第四种卡源（ADR 0116） |

Card 的协调成本换取异步、依赖、交接、租约与审计；同步小事上板是反模式。

## 1. 唯一 authority 与写门

```text
任一合法源头
  → resolve Project + principal
  → create/get WorkItem
  → resolve Storage work.unit
  → Brain validation + single writer
  → Backlog markdown Card/DAG
```

物理位置只能来自 `storage.location("work.unit", project=..., unit=...)`。外部 Hand 不设置
`BACKLOG_CWD` 自写；Backlog `.locks` 只保护文件，不提供业务授权。

Hermes Kanban 已退役。Hermes WebUI/CLI 若仍能创建上游原生卡，那些卡只属于 Provider 自己，不会被
Brain/Cockpit 当作 OC Card，也不构成回滚路径。

## 2. 四个输入源及真实状态

| 源头 | 入口 | 规划者 | 当前状态 |
|---|---|---|---|
| WorkItem root saga | `WorkItemService.create_with_root` | 无需拆解,只建 root | ✅ 首写自动初始化 Backlog，marker 幂等绑定 |
| 手侧结构化规划 | `/do` → `team_commit` → `plan_for_root` | 在场的 CC/Codex/Hermes Hand | ✅ 共享 Backlog graph writer |
| 显式单卡/受控动作 | `kanban_create` 等 Brain facade | 人/调用用例 | ✅ Backlog |

三条均只写 Backlog，不存在 Hermes fallback。

**曾有第四条「Workflow/cron | `workflow.py instantiate` | 声明式 DAG template」，已随
[ADR 0116](../adr/0116-workflow-retired-into-team-skill-sedimentation.md) 退役** —— 它与手侧规划
本就共享同一个 `create_graph()`，差别只在「规划者是谁」，本决策即取消「模板当规划者」这一物种。
流程知识改以带编排块的 SKILL.md 形态沉淀进 team，由 coordinator 在运行时拆卡。

> 唯一残留:`reflux_adapter` 仍借道 `tools/script/workflow.py` 建图(仅一份模板)。
> 那是内部实现细节、不是第四种卡源;解耦挂在 [`docs/TODO.md`](../TODO.md)。

## 3. WorkItem root

创建可跟踪工作时，先创建 WorkItem，再在同一 Work Unit 初始化 Backlog root：

- WorkItem `runtime.board_ref/root_card_ref/binding_state` 只保存稳定绑定；
- root Card 位于该 `work://<project>/<unit>`；
- 任一步失败由 saga 补偿或留下明确 `binding_state=failed`，不能产生“DB 有活、文件无 root”的静默半态；
- 请求 id 保证重试幂等。

WorkItem 编译从同一个 context unit 同时派生 `work://<project>/<unit>` 与
`kanban://<project>/<unit>`，两者必须严格相等投影；单段 board 会在 schema/facade 入口被拒。

## 4. 手侧规划的目标形状

终态只保留“在场 Hand 自己规划 → `team_commit` 校验并写图”：

1. Hand 读 `team://surface/{project}` 的 roster 与 `plan_contract`；
2. 提交 `{title, body?, assignee?, depends_on?}` children；
3. Brain 一次收齐空标题、非法依赖、越界、自环、assignee/scope 错误；
4. `backlog_backend.create_graph()` 用 draft → 全建 → 转正 → 回填依赖做补偿式原子建图；
5. root 是所有子 Card 的下游收口点；`ready` 由 DAG 现算；
6. planner identity 写回 WorkItem `planner_ref`，失败只告警，不把已成功写图伪装成失败。

首次规划要求 root=Triage；追加规划保留 root 原有 dependencies，再加入全部新卡。终态 root 明确拒绝。

## 5. Assignee 与 Project 对齐

- assignee 的唯一判据源是 OC Team roster，经组装端口注入；不调用 Hermes 私有 roster 函数。
- Project 从显式参数、MCP roots/`.oc/project` 解析为 project slug；Work Unit/board 是
  `<project>/<unit>` 两段，不能用单段 project slug 冒充 board。
- 无效 Role、不可见 Project、终态 WorkItem、未绑定 root 一律在副作用前拒绝。
- `planner_ref` 与 `created_by_ref` 分开：前者是谁拆图，后者是谁拥有这件活。

## 6. 不变量

1. OC Card 只有 Backlog markdown 一份 authority。
2. 所有源头先建立 WorkItem/Project scope，再经 Brain 单写同一 graph writer。
3. Hermes 原生卡不是 OC Card；不允许以兼容名义双写两套后端。
4. 规划者可以替换，写图/校验/lease 机制不可分叉。
5. Source 失败不得留下不可诊断的半图；失败位置和补偿结果必须可见。
6. Storage 地址从 Catalog 注入，调用方不自拼 Work Unit。
7. WorkItem root、planner 与真实 Storage/Backlog CLI 接缝必须常驻测试。

## 7. 相邻章节

| 主题 | Canon |
|---|---|
| Card 执行机械 | [`execution-model.md`](execution-model.md) |
| WorkItem/Work Unit/Run | [`workitem-execution.md`](workitem-execution.md) |
| Storage 地址 | [`storage-plane.md`](storage-plane.md) |
| Team/Role | [`team-meta-model.md`](team-meta-model.md) |

---
*维护：新增/删除 Card 输入源或 graph writer 状态变化时就地更新本章并刷新 `last_reconciled`。*
