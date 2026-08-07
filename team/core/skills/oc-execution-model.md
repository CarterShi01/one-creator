---
name: oc-execution-model
description: OC 的 WorkItem × Hermes 执行模型(ADR 0081/0097):WorkItem/Hermes Kanban/Role×Hand×A2A 三轴/Workflow/Context 持久粒度/Brain MCP 定位/agentgateway/Cockpit 边界/运行期真相源(oc.db vs 备份格式)。touch 到 WorkItem、Card、Hermes Task、Brain MCP、Cockpit、执行层架构的活先读这个,别凭旧印象猜边界。原是 CLAUDE.md 常驻段,渐进式暴露重设计(2026-08-07)搬到这里按需读。
version: 1.0.0
license: internal
metadata:
  hermes:
    tags: [architecture, workitem, execution, adr-0081, adr-0097, system]
---

## WorkItem × Hermes 执行(ADR 0081,W0-W7 代码迁移完成)

- **WorkItem** = 一次完整业务改变 + 共享 Context + 整体验收;可以跨多个 Role/Hand/Card/Run。
- **Hermes Kanban** = 本地 Task/DAG/Run 的唯一 authority;Task 的物理形态就是 Card,
  DAG=`task_links`,Attempt=`task_runs`。
- **Role/Profile**(职责)× **Hand/Engine**(执行席位)× **A2A boundary**(独立远端 authority)是三根正交轴;
  跨 Role/跨 Engine 不自动等于 A2A。
- **Workflow** = 可复用的 Hermes Task DAG 模板;一次触发先产生 WorkItem,再实例化 root Card 子图;
  不持第二套运行状态。
- **Context 最小持久粒度** = Project × WorkItem;Role/Hand 交接复用 Hermes `build_worker_context`,
  只有跨 Task/跨时间/需审阅复用的内容才落项目 `docs/work/<workitem>/`。
- **Brain MCP** 只保留业务/身份/Context/Command/Event、Hermes 薄适配和 Cockpit 投影;
  不再作为本地 Task authority。
- **agentgateway** 是 MCP/A2A/LLM 通信总闸。当前远端能力默认走 MCP;只有真实远端长期 Task authority
  出现时才加薄 A2A worker-lane adapter,不恢复本地 A2A Task Store。
- **Cockpit** 看 WorkItem 与异常优先摘要,并按需读取 Card 正文、放行四动作闭集;完整 DAG/Run 历史仍在
  Hermes WebUI。公网 Cockpit 不反代私域 WebUI,不复制 Task 编辑器。
- **运行期真相源**(ADR 0097):WorkItem/records/work-lease/session 的真相在
  `$HERMES_HOME/oc.db`(SQLite);`projects/<project>/workitems/*.yaml` 等文件是**写时导出的
  备份格式**,不是读路径——存储格式与备份格式分离,`oc.db` 本身永不进 git 备份。
  声明层(`project/core/`、`goal/core/`、`team/core/`)与 `memories/` 不受影响,原样留文件。

⚠️ **部署状态:**生产一直走 Hermes Card + `work_*` + bridge。旧 `task/` contract、Brain Task Store、
`task_*` MCP、HermesTaskBackend、TaskProjection/receipts 从未部署,现已物理删除。WorkItem contract/store、
Workflow root graph 与 Cockpit WorkItem 面已在代码落地;真实 Hermes decomposition/部署仍须走 core preflight。

权威设计见 [`docs/design/workitem-execution.md`](docs/design/workitem-execution.md),实施计划见
[`docs/briefs/workitem-hermes-execution-context-realignment-plan.md`](docs/briefs/workitem-hermes-execution-context-realignment-plan.md)。
运行期存储面见 [`docs/design/runtime-storage-plane.md`](docs/design/runtime-storage-plane.md)
([ADR 0097](docs/adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md))。

