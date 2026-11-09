---
doc: design
title: "Linux 中心获取与远程客户端旅程"
status: current
summary: "官网以一条经校验的安装命令交付 Linux 中心；桌面只粘贴 HTTPS origin 并登录，云 Marketplace 独立保持未开放。"
canon_ref: delivery
last_reconciled: "2026-11-08"
owns: [linux-center-acquisition]
---

# Linux 中心获取与远程客户端旅程

> **2026-11-09（ADR 0150）：** 交付物已从 Docker Compose 改为一个原生运行时，部署形态只有本地与私有云两种；
> 安装、更新、备份、访问地址的现行合同见 [`deployment/README.md`](../../../deployment/README.md) 与
> [终态设计](../../briefs/oc-commercial-end-state-design.md)。本页中涉及容器、镜像、Compose、外部 HTTPS 边缘和
> Marketplace 镜像的内容不再有效，待按新合同重写。

## 产品决定

一个 OC 中心，多种访问窗口。Windows/macOS 原生下载是完整客户端；Linux 下载是中心安装器，不是
第四种图形客户端。安装中心与把 Agent 接入中心必须在文案、授权、收据和成功判断上分开。

用户只需要理解：

1. **在日常电脑使用**：下载 Windows/Mac 客户端，启动本机 OC，或连接已有 OC。
2. **让中心长期在线**：在自己的 Linux 服务器执行官网的一条命令。
3. **还没有服务器**：官网显示推荐云“即将推出”，不提供未经验收的 checkout。

Linux 自部署不依赖 Marketplace 审核。已有云主机属于“自己的 Linux 服务器”，不是推荐云产品。
推荐云未来仍是用户向云商付款、实例归用户、工作数据留在私有实例；官方只保存主动认领关系。

