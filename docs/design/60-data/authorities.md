---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "OC Object DB 承载有界业务结构；Markdown/Git、Founder Ambient、Notebook、Kanboard、Prefect 与 Provider Home 保留各自 authority，并通过 Adapter 连接。"
canon_ref: data
last_reconciled: "2026-08-27"
owns: [object-db, external-authorities]
---

# Object DB 与外部 Authority

术语索引：[owner Module](../glossary.md#owner-module)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[authority](../glossary.md#authority)、[Work Unit](../glossary.md#work-unit)、[Object DB](../glossary.md#object-db)。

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
会话、cron 与 Home。OC 保存稳定外部 ref 和必要收据，经 Adapter 查询/命令；Schedule 通过
Provider 内网 API 访问 cron，不把 Home 挂入 OC App。Provider mirror、cache 或导出只用于性能或恢复，
不能作为常规权威读取。

代码锚点：`oc_app/platform/persistence/object_db.py:1`、
`oc_app/modules/workitem/adapters/objectdb_repository.py:1`、
`oc_app/modules/memory/adapters/markdown_repository.py:1`、`founder-ambient/README.md:1`、
`oc_app/modules/work_plan/adapters/backlog.py:1`、`runner/oc_runner/prefect_runtime.py:1`。
