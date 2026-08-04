---
doc: design
title: "命令面 — /work 薄入口 · Hermes Card 生命周期 · WorkItem 业务边界"
status: current
adrs: ["0005", "0007", "0008", "0009", "0010", "0081", "0083", "0084", "0089"]
last_reconciled: "2026-08-04"
---

# 命令面

`/work` 是「活的事」的域前门:worker 的日常执行入口,**兼 WorkItem 的 intake 入口**(ADR 0084);
它不是第二套 Task CLI。Hermes 持有 Card/DAG/Run，Brain MCP
只暴露窄 worker 协议与受控 Cockpit 原语，WorkItem 单独承载业务状态和整体验收。

## 1. Worker 闭环

| 工具 | 语义 |
|---|---|
| `work_next` | 领取当前 Role 已由 dispatcher/run 约束的下一张 Card |
| `work_context` | 构造该 Card 的收窄执行 Context |
| `work_signal` | 写 done / blocked / failed OUTBOX 信号，由 bridge 完成原生状态迁移 |
| `work_alive` | 带 run id 检查 Card 是否仍有效，支持远程取消 |
| `work_report` | metadata-only 进展回流 |

Worker 不直接编辑 DAG、不浏览整板、不创建第二套 Task。`work_next` 返回 Card brief 和 WorkItem
指针；跨 Card/跨时间复用的内容才写 Project × WorkItem durable Context。

## 2. Hermes 原生控制面

结构写由 orchestrator/Workflow root graph 经 Brain 的 kanban 薄适配完成；公开 Cockpit 只用：

- `kanban_graph`：metadata-only root dependency closure；
- `kanban_card`：按需 body/comments/detail；
- `kanban_comment`：补充执行上下文；
- `kanban_complete` / `kanban_block`：必须带 `expected_run_id`；
- `kanban_cancel`：取消 Card/Run。

Bot 对外恰好暴露 Card read 两件与 write 四动作闭集。`kanban_claim`、依赖边编辑和 sweep 不在人的
公网动作面；迟到写由 run-id 守卫返回 stale，调用方不得重试。

## 3. WorkItem 业务命令

`workitem_create/get/list/update/accept/cancel` 操作业务 authority。WorkItem 只保存一个
`runtime.root_card_ref`，不复制成员 Card、DAG 或 Run。create/cancel 对 Hermes root graph 的副作用走
可恢复 saga；accept 基于业务验收与 Artifact Index，不等同于某张 Card done。

**面切分按【intake vs 变更】,不是【读 vs 写】**(ADR 0084):

| 类别 | 工具 | 手面 `:8930` | 座舱 `:8932` | Panel Bot |
|---|---|---|---|---|
| **intake** | `create` · `get` · `list` | ✅ | ✅ | 仅 `create` |
| **变更** | `update` · `accept` · `cancel` | ❌ | ✅ | ❌ |

判据:失明(ADR 0011)护的是 worker 干**某张卡**时的收窄,而 intake 发生在领卡之前/之外;真正危险的
是**改既有工作的范围与验收**,故变更三件继续座舱专属。⚠️ `create` 经 `create_with_root` 会连带建一张
Hermes root Card —— 不是纯业务声明,靠 `request_id` 幂等 + `/work` 收窄壳(spawn 的手不自建)约束。

## 3.5 规划面（ADR 0089）

`/work plan` 的底层 `team_commit` **不再是座舱专属** —— 它已进 `HAND_SURFACE`（15 → 16），
任意手都能发起拆卡。

> ⚠️ **手面此后又开过一次**(非顺利路径 W1/W2,16 → 20):新增 `kanban_cancel` /
> `kanban_comment`(创建/撤销对称 —— 你能创建的就该能作废)与 `workitem_accept` /
> `workitem_abandon`。判据与本节同源但不同条,**尚未立 ADR** —— 现状以 `gate/persona.py` 为准。

> ⚠️ **`plan` 的语义此后也变了**(使用分层 W2):它不再是「创建卡」,而是
> 「**让这件活的执行图存在**」(create-or-extend)。**上板必有 WorkItem** ——
> 不经 WorkItem 的游离卡在 `workitem_list` 里查不到,业务视图会静默少报正在进行的活。

判据接在既有链之后（0011 失明 → 0041 只读团队咨询 → 0084 intake vs 变更 → 0089）：
**规划发生在领卡之前/之外，不在执行路径上**。0041 明确保留过「写/编排仍 cockpit-only」，
0084 的判据作用域是 `workitem_*`，两者都不覆盖 `team_commit`，故 0089 另立此判据。

仍然座舱专属的两件，理由各不相同：

| 工具 | 为什么不下放 |
|---|---|
| `team_discuss` | 议事不是规划，无判据支持 |
| `recall_board`（整板视图） | 失明第一半；由 `intent/serve/recall_api.py:103` 的 `PERSONA.is_orchestrator()` **独立运行时判定**，与面成员关系无关 |

**规划需要看见团队，不需要看见整板。** `READ_TEAM`（`team_surface`/`team_roster`/`team_resources`）
早由 ADR 0041 放开，这是 0089 能成立的前提。

## 4. 上下文回写

- Card 内执行进展：Hermes events/comments/attachments。
- 项目级可复用结论：项目 repo / `docs/work/<workitem>/`。
- 正式业务产物：WorkItem Artifact Index，正文留在 carrier。
- 结果与证据索引：Records，metadata-only。
- 跨项目长期事实：精选上浮到 Hermes global memory，只放结论和指针。

## 5. 不变量

1. `/work` 的**执行**段只做 retrieve → execute → signal，不重建 Task runtime、不编辑 DAG/依赖边。
   业务层 intake(`new` / `items`)是它的第二职责,不违反本条 —— 禁的是重建 Task 运行状态,不是登记业务项。
2. `run_id` 是在飞写入的一致性 token；cancel/reassign 后旧 run 永久失效。
3. Context 引用/正文与 Records metadata 分离。
4. Role、Engine、Hand 与 A2A boundary 正交；跨 Role/Engine 不触发本地 A2A Task。
5. 真实远端长期 Task authority 未来只经 agentgateway 薄 adapter 接入。
