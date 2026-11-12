---
doc: design
title: "本机产品、账户与私有实例"
status: current
summary: "完整桌面可建立本机实例或连接已有实例；官方身份、实例授权、业务 Project、执行目录和存储根分别持有自己的状态。"
canon_ref: delivery
last_reconciled: "2026-11-12"
---

# 本机产品、账户与私有实例

术语：[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、
[Hand](../glossary.md#hand)、[Object DB](../glossary.md#object-db)、
[Storage Catalog](../glossary.md#storage-catalog)。

## 1. 本机产品的实际含义

桌面包携带完整界面和原生业务 runtime，可以建立此电脑上的 OC，
也可以仅连接已有实例。前者的业务正文和 SQLite 在用户本机实例根；
后者的数据留在远端实例，本地保存连接和设备会话。
本机运行不意味着无需首次联网身份验证，也不意味着供应商模型离线可用。

原生组合不要求 Docker、OpenViking、WSL 或云电脑来运行基础本机实例。
Agent 接入和独立 Autopilot 有各自平台条件，不能把本机业务 runtime 的依赖结论套到它们身上。
准确发布状态见[交付分档](delivery.md)，不能从“可构建”写成“用户现可下载”。

## 2. 五个边界

| 对象 | 拥有什么 | 不等于 |
|---|---|---|
| 官方 Account / Home | 经身份验证的官方账号、实例认领、方案、激活与组件偏好 | 私有业务用户表、Project 内容或可任意登录所有实例的万能 token |
| 私有实例 Account | 实例自己的用户、凭据、设备会话和授权关系 | 官方 Home session |
| Project | 业务关联、上下文与访问范围 | 某台机器上的文件夹；Task 也可没有 Project |
| 执行 Workspace | 某机器上报的根、指纹、绑定证据及 Project 选定路由 | 账户、整个 Storage 或自动备份范围 |
| Storage | 实例受管路径、SQL、正文和恢复材料的物理保管 | 业务授权或供应商 Home |

官方 Home 的 UI 可能用 Workspace 指代用户工作面；它不是 Project 模块的
机器执行目录实体。目录观察可未绑定；可信绑定需同机器/根的 Project Binding 回执。

## 3. 登录、认领与方案

官方 identity 接入 WorkOS，Home state 独立保存官方记录。
实例通过公钥绑定的 challenge/claim 完成认领；短期 handoff 同时绑定
account、instance id、公钥指纹、callback origin 和 nonce。
实例验证后签发自己的会话；桌面再经回环/PKCE 设备授权取得该实例的 `app_session`，
由 safeStorage 保存并由主进程附加到请求。

方案激活也与实例身份绑定；Home billing 当前是明确标为 preview 的模拟 checkout/event，
不能描述成真实支付通道已经可收款。组件偏好、激活状态和业务权限分别判定，
不因一个 UI 开关自动装入所有 Provider 或授予外部模型额度。

## 4. 数据留存与可用边界

默认卸载保留实例数据；明确确认并选择删除才清除。
本机原生 backup ZIP 包含配置、业务数据和机器秘密，不加密且默认同盘；
官方 Home backup 是另一份状态备份，会剔除 session/native grant，并仅恢复到空状态目录。
两者都不自动保存供应商会话、工作仓库或独立 Autopilot 状态。

没有官方在线发布回执、真实身份/支付现场或真人验收证据时，分别标记未证实，
不从 fixture、模拟 checkout、source metadata 或 CI 定义推断。

代码锚点：`desktop/runtime.py:1`、`frontend/client/host/main.cjs:1`、
`deployment/native/services.py:1`、`deployment/native/lifecycle.py:1`、
`official/identity/src/home/repository.ts:1`、`official/identity/src/home/handoff.ts:1`、
`official/identity/src/home/billing.ts:1`、`official/identity/src/home/backup.ts:1`、
`oc_app/modules/project/domain/workspace.py:1`。
