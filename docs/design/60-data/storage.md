---
doc: design
title: "Storage Catalog 与物理 custody"
status: current
summary: "Storage Catalog 以版本化 layout 将 store id 和 scope 参数解析到 OC_STORAGE_ROOT 下的受管路径，并统一执行边界、激活、健康、备份与恢复政策。"
canon_ref: data
last_reconciled: "2026-10-15"
owns: [storage]
---

# Storage Catalog 与物理 custody

术语索引：[Application](../glossary.md#application)、[principal](../glossary.md#principal)、
[authority](../glossary.md#authority)、[Task Context](../glossary.md#task-context)、
[Storage Catalog](../glossary.md#storage-catalog)、[Object DB](../glossary.md#object-db)、
[Capability](../glossary.md#capability)。

Storage Catalog 是逻辑存储地址簿。业务代码请求正常 store id 并提供所需 scope；Catalog 按
`storage/core/layout.yaml` 解析绝对路径。业务模块不得读取 `OC_STORAGE_ROOT` 后自行拼接子路径。

## 1. layout 合同

每个 store 声明 authority、scope、path template、backend kind/format/versioning、custody role、durability、
normal-read policy、secret policy 与 recovery strategy。schema 和 validator 检查 id、模板参数、路径边界、
scope 闭集和策略组合。

OpenViking 使用 `provider.openviking.home` 和 `provider.openviking.coordination`。原生 home 是 opaque
authority；协调目录只保存稳定锁、binding、pending 与 hash/metadata，不保存业务正文。Desk、Memory、
Task Context、Project notes/resources、Project Desk 文档和 Goal Context 通过 owner adapter 共用正文
provider。Notebook 和原生 Project Git 仍使用各自的 authority。

只供恢复的正文 store 禁止 normal read。恢复工具可在停写窗口读取这些来源并显式导入 provider；业务
请求不能把它们当作 fallback，也不能因存在恢复材料而绕过 provider readiness。

## 2. 路径、SQL 与隔离

解析结果必须位于已验证根内；principal、project 和 unit 参数经过规范化，不允许绝对路径、父目录穿越
或符号链接逃逸。Task Context 按 Project/Task 隔离。Desk 是 provider content 根下按 principal 分离的私有
逻辑树；Tenant owner/admin 没有读取其他 principal Desk 的隐式旁路。

`StorageRuntime` 组合 Catalog、SQLiteFactory/UoW 和 FileStore。owner migration 由 bootstrap 统一注册，
schema、行映射和 lease 仍归 owner。SQL 必须显式 init/upgrade 后才允许正常连接；未知结构或版本失败关闭。
模块不能绕过 Repository join 其他 owner 的私有表。

文件/provider 与 SQL/审计不是跨介质原子事务。跨介质用例必须保留 pending 状态、幂等身份和可重试对账，
不能假设两个提交会一起成功。

## 3. 激活、并发与健康

生产根需 activation receipt 证明 layout version 和数据 scope 已核验。owner active marker 不由 schema check
代替；OpenViking 还要单独验证配置、binding、readiness 与 writer coordination。

单机 OC writer 必须共用同一物理 coordination、稳定锁和 endpoint/root/key binding。锁内比较原始字节 etag
后保存并读回核验；这不是 provider 原生 CAS，也不支持多主机或绕过 OC 的 writer。unknown 结果保留 pending
并阻断冲突写入，只有具备 operator evidence 的 reconcile 才能确认 known-after 状态。

Health probe 由显式 refresh 程序写安全收据，Cockpit 只读收据，不在请求中遍历文件树或运行 Git/SQLite
doctor。缺可靠信号显示 unavailable，而不是绿色。

## 4. 容量和备份恢复

正文单文件上限为 8 MiB；目录 move/对账 manifest 上限为 4096 nodes / 64 MiB。应用 byte budget 是返回
限制，不等于 provider 网络传输预算。

Git authority、SQLite、Notebook、OpenViking 配置子树和 Provider Home 使用不同程序。备份必须写到根之外
的故障域，包含可校验 metadata，并通过恢复演练证明可用；文件存在不是恢复成功。

Object DB backup manifest schema 2 还绑定 Authorization authority state/source digest、Tenant/access revision、
各 Scope 数量、Membership 与 CapabilityAssignment 数量。verify/restore 会从备份数据库重算并比对；篡改或
Scope 元数据不一致会 fail closed。旧 schema 1 artifact 仅作为兼容恢复输入，不生成新的无 Scope 备份。

Ops recovery 先加密，再向独立私密 file 或显式 SSH 备份仓发布 Git payload。SSH 固定专用 identity 与
pinned known_hosts，禁 ambient config、agent、proxy 和 forwarding。新 ref 使用 empty-expected lease 原子
创建，不覆盖竞争写者；clone/hash、解密和 owner restore 分层记证据。

OpenViking 配置 Resource 子树恢复到不同 endpoint 和空目标；源字节、空目录及 Desk metadata/trash 完成
公开 readback 后才可激活。旧文件来源只恢复到离线 staging，当前应用使用前必须显式 reimport。

代码锚点：`storage/core/layout.yaml`、`storage/core/layout.schema.json`、`storage/api.py`、
`storage/runtime.py`、`storage/validation.py`、`storage/providers/openviking/operations.py`、
`storage/providers/openviking/recovery.py`、`ops/recovery/README.md`。
