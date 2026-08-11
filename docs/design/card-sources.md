---
doc: design
title: "Backlog Card 的输入源 — WorkItem 绑定 · 手侧规划 · Workflow · 显式写卡"
status: current
summary: "OC Card authority 只有 Storage work.unit 内 Backlog markdown；所有合法源头先落 WorkItem/Project scope，再经 Brain 单写。WorkItem root 与显式 Card mutation 已走 Backlog；team_commit 的 plan_tools 和 Workflow 的旧模板图 writer 仍是已知断缝，不能当可用路径或回退到 Hermes Kanban。Hermes WebUI/CLI 创建的原生卡不属于 OC authority。"
canon: card-sources
adrs: ["0113", "0112", "0110", "0020", "0019", "0004", "0081", "0089"]
last_reconciled: "2026-08-11"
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
| 周期/事件触发的可复用流程 | Workflow 先建 WorkItem，再写 Card DAG |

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
| WorkItem root saga | `WorkItemService.create_with_root` | 无需拆解，只建 root | ✅ Backlog |
| 手侧结构化规划 | `/do` → `team_commit` → `stage_plan/plan_for_root` | 在场的 CC/Codex/Hermes Hand | ⛔ `plan_tools` 仍直写旧 Hermes DB，跨库断缝 |
| Workflow/cron | `workflow.py instantiate` | 声明式 DAG template | ⛔ 仍引用已删除 `instantiate_template_graph` |
| 显式单卡/受控动作 | `kanban_create` 等 Brain facade | 人/调用用例 | ✅ Backlog |

“当前状态”是可执行事实，不是目标态：后两条断缝在修复前必须响亮失败，不能静默写入旧 Hermes DB，
也不能把文档里的目标路径当作已验证能力。

## 3. WorkItem root

创建可跟踪工作时，先创建 WorkItem，再在同一 Work Unit 初始化 Backlog root：

- WorkItem `runtime.board_ref/root_card_ref/binding_state` 只保存稳定绑定；
- root Card 位于该 `work://<project>/<unit>`；
- 任一步失败由 saga 补偿或留下明确 `binding_state=failed`，不能产生“DB 有活、文件无 root”的静默半态；
- 请求 id 保证重试幂等。

这是当前创建 Card graph 的可靠起点。

## 4. 手侧规划的目标形状

终态只保留“在场 Hand 自己规划 → `team_commit` 校验并写图”：

1. Hand 读 `team://surface/{project}` 的 roster 与 `plan_contract`；
2. 提交 `{title, body?, assignee?, depends_on?}` children；
3. Brain 一次收齐空标题、非法依赖、越界、自环、assignee/scope 错误；
4. `backlog_backend.create_graph()` 用 draft → 全建 → 转正 → 回填依赖做补偿式原子建图；
5. root 是所有子 Card 的下游收口点；`ready` 由 DAG 现算；
6. planner identity 写回 WorkItem `planner_ref`，失败只告警，不把已成功写图伪装成失败。

当前 `plan_tools.py` 尚未切到第 4 步，仍调用 Hermes `kb.*`。由于 root 已在 Backlog，它去旧 DB 查 root
必然 not-found；这是功能断裂，不是“暂时双后端”。修复清单见 `docs/TODO.md`。

## 5. Workflow 的目标形状

Workflow Definition 是可复用 DAG 声明，不拥有运行状态。实例化应：

1. 校验 inputs、Role/Skill、DAG 与 Project；
2. 以稳定 request id 创建/复用 WorkItem + root；
3. 把模板 step 编译成与手侧规划同一个 `create_graph()` 输入；
4. 在 Card/WorkItem refs 记录 template/step provenance；
5. 后续执行完全走相同 lease/run path。

当前 `workflow.py` 默认 writer 仍取已从 facade 删除的 `instantiate_template_graph`，因此未迁完。正确修法是
共享 Backlog graph writer，不是在 Workflow 里另造图存储。

## 6. Assignee 与 Project 对齐

- assignee 的唯一判据源是 OC Team roster，经组装端口注入；不调用 Hermes 私有 roster 函数。
- Project 从显式参数、MCP roots/`.oc/project` 解析为 project slug；Work Unit/board 是
  `<project>/<unit>` 两段，不能用单段 project slug 冒充 board。
- 无效 Role、不可见 Project、终态 WorkItem、未绑定 root 一律在副作用前拒绝。
- `planner_ref` 与 `created_by_ref` 分开：前者是谁拆图，后者是谁拥有这件活。

## 7. 不变量

1. OC Card 只有 Backlog markdown 一份 authority。
2. 所有源头先建立 WorkItem/Project scope，再经 Brain 单写同一 graph writer。
3. Hermes 原生卡不是 OC Card；不允许以兼容名义双写两套后端。
4. 规划者可以替换，写图/校验/lease 机制不可分叉。
5. Source 失败不得留下不可诊断的半图；失败位置和补偿结果必须可见。
6. Storage 地址从 Catalog 注入，Hand/Workflow 不自拼 Work Unit。
7. 文档必须如实标明两条现存断缝，直到端到端测试转绿再更新。

## 8. 相邻章节

| 主题 | Canon |
|---|---|
| Card 执行机械 | [`execution-model.md`](execution-model.md) |
| WorkItem/Work Unit/Run | [`workitem-execution.md`](workitem-execution.md) |
| Storage 地址 | [`storage-plane.md`](storage-plane.md) |
| Team/Role | [`team-meta-model.md`](team-meta-model.md) |

---
*维护：新增/删除 Card 输入源或 graph writer 状态变化时就地更新本章并刷新 `last_reconciled`。*
