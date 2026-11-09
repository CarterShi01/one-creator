---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "OC 只保存自身业务数据和 Task/Prefect/Session 引用；外部系统保留原始状态。"
canon_ref: data
last_reconciled: "2026-10-27"
owns: [object-db, external-authorities]
---

# 数据权威

生产切换必须以当前部署收据区分隔离验证与真实 authority 激活；源码中的装配能力本身不是切换证据。

术语索引：[Host](../glossary.md#host)、[Object DB](../glossary.md#object-db)、[authority](../glossary.md#authority)、
[Storage Catalog](../glossary.md#storage-catalog)。
[principal](../glossary.md#principal)、[Capability](../glossary.md#capability)、
[Task Context](../glossary.md#task-context)、[Module API](../glossary.md#module-api)。

| 数据 | Authority | OC 是否复制 |
|---|---|---|
| Account 身份、session、credential | Account owner 表 | AuthN；旧 role/permission 仅作迁移证据 |
| Tenant、ResourceScope、Membership、Capability | Authorization owner 表 | 唯一运行 AuthZ authority；active marker 与 access revision |
| Project Tree、tag、Schedule ownership | 各 OC Object DB owner 表 | Goal/Area 是 Project tag；Project 成员 DTO 由 Authorization 投影 |
| Team Draft/Ops/Acquisition/Learning/taskset/suggestions | OC SQL `oc_team_record(kind, id, …)` | 一条领域记录一个 row；内嵌 proposal/body/evidence 保真，不是整份旧 ledger 大 blob |
| OC Usage event/cursor/sweep | OC SQL；event/cursor 同事务 | OC 自有计量，不复制 provider session/transcript authority |
| Task、状态、评论、DAG | OC Work（Object DB `sql.work-tasks`，ADR 0150） | 否 |
| Task 执行 Context 文档 | Project Resource `project://*/work/tasks/*/context` | 原始 Markdown；不复制 Task 字段或 DAG |
| Project 长期记忆、notes、通用资源 | Project Resource `project://*/context/*` | 原始正文、附件与来源；无独立 Memory owner |
| Project 六文种（project-resource） | 中央 Project Resource | 原始 Markdown；每文种单写 |
| Project 六文种（project-git） | 已确认 workspace 的原生 Git repo | OC 只保存 policy 并解析目标，不复制正文 |
| flow、retry、pause、timeout | Prefect | 否 |
| Agent、Host、Harness、Session、transcript、usage | Omnigent | 否 |
| Task ↔ Session | OC `task_session_binding` | 只保存 ref |
| Task revision ↔ Prefect flow ↔ Session binding | OC `automation_attempt_binding` | 只保存 ref |
| principal Message 与收件 disposition | OC `message` / `message_disposition` | 原始业务事实不复制，只保存有界摘要与 ref |
| Resident Provider 能力观察 | OC `resident_report` | 仅保存宿主上报的有界 Provider/Automation/Run/Connection 快照与 freshness；宿主仍是实时状态 authority |

`state/oc.db` 的共享 SQLite schema 不允许模块绕过 Repository join 私有表。两张自动化关联表
通过 Project 外键约束作用域，但不保存 Task 或 Session 生命周期。Omnigent 实时 session 用量仍属 provider；
OC Usage 另保存自己的事件/聚合与采集进度，不能把二者合成双主或宣称全源 exactly-once。

Account/Authorization/Schedule/Team/Usage 共用 `oc.object-db` 物理资源，但 owner 边界、Repository 与
verified/active marker 独立。Authorization import 先输出稳定 digest、计数、未知成员和 blocker，只有同一
批准 digest 才能 apply；不完整 authority 永不回退旧字段。
旧 JSON/JSONL 只作显式 import/quarantine，查询不 fallback；Team taskset 文件仅由 SQL 单向导出，损坏可重建，
SQL 不读回。SQL 中内嵌审批正文不是独立 Markdown authority；不要求为“外置”改写业务 payload。
新记录类型须声明 owner/粒度/敏感性/恢复，禁止把整个机器 ledger 封进一个新 JSON blob 规避门禁。
Usage 无 producer ID 推送可能丢/重，pull 保留 generation/来源身份且 event+cursor 原子；来源重叠需人工对账。

旧 `platform.*` JSON、`project.suggestions`、`ledger.usage`、`project.docs` Catalog 地址保留恢复用途；
`team.operations` 的正常文件能力仅服务单向导出，不授权删除同根旧 JSON。所有 SQL owner 使用现有 `oc.object-db`，
没有为各表另建物理库/Catalog。新的 scope 激活、schema ledger、owner import 与 backup receipt 互不替代。

Project Resource、Notebook、Project Git、Provider Home 等按各自 owner/adapter 与 Storage Catalog 的 custody
规则管理。OC Work 只保存 Task meta 与 `context_ref`；Task Context 的 working/archived 与长期 Resource 的
curated 语义由具体 Project/Work 用例表达。`memory://` 只作为迁移期读取别名，不参与新写入。

Message 是通信 authority，不是被报告事实的 authority。`producer_id + source_event_key` 唯一且
不可覆写；Task、Session、健康、Notebook 与外部内容仍必须回各 owner 查询。Message 只按 principal 寻址，
不保存 agent/session handler 或对话正文。

Resident 的 Agent Reported 账本同样不是宿主执行状态 authority。Provider 与 reporter principal 通过部署配置
绑定，宿主只经四个 report MCP Tool 追加有界观察；每个目标以单调 sequence 和 idempotency key 去重。查询投影
必须携带 freshness，过期后显示 stale 而不是猜测实时状态。能力变化低频，允许由宿主按日对账并在变化时提前上报；
凭据、执行输出和会话正文不得进入该账本。具有公开管理 API 的 Provider 也只能经 provider-neutral
[Adapter](../glossary.md#adapter)
投影，不回写这份观察账本形成双主。

`ExecutionSite` 是请求期投影，不对应 Object DB 表。远程控制可以保存
metadata-only Audit receipt 和既有 Attempt 控制协调字段，但不得保存 Omnigent item 正文、完整 elicitation
payload、terminal、文件、Prefect live state 或 Task 状态副本。Assistant envelope 只传递经认证请求提供的
opaque `context_ref`；Message 摘要与 ref 不能升级为第二份执行现场事实。

代码锚点：`oc_app/platform/persistence/object_db.py:1`、`hands/task_sessions/repository.py:1`、
`automation/repository.py:1`、`oc_app/modules/project/adapters/task_context_storage.py:1`、
`storage/core/layout.yaml:1`。
