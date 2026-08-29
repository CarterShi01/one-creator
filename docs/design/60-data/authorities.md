---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "OC Object DB 承载业务结构与最小 Runtime binding；Omnigent、Markdown/Git、Notebook、Kanboard、Prefect 与 Provider Home 各自保留 authority。"
canon_ref: data
last_reconciled: "2026-08-29"
owns: [object-db, external-authorities]
---

# Object DB 与外部 Authority

术语索引：[Role](../glossary.md#role)、[WorkItem](../glossary.md#workitem)、[owner Module](../glossary.md#owner-module)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Runtime Provider](../glossary.md#runtime-provider)、[authority](../glossary.md#authority)、[Work Unit](../glossary.md#work-unit)、[Object DB](../glossary.md#object-db)。

## 1. Object DB

`oc.object-db` 解析到 `state/oc.db`。共享 schema 为各 owner Module 提供 SQLite 表与原子更新，但表的
语义仍属于对应模块。Repository 是唯一 SQL 入口；其他模块不能因数据库相同就 join 私有表。revision、
唯一约束和 transaction 支撑 CAS 与定序，不能替代 Domain 校验。

## 2. Markdown 与 Git authority

Memory、Project 声明、Team 运营文件和 Work Unit 需要人可读、可 review、可合并和无界增长，使用 Git
管理的 Markdown/YAML/JSON。格式由 owner Adapter 解释，Storage 只托管路径与恢复。索引可重建，不是
正文 authority。

## 3. Founder Ambient

`founder-ambient` 是创始人物理现场的人工声明，只记录输入事实，不做推理、健康判定或自动写回。
Goal、Infra 等消费者可以读取后形成自己的业务判断；原始记录本身不成为万能配置中心。

## 4. 外部 authority

Notebook 拥有知识库正文；Kanboard 拥有 Card 图；Prefect 拥有 flow 状态；Hermes 拥有 Provider-native
常驻会话、cron 与 Home；Omnigent 拥有 Agent Session、Host/Harness readiness、terminal/transcript/files、
usage 与 live status。OC 只保存 Runtime intent/binding、显式 Host link、control receipt 和业务 ref，不保存
Session live status 或正文。OC 经 Adapter 查询/命令；Schedule 通过
Provider 内网 API 访问 cron，不把 Home 挂入 OC App。Provider mirror、cache 或导出只用于性能或恢复，
不能作为常规权威读取。

多 Session flow 的 `runtime_session_orchestration` 也是 OC 业务关系：它只保存 Role 顺序、binding edge、
outcome、evidence SHA-256 与独立 WorkItem acceptance ref。step summary、review 正文、usage 明细和 transcript
不进入该表；它们分别留在 Prefect checkpoint 或 Omnigent authority。WorkItem/Project 的 cost/token 视图通过
binding 实时聚合 Omnigent 数值并携带 coverage，不形成第二份累计账本。

代码锚点：`oc_app/platform/persistence/object_db.py:1`、
`oc_app/modules/workitem/adapters/objectdb_repository.py:1`、
`oc_app/modules/memory/adapters/markdown_repository.py:1`、`founder-ambient/README.md:1`、
`oc_app/modules/work_plan/adapters/backlog.py:1`、`hands/runner/oc_runner/prefect_runtime.py:1`。
