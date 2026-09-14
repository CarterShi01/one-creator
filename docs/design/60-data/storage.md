---
doc: design
title: "Storage Catalog 与物理 custody"
status: current
summary: "Storage Catalog 以版本化 layout 将 store id 和 scope 参数解析到 OC_STORAGE_ROOT 下的受管路径，并统一执行边界、激活、健康、备份与恢复政策。"
canon_ref: data
last_reconciled: "2026-09-11"
owns: [storage]
---

# Storage Catalog 与物理 custody

> 当前源码 **local-implemented / production-blocked**。P0–P5/O1 的实施与最终测试见
> [统一状态](../../evidence/oc-owned-storage-final-status-2026-09-10.md)；不是线上迁移完成声明。

## 当前机制与生命周期

[StorageRuntime](../../../storage/runtime.py) 组合 Catalog、统一 SQLiteFactory/UoW、FileStore；
[bootstrap](../../../oc_app/bootstrap/storage.py) 单次配置并注册 21 条 owner migration（51 表+ledger）；Account recovery 使用追加的 `account.v2`，历史 20 条 checksum 不变。
Storage 不反向 import 业务；schema/行映射/消息 lease 仍归 owner。SQL 冷装配无 DB/网络/DDL，
显式 init/upgrade 后才允许正常连接，未知结构/版本失败关闭；没有构造时自动建库。
运行要求 Python >=3.12 且 SQLite 支持 NO_CKPT_ON_CLOSE；短连接最后关闭保留 WAL/SHM，
受控 PASSIVE/RESTART、autocheckpoint 与写入压力 admission 不等于硬磁盘 quota。
只读认证仍以 OS 只读挂载为最终边界；缺 sidecar 拒绝，不用 immutable 或可写挂载绕过。

Account/Schedule/Team/Usage 机器状态单主 SQL，独立 owner active marker 不由 schema check 代替。
带 Catalog 的 runtime.check 另外要求 `object-db` scope；Desk 要求 `context-files` 与 root identity。
恢复换 inode 不能靠复制旧 receipt 自动激活。普通 FileStore 共享读只打开预置只读锁；缺锁拒绝，
安装/import 显式初始化；native writer 不受协作锁约束。

layout v2 的 ID/物理地址保持；旧 platform JSON、Usage、suggestions、Project docs 仅恢复访问。
Team 正常文件用途仅 SQL taskset 单向导出，旧兄弟文件仍待人工保留/导入，不得整树当 cache 删除。
分类更新不篡改旧 activation digest、不自动升级生产旧 layout/authority；现有 v1 升级合同保留，
新 SQL owner 和文件 scope 必须按批准计划独立验证。人工声明/native Markdown 保留，不隐式 seed SQL。

Project/Workspace 中央写者共用 Desk quota/trash/CAS/audit 与真实 actor；Goal/Task/Memory/Notebook
经 FileStore 保留各自文本/native 接缝。文件与 SQL/审计不是跨介质原子事务，需 owner 对账。
当前无 SQL 决定独立受管附件可见性的 consumer，不空建对象表/GC；未来引入必须补 staging/ref 合同。

防回潮与全量验证入口见 [Storage README](../../../storage/README.md)。

术语索引：[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Task Context](../glossary.md#task-context)。

[Storage Catalog](../glossary.md#storage-catalog) 是逻辑存储地址簿。业务代码请求 `oc.object-db`、
`project.memory`、`memory.task-context`、`desk.files` 等 store id，并提供所需 scope；Catalog 按
`layout.yaml` 解析绝对路径。业务模块不得读取 `OC_STORAGE_ROOT` 后自行拼接子路径。

## 1. layout 合同

每个 store 声明 authority、scope、path template、backend kind/format/versioning、custody role、durability、
normal_read、secret policy 与 recovery strategy。schema 和 validator 检查 id、模板参数、路径边界、scope
闭集和策略组合。

## 2. 路径与隔离

解析结果必须位于已验证根内；principal、project 和 unit 参数经过规范化，不允许绝对路径、父目录穿越
或符号链接逃逸。Task Context 按 project/Task 隔离。Desk 是 `durable/git/desk` 下唯一的中央 founder 私有
文件夹，不按 principal 建多棵树，也不能越出该根浏览任意文件系统。Project 多文种默认位于 Desk 的
`projects/<slug>/documents/<genre>`；显式选择 project-git 后，正文只在远端已确认 workspace。

## 3. 激活与健康

生产根需 activation receipt 证明 layout version 和数据 scope 已核验。Health probe 由显式 refresh 程序
写安全收据，Cockpit 只读收据，不在请求中遍历文件树或运行 Git/SQLite doctor。缺可靠信号显示
unavailable，而不是绿色。

## 4. 备份

Git authority（包含中央 Desk 与 Task Context）、SQLite、Notebook 和 Provider Home 使用不同程序。备份必须写到根之外的故障
域，包含可校验 metadata，并通过恢复演练证明可用；文件存在不是恢复成功。

OC [Ops recovery](../../../ops/recovery/README.md) 先 GPG 加密，再向独立私密 file 或**显式 SSH**
备份仓发布普通 Git payload；默认不启用网络，HTTPS/LFS 暂 unsupported。SSH 固定专用 identity 引用和
pinned known_hosts，禁 ambient config/agent/proxy/forwarding，clone 同协议白名单与累计进程 deadline。
新 ref 使用 empty-expected lease 原子创建，不覆盖竞争写者；实际 clone/hash、解密/owner restore 分层记证据。
receipt 绑定 transport/repo/hostkey/identity定位摘要，变更需显式 restore compatibility approval。
[网络验收](../../evidence/oc-owned-storage-remote-git-2026-09-10.md) 为真实 loopback SSH，
不等于生产离机恢复；生产 remote/key/维护窗口/远端ACL与配额仍须另行批准验证。

代码锚点：`storage/core/layout.yaml:3`、`storage/core/layout.schema.json:1`、
`storage/api.py:1`、`storage/validation.py:1`、`storage/storage-ops/doctor.py:1`、
`storage/storage-ops/backup_snapshot.py:1`。
