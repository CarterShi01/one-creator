---
doc: design
title: "ContextOctopus 实例部署"
status: current
summary: "原生实例以独立数据根运行 oc-app 与 Storage 健康收据生产者；Linux 公网放置增加 HTTPS edge 与 systemd；身份认领、更新和备份保持明确边界。"
canon_ref: delivery
last_reconciled: "2026-11-26"
owns: [instance-deployment]
acceptance_questions:
  - "本机与 Linux 公网实例实际运行哪些进程和端口？"
  - "实例身份、官方账户和实例账户分别在哪里保存？"
  - "数据根、版本目录和机器密钥怎样分开？"
  - "更新失败的回退与备份恢复有什么前提？"
  - "哪些部署工具已实现，哪些发布或现场结果尚未证明？"
---

# ContextOctopus 实例部署

术语：[Host](../glossary.md#host)、[authority](../glossary.md#authority)、
[principal](../glossary.md#principal)、[Object DB](../glossary.md#object-db)、
[Storage Catalog](../glossary.md#storage-catalog)、[Application](../glossary.md#application)。

## 1. 当前运行单元

本机桌面调用 `deployment.native` 建立/启动原生实例，不要求 Docker 或 WSL。
原生 runtime 携带 Python 3.12、锁定依赖、受保护业务库和 Web；
监督器运行 `oc-app` 与不监听端口的 `storage-health` 收据生产者；`oc-app` 默认回环
`127.0.0.1:8787`，内容为 local、业务状态为 SQLite。`storage-health` 启动后立即巡检，
之后每 15 分钟原子更新安全收据；请求线程只读收据，不执行 Git/SQLite/备份探针。
端口在初始化时固定，MCP issuer 和登录回调使用同一稳定 origin。

Linux 公网实例复用相同业务 runtime，额外运行 Caddy edge，对外 HTTPS:443，
oc-app 仍只监听回环。发布 bundle 的服务器目标为 Linux x86_64/arm64；
公网主机名必须符合配置校验，证书申请依赖实际公网、DNS/地址和可达端口。
这不是官方替用户托管服务器，也不是自动购买云资源。

### 官网 BYOC 接线

`/#linux-headless` 是用户自有云机器的主旅程，不是本机 Agent 托管入口。
已有机器主线提供腾讯云/阿里云/百度智能云的官方准备指南；另一路明确说明云厂商
模板/镜像/API 尚未发布，不索取 AK/SK 或长期 SSH 私钥。
用户确认 Linux target、准备条件和公网 IPv4/合法 IDNA DNS 后，官网先匹配完整
实时 catalog binding，再生成校验 bootstrap SHA-256 后提权的命令，显式传入
`--host`。既有 native bootstrap 的 `"$@"` 透传不变。目录缺失、HTML、重定向、
字节/签名公开验证证据不匹配均不开放新装，不伪造可用发行。

向导在浏览器本地保留有限期、自报步骤与失败码，不主动探测机器，不把自查勾选当
实时健康或归属证明。已有安装可跳过新装并在 catalog 故障时继续检查、认领和连接。
可达验证要求另一设备检查可信 HTTPS 和实际健康响应；认领复用终端的当前官方链接/
`finish-setup`；客户端 deep link 只带入规范 HTTPS origin，不代替实例登录。
更新、备份、显式恢复和改址均复用现有 native 命令，不新增 Docker/云 PaaS 控制器。
IP 证书签发/续签、云网络和异机恢复仍须测试部署机提交独立证据。

仓库 `ops/environments/core.yaml` 是另一套操作者 compose 环境，不能当用户安装规格。
其 `oc_app/runtime/compose.yaml` 当前选择 OpenViking，而产品 selector 仅接受 local；
该组合不能作为本次已验证可启动的交付配置。

## 2. 根与身份

| 内容 | 当前边界 |
|---|---|
| Windows 默认实例根 | `%LOCALAPPDATA%\OC\instance` |
| macOS 路径分支 | 用户 `Library/Application Support/OC/instance`，不构成 Mac 发布证明 |
| Linux 用户态默认根 | `XDG_DATA_HOME` 或用户 `.local/share` 下的 `oc/instance` |
| Linux system service | `/var/lib/contextoctopus/instance`，专用 `contextoctopus` 用户 |
| 原生配置 | `config/native.json` 的 placement、稳定 origin 和 Home 绑定 |
| 机器秘密 | `config/native-secrets.json` 与实例私钥；不是人类账户令牌 |
| 业务存储 | 实例 `data/oc` 作为 `OC_STORAGE_ROOT`，DB 在 `state/oc.db` |
| 版本/日志/备份 | runtime 版本目录独立于业务数据；日志在实例 `state/logs` |

官方账户通过 WorkOS 身份接入官方 Home；认领把 Home account 与实例公钥指纹绑定。
Home 签发短期、带 nonce、实例 id/指纹和 callback origin 的 handoff；
实例验证后建立自己账户/会话与授权关系。共享登录体验不意味着共享用户表或业务数据库。
停止运行和保留既有数据不需要重新认领；新的登录、认领和方案验证仍有各自外部依赖，
不能承诺任意离线状态下所有账户功能可用。

## 3. Linux 生命周期

服务器控制器维护 `/opt/contextoctopus/runtime` 的版本和原子 `current` 链接，
以 systemd 管理服务、以专用用户执行实例命令。支持 install/status/start/stop/restart、
doctor、finish-setup、address、backup/restore、update、logs 和确认后 uninstall。
默认卸载保留数据；显式 `--delete-data` 才删除私有数据。

更新读取官方 catalog，验证固定公钥签名、manifest 和 archive digest 后切换版本。
首次安装的单次系统授权会同时注册 root-owned updater、六小时错峰 timer 和受控 path
触发器。之后普通更新不再要求用户进入服务器或重复输入 sudo：管理员可以在产品的
「版本更新」页发出无参数请求，后台也会自动检查。App 只能在 service-owned inbox
写 marker，不能提交 URL、文件路径或命令；状态回执位于 root-owned 目录，不能由
公网业务进程替换。下载、校验和预备期间当前 OC 保持在线，只有原子切换与健康检查
阶段短暂重启。

启动/升级准备与版本回退有本机状态前提；失败路径会回到上一版本，并在存在对应
pre-update 备份时恢复。没有备份或恢复未成功就不能声称业务数据已回退；
也没有任意数据库降级的普遍保证。

## 4. 备份恢复的实际保证

原生 `backup` 生成 ZIP，携带 `config/data/state` 的选中内容；
SQLite 用在线 backup API，日志、监督器现场、锁和数据库 sidecar 被排除。
备份含实例身份、秘密与私有正文，**不是加密包**；默认位于实例自己的 `backups`，
不自动复制到异机，也不承诺数据库和同时变化的全部文件具有同一时刻快照。

恢复要求停止实例，验证 manifest 路径和各文件摘要后替换，原数据移到
`backups/pre-restore-*`。目录/ZIP 存在不等于恢复演练通过。
供应商 Home、独立 Autopilot、桌面 safeStorage、外部 Git 工作目录和官方 Home 账
都不因这个 ZIP 自动得到恢复。

## 5. 证据入口

- `deployment/native/state.py:1`、`deployment/native/services.py:1`。
- `deployment/native/control.py:1`、`deployment/native/supervisor.py:1`。
- `deployment/native/server.py:1`、`deployment/native/release.py:1`。
- `deployment/native/lifecycle.py:1`、`deployment/tests/test_native_runtime.py:1`。
- `official/identity/src/home/handoff.ts:1`、`deployment/instance.py:1`。

这些是实现和测试入口；公开交付、签名产物和真实安装验收按[交付分档](delivery.md)另行判定。
