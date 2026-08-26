---
doc: design
title: "数据、存储与权威"
status: current
summary: "业务 owner 解释事实，Storage Catalog 解释物理 custody；Object DB、Git 文本、普通目录与外部 Provider authority 按增长、事务和恢复需求分别托管。"
canon: data
last_reconciled: "2026-08-26"
acceptance_questions:
  - "业务 authority 与物理 Storage custody 有什么区别？"
  - "Storage Catalog 如何把逻辑 store 映射到 scope、介质和恢复策略？"
  - "哪些事实进入 Object DB，哪些保留为 Git 文本或普通文件？"
  - "外部 authority、cache、projection 和 recovery evidence 为什么不是第二份 truth？"
  - "备份、激活与恢复怎样避免空目录或陈旧副本被误认为可用数据？"
---

# 数据、存储与权威

术语索引：[owner Module](../glossary.md#owner-module)、[WorkItem](../glossary.md#workitem)、[Work Unit](../glossary.md#work-unit)、[Object DB](../glossary.md#object-db)。

数据设计先回答“谁有权解释”，再回答“字节放在哪里”。[authority](../glossary.md#authority) 属于业务
owner 或外部系统；[Storage Catalog](../glossary.md#storage-catalog) 只管理逻辑地址、介质、scope、custody、
durability 和 recovery。把二者分开，才能在不改变业务语义的情况下迁移介质。

## 1. 四类介质

| 介质 | 适合 | 示例 |
|---|---|---|
| Object DB / SQLite | 有界结构、关系、revision、原子更新 | Goal、Project、WorkItem、Activity、Audit |
| Git 管理文本/文件 | 人可审查、增长无界、需要版本与合并 | Memory、项目声明、Work Unit、Team 运营文件 |
| 普通受管目录 | 大文件或高频个人文件 | Desk |
| Provider-native storage | 外部系统解释和升级的状态 | Hermes Home、Kanboard、Prefect、Notebook |

## 2. 非 authority 数据

Cockpit Snapshot 是接收者投影；Activity 是现场观测；`derived/` 可重建；`cache/` 可丢弃；recovery
export 和 snapshot 只在恢复程序中使用。它们即使内容更新，也不能绕开 owner Module 成为正常读取路径。

## 3. 恢复原则

配置了 `OC_STORAGE_ROOT` 只证明选中了路径，不证明数据已激活。activation receipt 绑定 layout version
和 scope；备份目标必须在故障域外；SQLite 用一致性 backup/export，Git authority 用 push，Provider Home
按 Provider 政策备份。恢复后需重新运行 layout、authority 和业务校验。

代码锚点：`storage/core/layout.yaml:3`、`storage/api.py:1`、
`storage/activation.py:1`、`storage/sqlite_backup.py:1`、
`oc_app/platform/persistence/object_db.py:1`。
