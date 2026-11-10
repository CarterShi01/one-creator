# ContextOctopus Personal 部署 Runbook

> **2026-11-09（ADR 0150）：本文描述的 Docker Compose 交付已退役。** 现在只有一个原生运行时和两种部署形态
> （本地 / 私有云），见 [部署总览](../../deployment/README.md) 与 [终态设计](../../docs/briefs/oc-commercial-end-state-design.md)。以下内容仅作历史记录。
> 2026-11-10 起，下文中的 Omnigent、Workbench、OIDC handoff、Automation Worker 与 Prefect 也已删除
> （[ADR 0154](../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)）；原生运行时只运行 OC App，私有云另加 HTTPS edge。

状态：八服务 Personal RC 验收流程（Panel 已移除，OC App `/v1` 是唯一面向人的 API）

日期：2026-11-08

设计依据：[Local-first Personal product](../design/50-delivery/local-first-personal-product.md)

## 用户路径

用户只需要理解一个 OC 产品、一个 OC Account，以及两个动作：

```text
从官网下载 OC
  ├─ Start this OC：在当前机器建立唯一可写中心
  └─ Connect to existing OC：连接已有中心，不创建第二个脑
```

中心可以在用户电脑或用户控制的 Linux 云机器上。官网只提供下载、
更新、身份、Instance 配对和 Plan；Project、Work、文件、执行、数据库、
Workbench、备份均保留在私有 Instance。

## Linux 官网安装

发布目录必须先保持 fail-closed。只有签名 RC、官方 Registry 的全部精确
digest、公开匿名拉取检查和隔离安装验收都通过后，才更新 catalog 和
`install.sh`。

自然用户命令为：

```bash
curl -fsSLo /tmp/contextoctopus-install.sh \
  https://oc.enjoyapier.cloud/install.sh
curl -fsSLo /tmp/contextoctopus-install.sh.sha256 \
  https://oc.enjoyapier.cloud/install.sh.sha256
(cd /tmp && sha256sum -c contextoctopus-install.sh.sha256)
bash /tmp/contextoctopus-install.sh install
```

Bootstrap 只从官网读取：

- `/server/catalog.json`
- `/releases/personal/<version>/...`
- `/v2/...`

客户安装不读取 GitHub Releases、Actions artifact 或 GHCR，不依赖源码，
也不要求官网机器公开 22 端口。

## 私有 Instance 拓扑

安装器把以下八个服务作为一个事务单元：

```text
private HTTPS
    |
  Edge -- static Workspace (web build)
    |-- /v1  --> OC App -- one Account/session (oc_session cookie)/OIDC (/v1/oidc)
    |-- /mcp --> OC App -- Project/Work/Memory/policy
    `-- Workbench discovery --> Omnigent Server --> Omnigent PostgreSQL
                                 |
OC App --> Kanboard              |
   `----> Automation Worker --> Prefect Server --> Prefect PostgreSQL
```

Compose 只发布 `127.0.0.1:8787`（Edge）和 `127.0.0.1:6767`
（Workbench）。远程中心的 HTTPS Edge 只代理这两个明确入口；数据库、
OC App、Kanboard 和 Prefect 端口不得公开。除 `/api/setup` 外，`/api/*` 一律返回 404。

## 首次启动

1. 安装器验证 OC 固定签名公钥、release inventory、文件 hash 和 OCI digest。
2. 只读 doctor 检查 Linux、Docker Compose、CPU/内存、至少 5 GiB 可用磁盘、
   loopback 端口和 Compose project 冲突。
3. 本地生成数据库、OIDC、cookie、Kanboard 和 workload secrets；用户不填写。
4. 初始化持久目录和数据库 owner，启动八服务并等待健康探针。
5. 使用官方 OC Account claim 第一个 Owner；正常用户只经历一次登录。
6. OC App（issuer `<origin>/v1/oidc`）用同一主体向 Omnigent 完成 OIDC + PKCE handoff，不出现第二套账号。

基础版使用本地文件内容存储和文本搜索。首次启动没有模型、embedding、
向量维度或 OpenViking 配置。Hermes 不属于发布内容。

## 运维命令

安装器内置同一生命周期 CLI；以下命令默认只展示计划，写操作必须加
`--apply`：

```bash
contextoctopus-installer status --instance-root /opt/contextoctopus --json
contextoctopus-installer diagnostics --instance-root /opt/contextoctopus --json
contextoctopus-installer backup --instance-root /opt/contextoctopus --apply
contextoctopus-installer restore --instance-root /opt/contextoctopus \
  --backup-evidence /opt/contextoctopus/state/receipts/snapshot-<id>.json --apply
contextoctopus-installer rollback --instance-root /opt/contextoctopus
contextoctopus-installer finish-setup --instance-root /opt/contextoctopus \
  --no-open-browser --apply
contextoctopus-installer connection --target existing-server \
  --instance-root /opt/contextoctopus
```

备份会停掉并确认全部八服务退出，使用无网络、只读、drop-capability 的
OC App helper 捕获 OC、Kanboard、Omnigent、Prefect、私有配置和 Instance
identity，校验 archive 后恢复服务。恢复会校验当前 Instance/release 绑定，
原子替换完整 data root，并保留旧 root 供失败回滚。维护、回滚与恢复仍识别带 `panel` 服务/镜像的旧版已安装 release。

## 同机部署官网与个人中心

北京机器可以同时承担官方官网和一个个人中心，但两者必须具有不同的：

- Compose project；
- network；
- storage root；
- secrets；
- ingress route；
- lifecycle unit；
- backup/restore 集合。

官网平面不得存储或代理私有 Project/Work/文件/执行数据。停止、升级、恢复或
删除任一平面，不得修改另一平面。

## 旧部署与 Hermes 清理顺序

1. 枚举精确 unit、container、image、route 和 owned path；
2. 记录版本和存储大小，建立所需回滚备份；
3. 在隔离目录完成新 RC 官网安装、登录、Workspace、Workbench、Prefect 和
   整体快照恢复验收；
4. 停旧 OC/Hermes；
5. 冒烟新实例与官网；
6. 只删除已确认的旧 unit/container/image/path；
7. 复查 Lisa、StockWise、Dify、SSH bridge 等无关 workload。

禁止用名称模糊匹配或全局 Docker prune 清理。磁盘不足时，优先删除精确的
失败 build cache、可重建 staging 和已证明未引用的旧 image。

## RC 验收清单

- 八服务健康，只有两个 loopback 发布端口；
- Edge 与 OC App 权限边界不合并；浏览器只经 Edge 的 `/v1/` 访问 OC App；
- 本地内容、Project、Work、Kanboard、Workbench 和一次 Prefect flow 成功；
- 一个 OC Account 登录，Omnigent 不要求第二账号；
- 官网暂时不可用时，已建立的私有 session 仍能使用本地数据；
- stop/start、失败更新回滚、整体备份恢复通过；
- 客户 release 的所有 image ref 都指向官网 Registry 精确 digest；
- source/image/Compose/env/log/public route 不依赖 Hermes 或基础 OpenViking；
- 官网与私有中心可以独立停止和恢复；
- 无关 workload 健康且未被修改。

Windows/macOS 只有在真实签名/公证安装包和 joined-client 链路通过后，才可从
RC/preview 提升为 stable。
