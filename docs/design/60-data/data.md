---
doc: design
title: "数据、存储与权威"
status: current
summary: "业务模块解释事实，Storage 管物理边界；当前产品以单实例 SQLite 和 local 正文组合，账户、Project、执行 Workspace 与外部会话不混存为同一种数据。"
canon: data
last_reconciled: "2026-11-23"
acceptance_questions:
  - "业务权威、物理 custody 和执行 Workspace 分别回答什么？"
  - "Object DB、正文树、运行图和客户端状态实际放在哪里？"
  - "官方 Home 与实例 Account 为什么不是同一份用户表？"
  - "内容版本、上报和恢复材料为什么不能代替当前业务事实？"
  - "原生备份与操作者恢复工具分别覆盖什么、不保证什么？"
---

# 数据、存储与权威

术语索引：[Project](../glossary.md#project)。

术语：[authority](../glossary.md#authority)、[owner Module](../glossary.md#owner-module)、
[Object DB](../glossary.md#object-db)、[Storage Catalog](../glossary.md#storage-catalog)、
[Task Context](../glossary.md#task-context)、[principal](../glossary.md#principal)、
[projection](../glossary.md#projection)、[Module API](../glossary.md#module-api)、
[Hand](../glossary.md#hand)。

## 1. 解释权与存放位置

业务模块决定合法状态、访问和写入；Storage 决定受管地址、文件/SQLite能力和恢复边界。
SQLite 同文件并不授予模块跨 owner 私表写入权；文件在实例根也不代表每个用户可读。
Project 是业务关联和授权范围，执行 Workspace 是机器目录/路由，
二者都不是数据库文件、官方账户或供应商会话。

当前产品组装只接受 local content。OpenViking adapter、恢复工具和操作者声明仍在仓内，
但不能据此把其配置、原生 Home 或向量数据库当成 Personal 的正常正文路径。

## 2. 当前物理基线

设 `S = OC_STORAGE_ROOT`，`C = OC_LOCAL_CONTENT_ROOT`，省略 C 时为 `S/content`：

| 数据 | 当前地址/所属者 |
|---|---|
| 单实例关系状态 | `S/state/oc.db`；Project、Work、Account、授权、消息等各自持有 schema |
| 业务空间正文 | `C/content`；这是 provider 根下面的 `content` 子树 |
| Project 内容 | `C/content/projects/{project}`；notes、resources 和 documents 由 Project 适配 |
| Task 正文 | `C/content/work/{numeric-task-id}/context`；任务可无 Project，不按用户/Project 重复一份 |
| 文件历史 | `C/content/.oc/history` 的 JSONL 记录和按摘要保存的字节 |
| 持久运行图 | Catalog 的 `oc.runtime-graph`，默认 `S/state/graph/runtime` |
| Client 状态 | 用户 `.oc/client`，不在实例数据库 |
| 官方 Home | 官方 identity 自己的版本化 state 文件，不在私有实例 DB |

原生部署把 `S` 设置为实例根的 `data/oc`。因此默认 Task 正文完整相对位置为
实例 `data/oc/content/content/work/{id}/context`；不能少算一层 `content`。
地址表只说明 custody，不绕过 owner 授权，也不保证所有 catalog store 正常可读。

## 3. 四类身份/现场不混同

官方 Home 保存官方账户、认领、激活和 preview billing；
实例 Account 保存私有用户、凭据和会话；身份 handoff 传递有界签名断言，不共享会话数据库。
桌面设备 session 经系统 safeStorage 保存；MCP Hand 和 Client device 有不同 credential kind。

执行 Workspace 保存机器/规范化路径、指纹、观察/绑定/撤销证据和选定路由。
它不复制整个工作仓库；供应商 Home、Agent 对话、Omnigent 会话及 Autopilot 本机配置
各在自己的系统。目录观察不能推导访问目录全部文件的业务权限。

## 4. 当前状态、历史与恢复材料

Work 租约和任务状态在 SQL，正文通过内容接口按需读。文件历史保存变更证据和可恢复版本，
不成为另一份访问授权。Automation reports 组件的上报带新鲜度，stale 不等于对象消失。
Catalog 标为 `normal_read: false` 的 store 只能用于其声明用途，不能作为运行时 fallback。

跨 SQL、文件、审计和外部网络不构成一笔原子事务。
租约返还、文件写后审计失败等场景需要明确 pending/committed 信号和重试对账；
不能看到 API 报错就断言文件完全没变。

## 5. 恢复责任

原生 ZIP 覆盖实例配置与数据，含秘密但不加密，默认同盘；SQLite 在线快照不让全部正文
自动获得同一时刻一致性。操作者 `owned_backup/sqlite_backup/ops.recovery` 则使用
显式 source selection、停写前提、manifest、加密和独立发布回执，各有 POSIX 限制。
两类工具不是同一个产品按钮的同义实现。

恢复要分别验证 bytes、schema/owner 状态、访问边界和业务读回；
官方 Home、外部 Provider、工作目录和桌面钥匙串需要各自恢复方案。
细节见[物理 custody](storage.md)与[事实归属](authorities.md)。

代码锚点：`storage/api.py:1`、`storage/core/layout.yaml:1`、
`oc_app/bootstrap/storage.py:1`、`oc_app/bootstrap/services.py:1`、
`oc_app/modules/work/adapters/task_context_storage.py:1`、
`oc_app/modules/project/adapters/project_files.py:1`、
`oc_app/platform/file_history.py:1`、`official/identity/src/home/repository.ts:1`。
