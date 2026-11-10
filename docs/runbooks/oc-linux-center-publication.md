# Linux 中心：发行、官网入口与远程客户端验收

> **2026-11-09（ADR 0150）：本文描述的 Docker Compose 交付已退役。** 现在只有一个原生运行时和两种部署形态
> （本地 / 私有云），见 [部署总览](../../deployment/README.md) 与 [终态设计](../../docs/briefs/oc-commercial-end-state-design.md)。以下内容仅作历史记录。
> 2026-11-10 起，下文中的 Omnigent 与 Automation 镜像也已删除（[ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)）。

日期：2026-11-08。设计：[Linux 中心获取与远程客户端旅程](../design/50-delivery/linux-center-acquisition.md)。

本 runbook 交给受控部署机器执行。官网是客户唯一的下载、镜像和信任入口；GitHub/GHCR
只可作为内部源码或上游获取工具，不能出现在 launcher、`release.json`、更新或回滚链路中。
正式签名私钥只在部署机器，不能进入 GitHub secret、CI 工件、镜像或仓库。

## 交接范围

- 官网 Linux 中心卡、一条命令、固定版本下载与独立 cloud coming-soon 状态。
- `deployment/server_acquisition.py`：复用现有五文件公开验证和匿名 OCI gate，产生受控网站构建输入。
- `deployment/contextoctopus.py connection`：显示规范地址、私有登录、Owner readiness，不输出凭据。
- SSH pipe bootstrap：校验 immutable launcher，在私有 cache 持久化；恢复 `/dev/tty` 输入。
- Windows/Mac 客户端：粘贴地址后一次明确提交，复用隔离 Workspace 与既有浏览器身份。
- 本机正式发行器：构建双架构镜像、把上游依赖镜像镜像到官网 registry、用 OC 私钥签名，
  再通过受限 SSH receiver 发布静态文件。

旧 `0.1.0-rc.1` 文件已公开不代表它包含本次新增 `connection` 代码。必须从包含本次修改的获批 master
重新构建、签名并验收一个新版本；不要覆盖旧文件，也不要把旧 launcher 摘要改成新文件摘要。

## 1. 发布前检查

1. 合并并推送经过 review 的代码；部署机器拉取 master，要求 worktree clean，并记录完整 source SHA。
   GitHub Actions 只做源码合同校验，不构建、签名或发布正式产品。
2. 确认本机 `/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem`
   为当前用户所有、权限 `0600`，并已完成离线加密备份。公钥指纹必须与代码固定值一致。
3. 确认 `https://oc.enjoyapier.cloud/v2/` 返回 Distribution v2 响应；公网只允许 GET/HEAD，
   本机通过 SSH tunnel 访问 release host 的 `127.0.0.1:5000` 才能写入。
4. 当前可用官方入口是 `https://oc.enjoyapier.cloud`；品牌域名需完成其外部网络/证书条件后才能切换。
5. 现有五服务 Personal release、完整客户端静态资源与官方身份服务须按现有 release gates 验收。
   用户自己的域名由其 HTTPS edge 承接，私有服务器不需要注册到 WorkOS 作为独立公开应用；
   复用现有官方身份与私有 handoff，不新增密码、OAuth client 或共享 token。

Linux 中心至少 amd64/arm64、2 cores、5 GiB RAM、20 GiB free disk；Docker Engine 24+、
Compose 2.24+，由非 root OS 用户运行、该用户明确具有本机 Docker socket 权限。

## 2. 构建与发布 Linux 文件

先建立到官方 release host 的 registry tunnel；本机 `127.0.0.1:5500` 只转发到远端
loopback，不对公网开放写接口：

```bash
ssh -N -L 5500:127.0.0.1:5000 beijing-idea-factory
```

另一个终端执行正式本机发行器。恢复测试时间必须来自刚完成的真实恢复证据，不得用当前时间冒充：

