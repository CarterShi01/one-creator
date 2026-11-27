---
title: 私有云部署（BYOC）
status: current
audience: user
last_reviewed: 2026-11-26
---

# 在自己的云机器运行 OC

BYOC 部署的是**完整私有 OC 实例**，数据保存在你管理的机器；不是本机 Agent 托管，
不是官方代购或默认代运维，也不意味着官方账号已替你登录实例。
本页描述已有 native 能力与官网向导；不宣称腾讯云、阿里云、百度云的真实网络、
IP 证书或迁移已经通过验收。

## 两条路径

1. **已有机器（主线）：**打开官网「获取 OC → 装在你自己的服务器上」
   `/#linux-headless`，选择机器所在云商、受支持的 Linux CPU 目标和公网地址。
   官网分别链接[腾讯云 CVM](https://cloud.tencent.com/document/product/213)、
   [阿里云 ECS](https://help.aliyun.com/zh/ecs/)、
   [百度智能云 BCC](https://cloud.baidu.com/doc/BCC/index.html)官方准备指南。
   选其他云商也使用同一个 native 安装合同。
2. **云厂商部署模板（后续）：**当前没有已发布的一键模板、市场镜像、云 API 或
   自动购买入口。先在自己的云账号按官方指南准备机器，再返回主线。
   不向 OC 提供云主账号 AK/SK 或长期 SSH 私钥；登录机器由你在自己的终端完成。

## 准备机器和地址

- 仅支持本次发行目录列出的 Linux x86-64/ARM64，需 systemd 和 sudo 管理权。
  在机器核对 `uname -s; uname -m; systemctl --version`，不要对未知系统静默试装。
- 准备 curl、sha256sum、tar、xz 等原生安装依赖；磁盘要覆盖 runtime、更新暂存、
  业务数据和备份。最低启动检查不等于已给出适合你的容量保证。
- 在**云安全组和系统防火墙分别**放行入站 TCP 80/443；确认没有其他服务占用。
  不开放 8787/8443，也不要求对所有地址开放 SSH。
- 出站 HTTPS 要能访问官方发行、身份服务和证书机构；核对 DNS、时钟、云地域与
  公网访问规则。官网不替代云商的合规要求。
- 填公网 IPv4 **或**合法 DNS，不含协议、端口、路径。域名不是唯一入口；DNS 需先
  将 A 记录指向机器。此公网证书路径不支持 IPv6、私网 IP、回环、保留或组播地址。
  国际化 DNS 会规范成 IDNA ASCII。

## 新装与继续已有安装

### 1. 生成并执行经过校验的命令

确认准备条件后，向导必须先取得与网页构建时完整一致的获批 catalog。
没有可验证发行、返回 HTML、重定向或任一摘要/大小变化，就不生成新装命令。
请刷新/重查，不绕过门禁，也不把未发布状态改成成功。

把向导生成的**整个命令块**粘贴到目标机器的 Bash。它先核对 bootstrap 的
SHA-256，再 `sudo bash -s -- --host '<规范地址>'`；原生脚本继续校验固定 runtime
归档并透传参数。不要自行去掉摘要校验或改成不带 host 的裸 `curl | sudo bash`。
安装器会下载、校验、初始化、启动，再等待认领。

下载中断可重跑同一校验命令块；runtime 的 partial 归档会用于续传。
**已有实例不会因此变成新实例或自动改地址**。已有安装请选择「已安装过，继续检查
而非重装」，即使新发行目录不可用，也能继续检查、认领和连接。

### 2. 服务启动、TLS、外部可达分别确认

在服务器运行：

```bash
sudo contextoctopus status
sudo contextoctopus doctor
sudo contextoctopus address
sudo contextoctopus logs
sudo contextoctopus logs edge
```

核对 `ready`、实际 release/origin 和服务错误。从另一台电脑或网络，运行向导为
该 host 生成的 HTTPS health 检查，并确认是自己的 OC 返回成功健康响应。
正常验证证书，**不加 `-k`，不点击忽略证书警告**。进程启动、VM 内部可达或目录里
存在证书文件，都不能单独证明公网 TLS 已成功。

已有 Caddy 对公网 IPv4 使用 shortlived profile，对 DNS 使用自动 HTTPS。
所选云地域的 IP 签发、短期续签和证书信任仍需真实测试，不强制改成域名掩盖问题。
端口不通时分别查安全组、防火墙、NAT/公网地址、DNS 与端口占用；证书失败查看
edge 日志、CA 出站网络与时间。

### 3. 认领归属，不重装

保持安装终端等待，或运行：

```bash
sudo contextoctopus finish-setup
```

在日常电脑打开该终端**当前**输出的官方 `/account#claim=…` 链接。
登录目标官方账号，先比较终端安全码前缀，再确认归属；等待终端
`ready_for_login`。官网向导不接收你的认领码、令牌或机器密钥。

- 过期/中断：重新运行 `finish-setup` 取得当前链接，无需重装。
- 官方身份服务不可达：保留实例和本地数据，修复出站网络后继续。
- 已有归属：使用原 Owner 账号或有授权的账号恢复途径，不删除身份文件强行换绑。

### 4. 连接并认证客户端

向导「在 OC 应用打开」链接使用
`contextoctopus://connect?origin=<编码后的准确 HTTPS origin>`。
未安装应用时先下载，也可在客户端选择「连接已有 OC」粘贴同一个 origin。
之后完成该实例自己的设备/PKCE 登录，核对实例身份并回读数据。
浏览器入口也直接访问该 OC 的 `/v1/auth/start`。

官方账号登录或认领不是客户端实例会话。手机/其他网络必须能直接访问你的 HTTPS
实例；官网不代理私有数据，也不以旧登记当实时在线。

## 更新、备份和恢复

正常更新复用已有定时 updater 或有权限的「版本更新」入口。原有管理员命令仍可用：

```bash
sudo contextoctopus backup
sudo contextoctopus update
sudo contextoctopus status
```

先保存备份命令返回的路径、实际 release ID 与受保护的异机副本，再安排维护。
updater 使用固定官方来源和固定公钥验签，核对 manifest/archive 摘要后切换；
下载完成不等于更新成功。最后核对当前 release、ready、可信 HTTPS 和业务数据回读。

**程序回退不是数据恢复。** 匹配的 pre-update 备份存在且成功恢复，才可能证明数据
已回到升级前；不要仅凭错误提示宣称数据未变。失败先查 status、日志和更新回执，
保留归档与现场，不盲目手改 current 或降级数据库。

默认原生 ZIP 含选定 `config/data/state` 以及实例身份和秘密，**未加密且默认同盘**；
只有显式选择独立 `--key-file` 的手动备份才加密，详见下节。
SQLite 使用在线 backup，但普通文件与数据库不是全局同一时刻快照。runtime、
任意 Workspace/Git、外部 Agent/Autopilot、桌面 safeStorage 和官方账号数据不在
同一包的恢复覆盖范围，需独立备份。

当前官网向导生成的是**旧明文 ZIP 路径**，不会接收或保存你的加密密钥。
向导「恢复备份」要求输入机器上真实存在的绝对 `.zip` 路径，并再次确认已保全现状/
安排停机，才生成已安全引用路径的 `restore --archive … --confirm` 命令；
路径和破坏性确认不会保存。服务器 restore 先校验备份，再停服务、保留
`pre-restore` 旧状态并重启。校验/恢复失败时不删除归档或旧状态。
恢复后仍要检查服务、TLS、归属、项目和关键正文，不把退出码零当全部验收。

### 显式选择加密备份

不指定密钥的旧命令/旧 ZIP 保持兼容。要保护自己保存到异机的归档，可在含此功能的
native CLI 中生成独立32字节原始密钥文件，并使用同一文件创建/验证/恢复 `.ocbackup`。
这不是本机 Agent 托管，也不是把密钥交给官方云。

在服务器数据根之外准备 root 私密目录；以下为用户复核后的操作示例，每次选择新包名：

```bash
sudo install -d -m 0700 '/root/oc-backup-keys'
sudo contextoctopus backup-keygen --key-file '/root/oc-backup-keys/owner-20261126.key'
sudo contextoctopus backup --archive '/var/lib/contextoctopus/instance/backups/offsite-20261126.ocbackup' --key-file '/root/oc-backup-keys/owner-20261126.key'
sudo contextoctopus backup-verify --archive '/var/lib/contextoctopus/instance/backups/offsite-20261126.ocbackup' --key-file '/root/oc-backup-keys/owner-20261126.key'
sudo contextoctopus restore --archive '/var/lib/contextoctopus/instance/backups/offsite-20261126.ocbackup' --key-file '/root/oc-backup-keys/owner-20261126.key' --confirm
```

`backup-keygen` 只写新私密文件，返回路径/字节数但绝不打印内容，遇已有文件拒绝覆盖。
不要复用 official master key、Agent 凭据或手写口令，不打印/上传 key，不在官网粘贴它。
POSIX 工作 key 要当前操作用户所有且0600，父目录安全；服务器示例由 root 持有。
原生客户端的同名命令/`--key-file` 使用当前用户的私密文件；Windows 限受保护用户 profile 内。

实现使用版本化、流式 AES-256-GCM；先完整认证到私密临时 ZIP，再用原有 ZIP 路径/摘要门禁恢复。
错误 key、tamper、截断/追加不替换实例数据；文件名不是格式证明。
明文 ZIP 不带 `--key-file`，加密包则必须带同一 key；不要把加密包改名 `.zip` 交给明文向导。
服务器先预检再停机，正式恢复再次认证；成功后仍须实际业务回读。

密钥拒绝放入实例树，包括 `config/data/state/backups` 及链接；不要手动复制 key 到这些目录，
也不要让唯一 key 与密文只存在同一台云机器上。密文与密钥应独立异机保管并演练恢复；
丢失 key 无法恢复，官方不能重置，重新生成也不能解开旧包。
v1 ZIP 载荷上限小于64 GiB，文件内容分块读写；暂存私密明文仍占本地磁盘，清理不是安全擦除，
也不保护已被控制的主机/管理员。没有远端自动上传、云账号连接或新增调度。
显式加密服务器操作同步执行，不套旧20分钟超时；强制终止/断电可能留私密工作副本。
只另存已校验的目标密文文件，不把整个 `backups` 目录当成加密包，也不批量清空它。

**自动更新 `pre-update-*.zip` 仍是受文件权限保护的本地明文回退备份**，不会自动套用手动密钥，
不会改写旧包。不能把一次加密备份宣传成“全部备份或运行数据都已加密”。
详细边界见[可选加密备份与密钥](13-recovery.md#可选加密备份与密钥)。

迁移到第二台机器时，先隔离/停止原实例，避免同一恢复身份双活；另备兼容 runtime，
恢复成功后用显式 address 流程纠正 host，再重连设备和 Agent。
只有完成真实第二实例恢复及数据回读，才能把这次备份叫做已演练可恢复。

卸载软件可运行 `sudo contextoctopus uninstall --confirm`，默认保留数据。
官方解绑、软件卸载、实例数据删除、云磁盘销毁是不同动作，不互相冒充。

## 向导状态的边界

向导仅在当前浏览器保留云商、公网 host、CPU 目标、入口模式、所选发行（已有安装
可未知）、自报步骤、有限失败码和时间，最长 14 天；不自动探测 VM、不上传项目、
密钥、认领码或自由错误正文。进度是检查清单，不是官网检测回执。
清除进度不会修改、解绑或卸载云机器上的 OC。

**完成判据：**真实可信 HTTPS → 官方与终端确认归属 → 客户端对准该 origin 并认证/
回读 → 具备可验证的升级与异机恢复证据。浏览器测试通过不是云测试通过。

参见：[备份与恢复边界](13-recovery.md#原生实例备份与恢复)。
