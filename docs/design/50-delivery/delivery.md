---
doc: design
title: "交付与分发架构"
status: current
summary: "原生实例、桌面客户端、Agent MCP 接入和独立 Autopilot 分开交付；Windows-first 发布有签名与原生验收门，源码不等于已发布产品。"
canon: delivery
last_reconciled: "2026-11-12"
owns: [distribution]
acceptance_questions:
  - "实例、桌面、Hand 接入与 Autopilot 分别交付什么？"
  - "Windows、Linux 与 macOS 当前分别具备什么交付证据？"
  - "安装事务怎样保护用户文件、凭据和宿主状态？"
  - "构建描述、签名候选、公开发布与真人验收怎样区分？"
  - "官方 Home、私有实例和执行 Workspace 为什么不能合并？"
---

# 交付与分发架构

术语：[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[Managed Unit](../glossary.md#managed-unit)、
[Adapter](../glossary.md#adapter)。

## 1. 四条交付边界

| 交付物 | 所属实现 | 包含 / 排除 |
|---|---|---|
| 原生 OC runtime | `deployment/native` | 自带 Python、依赖、业务原生库、Web 和实例生命周期；Linux 公网加 edge |
| OC 桌面 | `frontend/client/host` + `desktop/runtime.py` | Electron、本地完整界面、原生 runtime、设备登录；不是远端网页壳 |
| Hand bootstrap | `distribution` | MCP 注册、连接/凭据、宿主必要材料和有界文件事务；不安装供应商 Agent/模型账号 |
| OC Autopilot | `autopilot` + `deployment/official/autopilot_bundle.py` | 独立 Linux 本机驱动，携带 Omnigent；实际 Agent CLI/登录由用户提供 |

服务端不任意控制 Agent；独立 Autopilot 能启动并看护其本机会话。
不能把 Hand bootstrap 的“不启动执行器”扩成整个仓库没有执行驱动。
实例生命周期详见[实例部署](instance-deployment.md)，Agent 接入详见
[Hand 安装](hand-installation.md)，自托管详见[Linux 获取](linux-center-acquisition.md)。

## 2. Distribution 构建和安装

capability manifest 经 resolve、plan、render 生成确定性 Hand package。
包内 `bootstrap_source` 绑定来源 manifest digest、profile 和唯一 MCP ref；
package version 同时覆盖计划、渲染树、applier 与 uninstall 摘要。
ReleaseCatalog 验证外部 manifest 与 tar 内版本、来源及摘要，不能给任意旧包换标签。
这只证明静态入口闭包，不证明 live 服务、业务披露或宿主登录。

安装事务以 installed-state ledger 认领文件，拒绝覆盖未认领的已有路径；
摘要用于 payload/提交健康检查与幂等判断，不能把它说成对已认领文件任意人工修改的保护。
用户的供应商凭据、会话、普通仓库内容不因加入 OC 自动归安装器所有。
Project Binding 使用一次性 ticket、不可变 manifest 和应用回执；逻辑目标/相对路径
不能转化为服务端指定任意宿主绝对路径。回执与本地目录授权不相互代替。

## 3. 当前平台与发布证据

| 平台/层级 | 仓内可以确认 | 不能据此宣称 |
|---|---|---|
| Windows x64 | 活跃桌面 CI 与 signed-candidate matrix 只有 Windows；源码版本 `0.4.1`，NSIS 目标 | 已公开提供该版本安装器或已真人验收 |
| macOS arm64/x64 | 有构建 target、路径分支、DMG/ZIP 与签名/notarization 校验代码 | 当前有活跃 macOS CI、签名产物或正式下载；下载描述将 Mac 标为 frozen |
| Linux x86_64/arm64 | 原生 selfhost 与 Autopilot 的构建、签名、校验、安装/更新工具 | Linux 桌面包、已上线 catalog 或所有机器实测成功 |
| 仓内下载描述 | `official/site/downloads/release.json` 为 `0.2.1`、windows-first、dev-preview、unsigned，只有 win-x64 元数据 | 与当前源码同版本、文件已存在、签名完成或公网可获取 |

GitHub Releases 的本次只读查询返回空列表；它只说明该仓未查询到 release，不能排除独立发布主机的
其他交付。仓内 metadata 与 CI 定义不是公网发布回执，也不是一般用户完成安装/登录/运行的证据。

### 无凭据公开获取的实际边界

官方 acquisition origin 为 `https://oc.enjoyapier.cloud`。公开 HTTP 观察与上表源码描述分开：

| 已核实的入口 | 无凭据响应 | 能确认什么 |
|---|---|---|
| `/#downloads` | GET/HEAD 200，标题为 Private preview 的 HTML | 内测准入页可访问，不是公开下载目录 |
| `/downloads/catalog.json`、`/server/catalog.json` | GET 200，但为同一内测 HTML，非 JSON | 无法从匿名响应取得当前有效 descriptor |
| `/install.sh` | GET/HEAD 200，4232 bytes shell script | 安装脚本可读取；内嵌 Linux `0.4.1-rc.10` 两架构 URL、大小和摘要，并要求内测授权 |
| `/releases/native/0.4.1-rc.10/release.json` 及其 `.sig` | GET 200，但为内测 HTML | 无法读取/验证该坐标的发布 manifest 或签名 |
| 脚本列出的两份 Linux runtime archive | HEAD 200，但为 7097 bytes `text/html`，不是脚本声明的 archive 大小 | 不能证实匿名可下载二进制；没有下载或验签 |
| 源码 descriptor 对应的 `/downloads/oc/0.2.1/OC-0.2.1-win-x64.exe` | HEAD 404 | 该精确路径不可获取；不推断其他 Windows 版本 |

上述请求均无重定向；catalog、manifest 的 HTML 与官网准入页具有同一正文摘要，
不能把其 200 状态视为 JSON/产物可得。安装脚本内的 `0.4.1-rc.10` 是在线脚本声明，
不是已验证的正式发行版本；内测授权后的可用性、其他版本和真人安装均未证实。
检查只读小型 metadata，产物仅 HEAD；未提交准入码、携带会话或执行安装脚本。

## 4. 正式候选的门

`desktop-release-candidate.yml` 要求 master、精确源码版本和签名密钥，
构建受保护 runtime、完整前端、安装器，再验证签名及封闭字节、组装和封存站点候选。
`desktop-release-stage.yml` 消费指定成功 run 的精确 artifact，不把开发机目录当发布输入。
公开获取/native 验证与 `interactive-native-acceptance.yml` 另行绑定候选 SHA、版本、
origin 和明确人工证据窗口。自动浏览器或安装脚本成功不等于真人完成验收。

正式发布的 Windows Authenticode、macOS Developer ID/notarization 校验与开发预览是不同门；
存在相关代码不证明密钥、权限或现场验收已满足。只读公开 HTTP 不代替签名、安装或验收，
也不执行上传、外部部署和带凭据账户操作。

## 5. 客户端与身份边界

桌面界面来自安装包 `oc-app://workspace`，经 preload/主进程请求远端 `/v1`；
设备 `app_session` 由系统 safeStorage 封存，不交给 renderer，也不是 MCP Hand 凭据。
连接时校验 `/v1/server-info` 的 API contract。浏览器 Web 和桌面界面分别构建，
不能用服务器页面冒充兼容的完整原生客户端。

官方 Home 保存官方账户、实例认领和方案记录；实例保存自身账户、成员权和业务数据。
执行 Workspace 是机器目录与路由，不是上述任一账户；安装包也不自动备份执行目录。

代码锚点：`distribution/package/build_release.py:1`、`distribution/apply/transaction.py:1`、
`distribution/bundle/service.py:1`、`frontend/client/host/package.json:1`、
`frontend/client/host/main.cjs:1`、`frontend/client/host/scripts/release-gate.cjs:1`、
`official/site/downloads/release.json:1`、`official/site/src/main.js:1`、
`deployment/release_host.py:1`、`deployment/native/services.py:1`。
