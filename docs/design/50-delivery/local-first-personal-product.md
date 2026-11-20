---
doc: design
title: "本机产品、账户与私有实例"
status: current
summary: "完整桌面可建立本机实例或连接已有实例；官方身份、实例授权、业务 Project、执行目录和存储根分别持有自己的状态。"
canon_ref: delivery
last_reconciled: "2026-11-20"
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

用户只有一个 OC 账号，但“你是谁、这个 OC 是谁的、这台电脑可否访问、这个 Agent 可做什么”是四种
分开的授权，各有自己的签发方和凭据，互不代替。
Client 不持有账号状态，也没有“先登录”的步骤：首屏是“本地启动 / 连接我的 OC”，认领与设备授权在
系统浏览器里完成，Client 只观察服务端结果并自动继续；按钮、本地标记或已打开的页面都不能表示某一步
已完成。认领页显示名称、位置、访问地址、版本、安全码（公钥指纹前缀）和链接有效期；设备批准页显示
目标、设备、账号和范围，并可拒绝。拒绝或浏览器登录失败会带有界原因回到 Client 的回环监听。
一个 OC 只属于认领它的那个人：Official Home 只为实例的 Owner 签发 handoff，其他账号到达时看到说明页。

方案激活也与实例身份绑定；Home billing 当前是明确标为 preview 的模拟 checkout/event，
不能描述成真实支付通道已经可收款。组件偏好、激活状态和业务权限分别判定，
不因一个 UI 开关自动装入所有 Provider 或授予外部模型额度。

## 4. 数据留存与可用边界

### 客户端原生能力与更新来源

平台合同提供桌面设置、通知、全局唤起、更新和文件拖入能力；未提供端口的旧宿主或浏览器
不显示原生控制。主进程从同一条授权资源流观察 Message，只在后台重新读取当前 owner，
对未读、仍需行动的消息发通用通知；不把正文带入系统通知，不因推送执行任何业务写入。
通知读取和点击都核对服务器、账号、修订与 epoch；关闭最后窗口可明确选择留在后台。
默认全局唤起键为 Ctrl/⌘+Shift+Space，冲突明确显示，保存失败不丢失旧绑定，退出仅注销本应用的键。

更新复用 electron-updater，来源固定为官方 HTTPS 的
`/downloads/updates/{平台}-{架构}/latest.yml`（macOS 为 `latest-mac.yml`），使用独立更新网络会话，
不附加私有实例凭据。只接受对应版本的官方不可变产物路径、大小与 SHA512。
下载和安装分开确认；保留生产签名、禁止降级及完整安装包检查，不自动安装或替用户执行命令。
更新前仅对明确属于本机且正在运行的 OC 调用现有停止流程，确认停止后才交给安装器；
恢复标记只可指向回环本机实例，下一次启动按原有入口恢复，不清除账号和业务数据。

官方构建只为已验证且可用的 stable 签名产物生成标准更新元数据；预览版、候选版或缺失产物
不获得稳定更新入口。此轮只实现元数据生成和校验，没有发布任何安装包或更新源。
Node 和浏览器模拟桥已验证控制与失败路径，不等同真实 OS 通知、全局键、签名发行或
已安装旧版本到新版本的升级证据；最新真实原生验收仍需要本地执行权限批准。

独立 Windows 升级验证入口为 `frontend/client/host` 下的
`npm run test:local-update -- --execute-isolated --electron-dist <已有 Electron 分发目录>`。
它只在明确批准的 Windows 测试环境运行，拒绝 CI/正式发行模式；使用随机独立 appId、
临时安装目录与 profile，不注册生产协议、不运行业务 runtime、不继承生产安装器 hooks，
子进程不携带签名、OC 或 CI 凭据。构建配置由 electron-builder 实际解析并通过 Node 隔离测试。
执行入口仍受原生执行授权约束，不能拿这个入口绕过已被拒绝的操作。

验证壳复用真实更新模块、electron-updater 和 NSIS：安装旧版本，经仅测试壳内的官方 URL
静态传输替身取得元数据与新版包，下载、校验、替换、重启，检查合成凭据的系统加密存储、
数据与窗口状态未变，随后仅卸载本次验证壳。使用未签名测试包，不改生产签名逻辑。
这条路径的源码、配置与隔离检查已通过 Node 测试，实际安装运行尚未获执行批准；
即使运行通过，也仅证明本地安装更新与合成状态保留，不证明官方 HTTPS、生产签名或真实业务
runtime 已验收。结果显式保留这三项未验证标记，失败保留隔离目录供排查。

拖入文件只把用户选择交给已有 Project 上传或 Space 压缩包预览，先显示目标并确认；
账号变化后旧异步读取不能借用新身份提交。普通文件不执行，目录不当作文件上传，
不支持的工作面明确提示，主进程仍拒绝外部文件导航。

代码锚点：
`frontend/client/host/lib/desktop-notifications.cjs:1`、
`frontend/client/host/lib/updater.cjs:1`、
`official/site/scripts/update-metadata.mjs:1`。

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
