---
doc: design
title: "Object DB 与外部 Authority"
status: current
summary: "单实例 Object DB 由模块分别解释，业务正文在 local 树；官方 Home、机器执行目录和 Agent 会话保留各自权威，投影或收据不复制控制权。"
canon_ref: data
last_reconciled: "2026-11-12"
owns: [object-db, external-authorities]
---

# Object DB 与外部 Authority

术语：[authority](../glossary.md#authority)、[Object DB](../glossary.md#object-db)、
[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、
[projection](../glossary.md#projection)、[Task Context](../glossary.md#task-context)、
[principal](../glossary.md#principal)。

## 1. 同一个数据库，不是同一个 owner

`oc.object-db` 定位单实例 SQLite。bootstrap 注册各 owner schema，显式初始化/升级，
启动检查版本及激活；冷构造不隐式建库。schema 中存在某表只证明持久格式，
不自动成为运行时公开业务能力。

| 事实 | 当前解释者 | 主要存放 |
|---|---|---|
| Project 元数据、绑定和执行路由 | Project | Object DB |
| Task、依赖、分配、评论、计划、租约/时间线/presence | Work | Object DB |
| 私有用户、凭据、设备会话与身份关联 | Account | Object DB |
| Tenant、资源 scope、成员、能力授予与访问修订 | Authorization | Object DB |
| Message 与投递/outbox、Information 记录 | 各自业务模块和消息基础能力 | Object DB |
| Team 设置/用量、Resident 上报、Reconciliation 状态 | 各所属模块 | Object DB 或各自声明持久面 |
| Project/Task 正文与文件版本 | Project、Work、Space 的内容适配面 | 选定 local store，不在租约 JSON 正文中 |

Repository 通过注入的 SQL factory/UoW 执行 owner 事务；
业务协调经公开面组装，不因同文件可 join 就直接改其他 owner 的私表。
Task id 是实例全局正整数，Project 为可选关联；任务上下文按 Task id 唯一定位。

## 2. Workspace 是观察和路由，不是另一份项目

WorkspaceInstance 表达机器与目录指纹，有 observed/bound、active/revoked 和时间。
ProjectWorkspace 是 Project 选定的执行机器/根指针，另有确认和路由生命周期。
Client 的 `.oc/project` 只提供本地提示；可信关联需要 Project Binding 回执证明同机器/根。
首次合格观察可建立路由，后续观察不静默切换已有路由。

当前路径 schema 接受 `/` 绝对路径，不接受 Windows 盘符路径。
“Windows 桌面可运行”不能推导“任意 Windows 执行目录都可绑定”。
执行根的源码、Git 对象和未跟踪文件仍归用户现场，不归实例 SQL 或安装器所有。

## 3. 官方与外部系统

官方 Home 用自己的 `contextoctopus.home-state/6` 保存账户、实例认领、激活、
preview checkout/event 和会话。私有实例 Account 通过有界身份 handoff 建立自己的会话与授权；
官方 account id、公钥身份与实例用户 id 不应按显示名字或 email 随意拼成一张表。
preview billing 是模拟合同，不是实际付费完成证明。

供应商 Agent/Omnigent 持有会话、模型登录、命令现场；Autopilot 持有本机配置、
schedule、held-session 状态与重试策略。OC Work 只认租约及业务写回。
上报 Provider/Automation/Connection 是带 TTL 的证据账，不是实时镜像或通用远程控制面。

## 4. 恢复与副本

历史内容对象、健康收据、安装收据和加密备份都回答特定证据问题，不替换正常业务 authority。
Object DB 备份工具校验结构、完整性和 access-scope 元数据；仅复制 DB 文件无法恢复
相应正文、运行图、机器密钥、官方 Home 或供应商会话。
文件写、审计和 SQL 之间没有通用分布式事务，错误必须保留已提交/待对账语义。

代码锚点：`oc_app/bootstrap/storage.py:1`、
`oc_app/modules/work/adapters/objectdb_store.py:1`、
`oc_app/modules/work/adapters/objectdb_leases.py:1`、
`oc_app/modules/account/adapters/sql_store.py:1`、
`oc_app/modules/project/domain/workspace.py:1`、
`oc_app/modules/project/application/workspace.py:1`、
`official/identity/src/home/repository.ts:1`、`storage/sqlite_backup.py:1`。
