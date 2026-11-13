---
id: "0159"
title: "Windows 客户端只从官网进行可验证的一键更新"
status: accepted
date: 2026-11-12
decision: "OC Windows 客户端以 oc.enjoyapier.cloud 为唯一更新源，验证产品固定的 Ed25519 发布签名、精确版本、大小、SHA-256 与 Authenticode 状态后，由用户点击升级并重启；不使用 GitHub、GHCR、Microsoft Store 或额外更新账号。"
why: "OC 是官网下载的本地或私有云产品。官网应同时承担安装包与客户端更新源，中心 OC 不是软件分发服务。内测码只保护浏览器官网入口，不能成为客户端更新协议的一部分。"
deciders: [founder, architect]
tags: [windows, desktop, update, official-site, security, onboarding]
project: "one-creator"
depends_on: ["0153", "0160"]
related_to: ["0155"]
design_refs: []
superseded_by: null
---

# 0159. Windows 客户端只从官网进行可验证的一键更新

## 决策

1. Windows 客户端菜单和管理页提供“检查更新 → 下载更新 → 升级并重启”；不会静默安装。
2. 唯一更新源是官网的 `/downloads/release.json`、`.sig` 与版本化安装包路径。客户端内置发布公钥，拒绝重定向、变更字节和非精确元数据。
3. 官网首页在内测期可以保留一次浏览器内测码门禁，但机器下载接口不继承该门禁。客户端既不索取、保存也不传递内测码或下载 Cookie；它直接通过 HTTPS 获取固定路径的清单、签名和安装包。
4. `dev-preview` 可接收明确标注的未签名包；`release-candidate` 和 `stable` 强制 Authenticode 有效。三个通道使用同一公开更新协议，内测门的启停不会改变客户端。
5. 日常 Station Agent 可以只连接中心 OC；Station 本地 OC 作为按需启动的 Windows canary，专门覆盖首次安装、本地数据、后台生命周期、升级与故障恢复。
6. 更新远程连接客户端时保留中心 OC 登录和连接；更新本地 OC 时先停止本机 Instance，安装后由客户端启动流程恢复。用户数据不属于安装目录，不随更新覆盖。

## 后果

- 官网与发布机是软件分发面；用户的中心 OC 仍只承载其 Workspace 与 Agent 接入，两者不耦合。
- 第一份带更新器的客户端仍需通过官网手动安装；从该版本开始，后续版本可以在客户端内一键升级。
- 内测未签名是明确的临时例外。正式匿名发布仍需 Windows 代码签名，不因具备更新器而降低 ADR 0152 的门槛。
- 自动回滚继续先由 Windows Field Lab canary 验证；用户客户端在失败时写入本地有限回执，并尝试重新打开仍然有效的 OC，不上传凭证或数据。
