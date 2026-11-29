---
doc: design
title: "Linux 中心获取与远程客户端旅程"
status: current
summary: "Linux 自托管具有签名 runtime、官方安装目录与 systemd 生命周期；下载入口取决于已验证 publication，远程客户端只连接受信 HTTPS origin。"
canon_ref: delivery
last_reconciled: "2026-11-20"
owns: [linux-center-acquisition]
---

# Linux 中心获取与远程客户端旅程

术语索引：[Project](../glossary.md#project)。

术语：[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)。

## 1. 可实现的获取链，不等于已上线入口

Linux server release 目标为 `linux-x86_64/linux-arm64`。
构建工具生成 deterministic archive；发布工具用固定信任公钥对应的 Ed25519 签名封闭 manifest；
`release.py website` 只从发布主机 receipt 与公网验证材料生成安装器和 server catalog。
下载器验证签名、archive 摘要、平台和安全解包边界，再把 runtime 放到版本目录。

官方 Home 只有取得完整 installer publication 才提供 existing_server 命令；
publication 为 null 时 local/server/cloud 选项均返回 unavailable。
命令形态是官方 origin 的 `/install.sh` 经 curl 交给 sudo bash；
脚本与运行包的来源校验归 release 合同，不能仅凭域名或命令文本信任任意 bytes。
Marketplace 只有配置受校验的 provider URL 才可用；没有 URL 就显示 unavailable，
不以本站代替云商授权、购买或收费。

本仓未提供一份可据此确认已在线的 Linux signed catalog。
GitHub Releases 只读查询无记录；它也不证明独立发布主机没有其他产物。
本次不执行公网安装、root 操作、云资源创建或线上可用性探测。

## 2. 服务器安装与访问

安装器使用 systemd 与专用服务用户，原生数据在 `/var/lib/contextoctopus/instance`，
runtime 在 `/opt/contextoctopus/runtime`。业务进程回环默认 `8787`；
打包的 Caddy 在公网 `443` 承接 HTTPS。公网 IP/域名和证书前提由地址校验及部署现场共同满足，
不能把本机 loopback HTTP 复制成远程访问 URL。

服务器端命令 `contextoctopus` 提供状态、诊断、启停、账户确认、地址、
备份、恢复、更新、日志与卸载。更新和恢复前提见[实例部署](instance-deployment.md)。
安装命令完成、服务活着、身份认领成功和业务 ready 是不同阶段。

命令行更新属于管理员恢复接口，不是日常 onboarding。新安装只在最开始以 sudo
建立 system service、专用用户和 443 权限；后续由 root-owned timer 自动检查，或由
已登录管理员在 OC 页面发出无参数更新请求。两条路径都只能安装固定官网 origin 与
固定发布公钥验证通过的版本，并在失败时自动回退。

## 3. 桌面/浏览器与 Agent

桌面 join 只接受无凭据、无 query/fragment 的 HTTPS origin；
HTTP 仅允许回环。桌面保存连接并通过设备授权取得该实例的 `app_session`，
主进程附加到 `/v1`，不要求远程服务器暴露本地文件根。
浏览器使用实例 Web；客户端界面则随安装包提供，两者不能互相冒充兼容版本。

Agent 的 MCP 接入单独授权；本机桌面登录不意味着 Agent 已连接。
需要持续执行时，在 Agent 所在 Linux 机器独立安装/配置 Autopilot；
它本机决定 Project 文件夹和 Agent，不把业务服务器当远程任意 shell。
原生桌面的 Windows-first 状态也不代表 Linux 提供桌面安装器。

## 4. 可核验证据

- `deployment/native/release.py:1`：签名 release 与平台检查。
- `deployment/release_host.py:1`：发布主机 receipt/manifest。
- `deployment/native/server.py:1`：systemd、用户和生命周期。
- `official/identity/src/home/install-options.ts:1`：publication 和 Marketplace 可用性。
- `official/site/scripts/server-downloads.mjs:1`：站点 server 获取材料校验。
- `desktop/runtime.py:1`、`frontend/client/host/lib/device-auth.cjs:1`：连接与设备授权。
- `deployment/tests/test_native_release.py:1`：离线合同测试，不替代公网安装验收。
