---
name: oc-execution-model
description: OC 的 WorkItem × Storage Work Unit × Backlog 执行模型:WorkItem/Card/DAG/lease/Run、Role×Hand×A2A 三轴、OC App、Cockpit 与运行期 Storage authority。touch 到这些边界的活先读这个,别凭旧 Hermes Kanban 印象猜。
version: 1.0.0
license: internal
metadata:
  hermes:
    tags: [architecture, workitem, execution, adr-0081, adr-0097, system]
---

## WorkItem × Backlog 执行（ADR 0112/0113）

- **WorkItem** = 一次完整业务改变 + 共享 Context + 整体验收;可以跨多个 Role/Hand/Card/Run。
- **Storage Work Unit** = 一件活的文件 authority 边界；**Backlog markdown** 持 Card/DAG，
  principal **`oc.db`** 持 WorkItem/lease/run-event。
- **Role/Profile**(职责)× **Hand/Engine**(执行席位)× **A2A boundary**(独立远端 authority)是三根正交轴;
  跨 Role/跨 Engine 不自动等于 A2A。
- **Workflow 已退役(ADR 0116)**:不再有独立编排层、模板库或 workflow-builder 角色。
  流程知识以带编排块的 SKILL.md 沉淀进 team,由 coordinator 运行时拆卡;卡源只剩三条
  (WorkItem root / 手侧规划 / 显式写卡)。
- **Context 最小持久粒度** = Project × WorkItem；`work://<project>/<unit>` 与
  `kanban://<project>/<unit>` 是同一身份，只有跨 Card/时间/需审阅复用的内容才落 Work Unit。
- **OC App** 是控制中心：Contexture Role/Tool 承担校验、编排、寻址和单写边界；不复制 Card/DAG Store。
- **agentgateway** 是 MCP/A2A/LLM 通信总闸。当前远端能力默认走 MCP;只有真实远端长期 Task authority
  出现时才加薄 A2A worker-lane adapter,不恢复本地 A2A Task Store。
- **Cockpit** 看 WorkItem、Backlog DAG、lease 与异常优先摘要，并执行闭集动作；不持第二份 authority。
- **运行期真相源**：`$OC_STORAGE_ROOT/state/tenants/<principal>/oc.db` 持有界状态；
  `$OC_STORAGE_ROOT/durable/git/projects/<project>/work/<unit>/` 持 Work Unit/Backlog。
  recovery export 只用于恢复，在线逻辑禁止回读。

⚠️ **部署状态:**Hermes Kanban/dispatcher/bridge 已退役，不是兼容或回滚后端。Hermes 只保留 resident
Hand/provider 职责（外部交互、cron、worker）；它的 Provider Home 由 Storage 托管，但不拥有 OC 业务数据。

权威设计见 [`docs/design/2-citizens/workitem.md`](docs/design/2-citizens/workitem.md),实施计划见
[`docs/briefs/workitem-hermes-execution-context-realignment-plan.md`](docs/briefs/workitem-hermes-execution-context-realignment-plan.md)。
运行期存储面见 [`docs/design/1-storage/storage.md`](docs/design/1-storage/storage.md)
([ADR 0097](docs/adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md))。
