---
id: "0160"
title: "内测码只保护官网页面，产品获取使用终态公开机器协议"
status: accepted
date: 2026-11-13
decision: "内测期的共享内测码只用于进入人类可见的官网页面。Linux OC、Windows 客户端与 OC Autopilot 的精确机器下载接口不继承该门禁；安装器和客户端不索取、保存或传递内测码与下载 Cookie，而是依靠 HTTPS、固定发布源、Ed25519 清单签名、精确大小与 SHA-256，正式通道再强制平台代码签名。"
why: "内测码的目的只是避免未成熟官网和候选版本被普通扫描者直接看见，不是产品账号、许可证或 DRM。把它继续传入安装器、客户端和自动更新会制造商业终态不存在的第二套凭证，并让首次安装和升级多一步且容易失效。"
deciders: [founder, architect]
tags: [release, acquisition, preview, official-site, onboarding, security]
project: "one-creator"
depends_on: ["0150", "0153", "0159"]
related_to: []
supersedes: ["0152"]
superseded_by: null
design_refs: [interfaces, operations, security]
---

# 0160. 内测码只保护官网页面

## 决策

1. 官网 `/`、`/account` 等人类浏览页面继续由临时内测码门禁保护；浏览器持有的 HttpOnly Cookie 只属于这一层。
2. 以下精确机器接口显式 `auth_request off`：桌面清单、签名与版本化安装包，Linux `install.sh`、catalog 与不可变 runtime，Autopilot 的安装器、签名清单与不可变 archive。
3. Windows 客户端必须用 `credentials: omit` 获取更新；不得提供内测码输入框、导入本机 Cookie 文件或在 Renderer、参数、环境变量、配置和日志中传递下载凭证。
4. Linux 与 Autopilot 安装器不得读取内测码或调用 `/api/preview/access`。它们直接下载，并在执行任何产品字节前验证固定来源、签名、大小和摘要。
5. 发布验收必须用无 Cookie 请求重新下载机器接口并和留存发布包逐字节对比；浏览器 Cookie 只可用于单独验收官网外层门禁。
6. `dev-preview` 仍可明确承载未签名 Windows 候选；`release-candidate` 和 `stable` 必须通过 Authenticode。公开下载并不把内测候选表述成正式版。

## 边界

- 这不是把源码公开。发行包继续只含审核过的机器码/受保护运行时，不含源码清单禁止的文件与 source map。
- Ed25519、SHA-256 和平台签名保证来源与完整性，不承担保密。付费功能以后由唯一 OC 账号和服务端权益控制，不另造下载账号。
- 未列入精确白名单的 `/downloads/**`、`/releases/**`、暂存目录和旧 OCI 路径继续 404；公开机器协议不等于开放目录浏览。

## 后果

- 用户只在进入内测官网时输入一次内测码；复制 Linux 命令、首次安装、客户端检查更新和 Autopilot 安装都不再二次验证。
- 将来下掉官网内测页只需移除浏览器门禁，不需要发布新的客户端或更改安装协议。
- 官网入口的隐藏性只降低随意扫描和未受邀浏览，真正的软件供应链安全继续由不可变发布、签名、摘要与平台签名承担。