```bash
export CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES
export CONTEXTOCTOPUS_RECOVERY_TESTED_AT=<UTC-RFC3339-from-approved-recovery-evidence>
export CONTEXTOCTOPUS_PUSH_REGISTRY=127.0.0.1:5500
deployment/official/build-official-release.sh <approved-new-version>
```

脚本会把 Edge、OC App、Omnigent、Automation 和 installer 产品镜像，
以及 Kanboard/PostgreSQL 镜像全部放到 `oc.enjoyapier.cloud/contextoctopus/...`。
基础版不构建或发布 OpenViking。脚本生成只含官网引用的 release，使用 OC 自有
Ed25519 密钥签名，并对匿名 exact-digest 拉取做验证。它默认只生成本机 retained package；
配置受限 publisher SSH 环境并显式设置 `CONTEXTOCTOPUS_PUBLISH_RELEASE_FILES=YES` 后才发布静态五文件。

发布并取得 receiver receipt 后生成官网输入：

```text
contextoctopus-server-entry-<version>/
  catalog.json
  install.sh
  verification.json
```

若任一步失败，官网仍不得开放 Linux 安装。诊断公开文件与镜像，不手工把 `status` 改成 available。
使用本机 retained package 和 receiver receipt：

```bash
python3 deployment/server_acquisition.py \
  --receipt /absolute/contextoctopus-publication-<version>.receipt.json \
  --package /absolute/contextoctopus-publication-<version>.tar.gz \
  --official-origin https://oc.enjoyapier.cloud \
  --destination /absolute/new-server-entry
```

destination 必须不存在。命令逐字节核验公开五文件及其响应策略，再匿名核验所有固定 digest 镜像。
原始 package 留在发布者 custody；用户只从官方 HTTPS 下载，不需要 GitHub 账号，也不会访问
GitHub/GHCR/Docker Hub。内部构建可从上游仓库取得第三方镜像，但在签名前必须镜像到官网 registry。

## 3. 构建官网并 staging

在包含本次网站修改的 checkout 中，用经过验证的输入构建：

```bash
OC_SERVER_DOWNLOAD_DIR=/absolute/new-server-entry \
VITE_BASE_PATH=/contextoctopus/ \
npm --prefix official/site run build
```

原生下载仍使用既有 `OC_DOWNLOAD_ARTIFACT_DIR`、descriptor 和三个精确原生文件。
不设置 `OC_SERVER_DOWNLOAD_DIR` 的源码构建只生成 unavailable 的目录和退出码 1 的 bootstrap；
这是默认保护，不是发行成功。

检查输出：

- `official/site/dist/index.html`：有 Linux 中心卡和真正的一条命令；云始终 Coming later。
- `official/site/dist/install.sh`：和 input 完全一致。
- `official/site/dist/server/catalog.json`：和 input 完全一致。
- `official/site/dist/downloads/catalog.json`：仍恰好三个 Windows/Mac 项。

Nginx unified、fallback 和 staging 都增加了精确 `/install.sh` 与 `/server/catalog.json` 路由；
必须连同新版 snippet 一起发布，不能只换 HTML。脚本和目录均 no-store、nosniff、无 SPA fallback。
已有 `/releases/personal/<version>/` custody 不变，版本文件不随官网重建而覆盖。

沿用现有 candidate sealing/staging 与明确批准的 production cutover，先独立 staging 再切换。
网站输入和所有输出须一起 seal，不能在 seal 后替换 `install.sh`。若复用 desktop candidate
组装流程，必须把经过验证的目录通过 `OC_SERVER_DOWNLOAD_DIR` 传给该网站构建环境；
不要把目录、脚本或证据塞进原生 descriptor。

## 4. Linux 实机用户旅程

在独立 amd64 与 arm64 机器分别运行；不要对维护者现有中心运行安装验收。

1. 准备非 root 用户、本机 Docker 权限和独立实例根。准备自己的域名与有效 TLS；
   现有 Caddy/Nginx upstream 指向 `127.0.0.1:8787`。