术语索引：[Hand](../glossary.md#hand)、[Host](../glossary.md#host)。

## 官网信息架构与视觉

保留下载优先首屏、三个原生下载和免登录获取；在下载区增加低噪声的 Linux 中心跳转。
Linux 区域不是操作系统 logo 列表，而是一张“长期在线中心”卡：

- 标题 **Your center stays online. Your computer stays light.**
- 清楚标识 **Linux server · amd64 / arm64 · no desktop required**。
- 深色 terminal 展示一条可复制命令，旁边只有一个 **Copy install command** 主操作。
- 展示发行版本、可信安装器、Docker/Compose 与 HTTPS 前提；高级项可展开查看固定版本文件及 SHA-256。
- 邻卡展示 **Recommended cloud · Coming later**，不提供假购买按钮。
- Agent 接入保持单独说明，明确它不会创建新中心。

未发布、校验失败、目录接口不可用时，显示具体不可用状态，禁用复制和下载；不能用 Handbook 冒充
安装包。无 JavaScript 的页面也展示构建时的真实可用状态。运行时目录复核失败时撤掉旧命令。

## 一条命令，不是零前提

```bash
curl -fsSL https://oc.enjoyapier.cloud/install.sh | bash
```

官方域名可用后同一协议迁到品牌 origin。这个地址是**当前获批安装入口**，不是可变的发行文件；
它只引用经过批准的固定版本 URL、大小和 SHA-256。版本目录仍不可变，没有 `latest` 安装包。

薄 bootstrap 的职责：

1. 检查 Linux/CPU、curl、sha256sum、Docker/Compose、交互终端；不安装 Docker、不修改用户 shell。
2. 获取固定 HTTPS 安装器，禁止重定向，验证长度和摘要，再执行它。
3. 将校验后的安装器保存在当前用户的私有 cache；未知或变更文件直接报错。
4. 用 `/dev/tty` 恢复 pipe 场景下的交互输入，调用 `install --target existing-server`。
5. 安装器继续验证签名 Personal release 与固定 digest 的镜像，按现有 doctor/lifecycle 安装。
6. 显示持久化的安装器路径，用它运行 `connection`、`status` 和 `finish-setup`；不另造业务 CLI。

不是 `sudo curl | bash`。Docker socket 权限本身具有宿主高权限，官网明确要求用户已配置可用的
本机 Docker。bootstrap 不替用户加入 docker group，不自动开放端口。

## HTTPS 与首次使用

已有服务器可能已有反代、其他应用与防火墙。最少输入是自己的 HTTPS origin 和必要的资料索引服务配置；
模型密钥在终端隐藏输入，只进入该实例的私有配置。

用户先准备域名/批准的私网和有效 HTTPS edge，upstream 是 `127.0.0.1:8787`。现有
`ingress-plan` 提供 Caddy/Nginx review-only 片段。安装器不擅自修改已有 edge；8932 不暴露公网。
这是一条产品前提，不是通过忽略证书或绑定 `0.0.0.0:8932` 消除的“摩擦”。

云主机用户以后增加或更换域名时，不直接编辑 Compose 环境。`migrate-origin` 先要求新的
Workspace 与 Workbench origin 已经直接解析到该用户实例、具备受信任 TLS，并分别通过公开
健康探针；随后以一个操作联动私有 origin、Workbench origin 与 OC host allowlist，重建当前
签名版本并运行产品探针。任何配置、Compose 或 readiness 失败都恢复旧的规范配置和旧 origin，
并留下不含凭证的迁移回执。官网域名或官方发布机不能作为私人实例的隐式反向代理。

安装后终端给出一次性认领 URL；在 Windows/Mac 的浏览器打开，用官方身份登录，核对实例并
**Claim as Owner**。claim 在 fragment，不进入 HTTP request；它不是客户端连接凭证。
Deployment 轮询现有持钥证明协议、缓存 activation、预授权私有 Owner，返回私有登录入口。
SSH 重连通过 `finish-setup --apply --no-open-browser` 继续，不重建实例。

安装 ready、Owner 待认领、浏览器待登录是三个状态，不能把前者显示为“所有设备已授权”。

## 从 Linux 到 Windows/Mac：只携带地址

终端的完成卡和 `connection` 命令提供：

- **OC address**：规范 HTTPS origin，粘贴到客户端的唯一地址栏。
- **Workspace**：浏览器兼容入口。
- **Sign in**：私有 OC 的现有登录入口。
- **Owner setup**：complete / required；必要时提示先继续首次认领。

这些输出不包含 token、device code、exchange secret、模型 key 或 owner 密码。

桌面旅程：

1. 下载并打开 Windows/Mac 客户端，选择 **连接已有 OC**。
2. 粘贴 HTTPS origin，点击 **连接并继续登录**；该明确提交就是选择此远端的确认，不再加重复复选框。
3. 只检查可达性，保存 origin 与 viewer 身份，打开隔离的完整客户端 Workspace。
4. Workspace 使用已有 WorkOS/官方到私有 SSO；私有 Account 裁决成员关系和业务权限。
5. 下次打开恢复所选中心；离线显示可重试状态，不创建本机中心，不自动换中心。

不引入共享 API key、连接短码、自签名 TLS 绕过、`contextoctopus://...?token=...` 或静默切换远端的深链接。
账户登录不会授予 Agent workload 权限，退出官方账户不会停止 Linux 中心。
Agent 接入仍由目标机器上的 Agent执行 `/api/setup` 指引和自己的设备授权；Provider Host 执行需要独立同意。

## 官方服务器 custody 与发布

Linux 和原生安装包都由官方自有发行服务器提供，不能向最终用户暴露私有 GitHub artifact。
复用既有 `/releases/personal/<version>/` 五文件协议：publication、launcher、release archive 和两份 checksum。
官网构建只额外交付 `install.sh` 与 `/server/catalog.json`，不复制或改写已发布不可变版本。

发布入口生成器必须先证明：

- 接收收据与保留的 CI publication package 完全一致。
- 五个官方 HTTPS 文件与保留包逐字节一致，且具有现有缓存、安全头。
- installer 与全部 runtime 镜像可匿名按确切 digest 读取。

全部通过才生成可用目录与 bootstrap；没有获批输入的开发构建只生成 unavailable 状态。
目录携带 bootstrap 的摘要和大小；网站构建重新校验它，运行时页面要求与构建版本一致。
外部发布准备执行失败必须阻止后续构建/切换，不能沿用一次旧的绿色目录。

网站发布、Personal 版本发布、原生版本发布和推荐云 Marketplace 是独立 gate。新官网不要求重造原生包；
但同一网站候选的文件须一起 seal、staging、验收再切换。

## 验收

- 无登录、无 JS、手机宽度都能找到 Linux 中心入口；原生目录仍恰好三项。
- 缺发行、文件变更、错误目录、HTML fallback、私有镜像、下载重定向均拒绝安装。
- `curl | bash` 在 SSH 中仍可输入隐藏密钥和完成认领；无终端明确失败，不挂死。
- amd64/arm64 的 Linux 实机完成安装、Owner 登录、重连、状态与恢复流程。
- 已部署云实例能在新 DNS/TLS 先就绪后受控迁移 origin；失败保留旧入口，成功后客户端只携带新地址。
- Windows/Mac viewer 无 Docker/WSL/Agent 环境也能连接 Linux，权限由私有登录裁决。
- 界面可达不等于已登录；未授权、无成员关系、离线、TLS 错误均不产生新中心或 Agent 凭据。
- 云入口未开放不影响自部署；不操作其他 workload、反代或防火墙。

本机合同测试不是 Linux、Mac 或生产部署验收。实际发布与原生联调由部署机器按 runbook 执行。

代码锚点：`deployment/server_acquisition.py:1`、`deployment/contextoctopus.py:1`、
`deployment/handoff.py:1`、`official/site/scripts/server-downloads.mjs:1`、
`frontend/client/src/connection/ConnectionApplication.tsx:1`、`desktop/runtime.py:1436`。

## 调研依据

[Claude Code 官方安装说明](https://code.claude.com/docs/en/setup)支持一条 native curl 命令；
借鉴的是低摩擦获取，不是把 OC 服务端假装成不需要 Docker、网络或 Owner 授权的本机 CLI。
[Codex 官方 CLI](https://developers.openai.com/codex/cli/)是本机执行 Hand，不是中心部署器。
OC 的签名包、官方文件 custody、身份认领和安装事务以仓库现有协议为准。
