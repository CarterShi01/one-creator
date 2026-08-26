---
doc: design
title: "Storage Catalog 与物理 custody"
status: current
summary: "Storage Catalog 以版本化 layout 将 store id 和 scope 参数解析到 OC_STORAGE_ROOT 下的受管路径，并统一执行边界、激活、健康、备份与恢复政策。"
canon_ref: data
last_reconciled: "2026-08-26"
owns: [storage]
---

# Storage Catalog 与物理 custody

术语索引：[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、[Work Unit](../glossary.md#work-unit)。

[Storage Catalog](../glossary.md#storage-catalog) 是逻辑存储地址簿。业务代码请求 `oc.object-db`、
`project.memory`、`work.unit`、`desk.files` 等 store id，并提供 principal/project/unit scope；Catalog 按
`layout.yaml` 解析绝对路径。业务模块不得读取 `OC_STORAGE_ROOT` 后自行拼接子路径。

## 1. layout 合同

每个 store 声明 authority、scope、path template、backend kind/format/versioning、custody role、durability、
normal_read、secret policy 与 recovery strategy。schema 和 validator 检查 id、模板参数、路径边界、scope
闭集和策略组合。

## 2. 路径与隔离

解析结果必须位于已验证根内；principal、project 和 unit 参数经过规范化，不允许绝对路径、父目录穿越
或符号链接逃逸。Desk 与 Work Unit 虽都落文件系统，分别按 principal 和 workitem 隔离。

## 3. 激活与健康

生产根需 activation receipt 证明 layout version 和数据 scope 已核验。Health probe 由显式 refresh 程序
写安全收据，Cockpit 只读收据，不在请求中遍历文件树或运行 Git/SQLite doctor。缺可靠信号显示
unavailable，而不是绿色。

## 4. 备份

Git authority、SQLite、snapshot、Notebook 和 Provider Home 使用不同程序。备份必须写到根之外的故障
域，包含可校验 metadata，并通过恢复演练证明可用；文件存在不是恢复成功。

代码锚点：`storage/core/layout.yaml:3`、`storage/core/layout.schema.json:1`、
`storage/api.py:1`、`storage/validation.py:1`、`storage/storage-ops/doctor.py:1`、
`storage/storage-ops/backup_snapshot.py:1`。