2. 从官网复制实际展示的命令，在交互式 SSH 终端执行：

   ```bash
   curl -fsSL https://oc.enjoyapier.cloud/install.sh | bash
   ```

3. 确认 pipe 下仍能输入资料索引服务配置和 HTTPS origin；API key 不回显、不进入 argv 或官网请求。
4. 确认安装过程报告 doctor、签名/镜像 gate 和 ready。安装器不修改既有反代、防火墙及其他 workload。
5. 在自己的电脑浏览器打开终端给出的 claim URL，登录、核对实例并 Claim as Owner。
6. 等终端确认 Owner 设置并显示 **OC address / Workspace / Sign in**。
7. 用终端打印的持久化 launcher 路径再次读取连接信息：

   ```bash
   bash "$HOME/.contextoctopus/installer-cache/<version>/contextoctopus-installer" \
     connection --target existing-server
   ```

   非默认实例根必须继续传 `--instance-root /absolute/root`。
   可加 `--json` 得到 `contextoctopus.viewer-connection/1`；输出不含任何 credential。

8. 中途退出 SSH 后，用同一 launcher 恢复：

   ```bash
   bash "$HOME/.contextoctopus/installer-cache/<version>/contextoctopus-installer" \
     finish-setup --target existing-server --apply --no-open-browser
   ```

   不重复创建实例。先确认原安装处于可恢复状态；过期/失败 claim 按现有 pairing 恢复流程处理。
9. 对状态、重启、备份/隔离恢复继续使用同一版本 launcher 和现有生命周期。
   数据格式改变的更新仍受 backup/restore gate 约束，bootstrap 不是绕过更新协议的自动升级器。

## 5. Windows 与两种 Mac 的远程旅程

使用包含本次 UI 修改的客户端；旧公开预览包不会因官网改动自动获得新 UI。
客户端独立签名、notarization 和发布验收继续按既有 runbook。
自有 Windows/Mac 构建机和本 Linux 发行机之间的无 GitHub 依赖正式路径见
[`oc-desktop-owned-native-release.md`](oc-desktop-owned-native-release.md)。

每个平台在没有 Docker、WSL、Agent 或 workload token 的清洁环境验收：

1. 打开客户端 → 连接已有 OC → 粘贴服务器 **OC address** → **连接并继续登录**。
2. 进入实际客户端 Workspace；浏览器/WorkOS 登录与私有成员权限仍生效。
3. 未登录不能读取业务；使用非成员身份应被拒绝，不能因地址可达就获得 Owner。
4. 用已认领 Owner 登录后完成一个真实 Project/Work 只读与受授权写操作。
5. 重开客户端恢复同一 Linux 中心；已有业务深链接和 native chrome 保留。
6. 服务器离线时显示可重试状态；本机不创建第二中心。断开或卸载客户端不停止远端中心。
7. 账户退出不停止 Linux、Agent 或 Host；Agent 接入依旧需要其独立设备授权与执行同意。

## 6. 必须做的红灯验收

- 官网 catalog 返回 HTML、404 或另一版本：命令和固定文件链接不可继续使用。
- launcher 内容改变、截断、重定向、cache 中的未知文件：非零退出，不执行 payload。
- launcher、release、更新或回滚出现 GitHub/GHCR/Docker Hub 地址：发行失败，网站不开安装。
- 非 Linux/非支持 CPU/没有交互终端：明确报错，不写主脑业务状态。
- HTTP 远端、URL 中 token/password、空 query/fragment、证书错误：不得绕过校验。
- Owner 未认领：connection 明确 required，不冒充已登录。
- 推荐云未发布：没有 checkout；自有 Linux 主机仍可正常安装。

## 本机验证与外部边界

新增合同测试覆盖公开 gate、真实 Linux shell/pipe/cache、无密钥连接卡和 viewer。
实际域名、官网 registry、新签名发行、Linux 双架构安装、Windows/Mac 与真实身份服务联调及
生产 cutover 由部署机器记录证据。只有这些证据齐备才能宣称官网端到端已开放。
