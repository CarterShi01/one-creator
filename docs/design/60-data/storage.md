---
doc: design
title: "Storage Catalog 与物理 custody"
status: current
summary: "Catalog 声明受管 store 的路径与策略；当前正文由 local store 承载，原生 ZIP、POSIX owner 备份和官方 Home 备份有不同覆盖与恢复前提。"
canon_ref: data
last_reconciled: "2026-11-12"
owns: [storage]
---

# Storage Catalog 与物理 custody

术语索引：[Project](../glossary.md#project)。

术语：[Storage Catalog](../glossary.md#storage-catalog)、
[authority](../glossary.md#authority)、[Object DB](../glossary.md#object-db)、
[principal](../glossary.md#principal)、[Task Context](../glossary.md#task-context)、
[projection](../glossary.md#projection)。

## 1. Catalog 与内容根

`storage/core/layout.yaml` 的 layout version 为 2；每个 store 声明 id、authority、scope、
path、backend、custody、durability、normal-read、secret 和 recovery 策略。
Catalog 验证 scope 值和扩展后的根边界；正常用途禁止读取 `normal_read: false` 的 store。
生产 host 显式提供 `OC_STORAGE_ROOT`，不把开发 checkout 的 fallback 当生产根。

Catalog 的 `oc.object-db` 是 `state/oc.db`，`oc.runtime-graph` 是 `state/graph/runtime`。
正文组装另通过 `LocalContentConfig` 取得显式 `OC_LOCAL_CONTENT_ROOT`，
默认 `OC_STORAGE_ROOT/content`，owner 在其下 scope `content/projects`、
`content/work` 和 `content/.oc/history`。Catalog 不是一张“看到目录就可读”的授权表。

`content_store_from_env()` 当前只接受 local；非 local 直接报错。
OpenViking 的 adapter、coordination 和恢复工具是独立源码能力，
不能作为当前产品 selector 已支持多 provider、已启用向量检索或自动 fallback 的证据。

## 2. 路径、并发与平台

相对路径规范化、目录边界和 owner 的可见路径检查共同阻止越界及隐藏内部路径访问。
Project 与 Task 内容接口还要完成授权；Task 按全局 id scope，不按 Project 复制正文。
local 单文件上限为 8 MiB，搜索有节点/字节预算，并非无限递归扫描。

Windows 使用 `WindowsFileStore`，POSIX 使用文件能力实现，锁与 etag 用于并发控制。
这些是受控单机文件系统语义，不是多主机分布式 CAS。
SQLite 通过显式 schema 生命周期和激活检查启用；目录非空不等于状态 active。
文件、SQL、文件历史和审计不是一次跨介质事务，已提交但审计失败必须显式处理。

## 3. 三种备份不能混称

| 工具链 | 覆盖与前提 | 明确限制 |
|---|---|---|
| `deployment/native/lifecycle.py` | 本机/服务器实例 `config/data/state` 的 ZIP；SQLite 使用在线 backup API；恢复先停实例、逐文件校验并留 pre-restore 副本 | 含明文秘密；默认同盘；普通文件复制不保证与 DB 同时刻；不包含任意 Workspace/供应商 Home |
| `storage/owned_backup.py` + `sqlite_backup.py` | 显式 SQLite/文件 selection、manifest、结构/摘要/access-scope 检查和无覆盖恢复 | POSIX 安全文件能力；不是 Windows 原生 ZIP 的实现；不自动包含未选择资源或外部 Git 闭包 |
| `official/identity/src/home/backup.ts` | 官方 Home state，校验 state/backup checksum，剔除 sessions/nativeGrants，恢复到空仓 | 与实例分离；要求私密 POSIX 文件模式；不自动恢复外部身份服务或全部签名密钥 |

`ops/recovery` 可把受信 owner 输出加密后发布到独立私密 file/显式 SSH Git 仓；
使用固定 identity/known_hosts、受限 transport 和竞争安全的新 ref。
当前 orchestrator 的受信 handler 是显式 OC-owned recipe，
不能从存在 Provider recovery 程序推断自动覆盖所有 Provider。

## 4. 恢复成功与健康

分别验证 artifact bytes、SQLite 完整性/schema、owner/access 状态、内容读回与服务重启。
备份文件存在、加密成功、remote ref 成功和真实业务恢复是四份不同证据。
默认同盘副本不能防机器丢失；跨机器恢复还需要身份密钥、origin/证书与外部依赖核对。
不把“支持备份命令”写成已建立异机容灾或完成真人恢复演练。

Storage Health 由显式 refresh 写有界、去私密内容的收据；
请求路径只读收据，缺失/陈旧显示 unavailable/stale。
`recovery_restore_drill` 与 `derived_index` 当前没有可靠统一收据，不能推绿。

代码锚点：`storage/core/layout.yaml:1`、`storage/api.py:1`、`storage/runtime.py:1`、
`storage/providers/local/store.py:1`、`storage/providers/local/windows_files.py:1`、
`deployment/native/lifecycle.py:1`、`storage/sqlite_backup.py:1`、
`storage/owned_backup.py:1`、`ops/recovery/orchestrator.py:1`、
`official/identity/src/home/backup.ts:1`、`storage/health.py:1`。
