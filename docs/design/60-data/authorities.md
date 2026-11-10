---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "OC 保存自身业务数据、Task 与执行租约；Agent 的会话与外部系统的原始状态不进入 OC。"
canon_ref: data
last_reconciled: "2026-11-10"
owns: [object-db, external-authorities]
---

# 数据权威

生产切换必须以当前部署收据区分隔离验证与真实 authority 激活；源码中的装配能力本身不是切换证据。

术语索引：[Object DB](../glossary.md#object-db)、[authority](../glossary.md#authority)、
[Storage Catalog](../glossary.md#storage-catalog)。
[principal](../glossary.md#principal)、[Capability](../glossary.md#capability)、
[Task Context](../glossary.md#task-context)、[Module API](../glossary.md#module-api)。

| 数据 | Authority | OC 是否复制 |
|---|---|---|
| Account 身份、session、credential | Account owner 表 | AuthN；旧 role/permission 仅作迁移证据 |
| Tenant、ResourceScope、Membership、Capability | Authorization owner 表 | 唯一运行 AuthZ authority；active marker 与 access revision |
| Project Tree、tag | 各 OC Object DB owner 表 | Goal/Area 是 Project tag；Project 成员 DTO 由 Authorization 投影 |
| Team Draft/Ops/Acquisition/Learning/taskset/suggestions | OC SQL `oc_team_record(kind, id, …)` | 一条领域记录一个 row；内嵌 proposal/body/evidence 保真，不是整份旧 ledger 大 blob |
| OC Usage event/cursor/sweep | OC SQL；event/cursor 同事务 | OC 自有计量，不复制 provider session/transcript authority |
| Task、状态、评论、DAG | OC Work（Object DB `sql.work-tasks`，ADR 0150） | 否 |
| Task 执行 Context 文档 | Work `work://task/*/context`（`content/work/*/context`） | 原始 Markdown；不复制 Task 字段或 DAG |
| Project 长期记忆、notes、通用资源 | Project Resource `project://*/context/*` | 原始正文、附件与来源；无独立 Memory owner |
| Project 六文种（project-resource） | 中央 Project Resource | 原始 Markdown；每文种单写 |
| Project 六文种（project-git） | 已确认 workspace 的原生 Git repo | OC 只保存 policy 并解析目标，不复制正文 |
| Task 执行租约、进展时间线 | OC Work `work_task_lease` / `work_task_lease_event` | 令牌只存哈希；不保存 Agent 的对话、终端或文件 |
| 可领提供记录、派发暂停、Agent 可达性 | OC Work `work_task_offer` / `work_dispatch_control` / `work_agent_presence` | 唤醒方式与实测响应时间由 Agent 的调用得出 |
| Agent 的会话、对话、终端、文件与用量 | Agent 自己 | 否 |
| principal Message 与收件 disposition | OC `message` / `message_disposition` | 原始业务事实不复制，只保存有界摘要与 ref |
| Resident Provider 能力与自动化记录 | OC `resident_report` | 仅保存宿主上报的有界 Provider/Automation/Run/Connection 快照与 freshness；宿主仍是实时状态 authority，OC 不运行、不触发这些自动化 |

`state/oc.db` 的共享 SQLite schema 不允许模块绕过 Repository join 私有表。租约表通过 `work_board` 与
`work_task` 外键约束作用域；`(task_id, is_open)` 唯一约束保证每个 Task 至多一份未结束的租约。
Agent 的用量归 Agent 厂商；OC Usage 只保存自己的事件/聚合与采集进度，不能宣称全源 exactly-once。

以下旧表仍由 `oc_app/platform/persistence/object_db.py` 与 `oc_app/bootstrap/retired_schemas.py` 建立，
但没有代码读写：`task_session_binding`、`automation_attempt_binding`、`automation_runner`、`automation_lane`、
`project_automation_policy`、`hand_host_link`。迁移台账只追加，删除这些表需要新的删除迁移，并须创始人确认；
旧数据不迁移。

Account/Authorization/Team/Usage/Work 共用 `oc.object-db` 物理资源，但 owner 边界、Repository 与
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
不可覆写；Task、租约、健康与外部内容仍必须回各 owner 查询。Message 只按 principal 寻址，
不保存 agent/session handler 或对话正文。

Resident 的 Agent Reported 账本同样不是宿主执行状态 authority。Provider 与 reporter principal 通过部署配置
绑定，宿主只经四个 report MCP Tool 追加有界观察；每个目标以单调 sequence 和 idempotency key 去重。查询投影
必须携带 freshness，过期后显示 stale 而不是猜测实时状态。能力变化低频，允许由宿主按日对账并在变化时提前上报；
凭据、执行输出和会话正文不得进入该账本。具有公开管理 API 的 Provider 也只能经 provider-neutral
[Adapter](../glossary.md#adapter)
投影，不回写这份观察账本形成双主。

人对执行中 Task 的控制（停止、暂停、恢复、改方向）和问答都写在租约文档与时间线里，Agent 在下一次调用
OC 时读到。OC 不保存执行现场：没有终端、文件、diff 或完整对话的副本。Message 摘要与 ref 不能升级为
第二份执行事实。

代码锚点：`oc_app/platform/persistence/object_db.py:1`、`oc_app/modules/work/adapters/objectdb_leases.py:1`、
`oc_app/bootstrap/retired_schemas.py:1`、`oc_app/modules/project/adapters/task_context_storage.py:1`、
`storage/core/layout.yaml:1`。
