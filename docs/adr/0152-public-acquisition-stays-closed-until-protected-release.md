---
id: "0152"
title: "公开安装获取默认关闭，直到受保护发行通过安全门"
status: superseded
date: 2026-11-09
decision: "OC 的 Windows、macOS 与 Linux 安装获取默认不可用。候选包可以在受控机器上构建、签名、私下传输和 mock 全链路，但官网、Official Home、/install.sh、/server/catalog.json、/releases/ 与 OCI registry 不得向匿名公网提供产品包。只有在安全扫描、加固、源码保护/包加密、平台签名与发布来源核验全部完成，并由 owner 明确批准某一不可变候选后，才可单独开启该候选的公网获取。公开官网构建不携带 source map。"
why: "当前候选安装包尚未完成安全扫描、加固和源码保护；把能运行的候选等同于可公开发行会泄露产品字节乃至源码。端到端工程验证不需要把候选变成匿名公网下载，二者必须拆开。"
design_refs: [interfaces, operations, security]
deciders: [founder, architect]
tags: [release, acquisition, security, source-protection, official-site]
project: "one-creator"
depends_on: ["0150"]
related_to: []
supersedes: null
superseded_by: "0160"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0160](0160-preview-code-protects-only-the-website.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0152. 公开安装获取默认关闭，直到受保护发行通过安全门

> 2026-11-10 补充：owner 明确批准先恢复**受内测码保护的 Linux 内测获取**，不批准匿名产品包。
> `/install.sh` 可以匿名读取，因为它只含固定摘要和引导逻辑；运行时、清单、签名及
> `/server/catalog.json` 仍须持有官网签发的 HttpOnly 内测会话。脚本从 `/dev/tty` 隐藏读取内测码，
> 用 HTTPS 换取临时 Cookie，下载结束即删除。这是受邀内测通道，不等于本 ADR 所说的正式匿名发行，
> Windows/macOS 与完全公开下载的其余门禁不变。

> 2026-11-12 补充：owner 明确批准 Windows x64 的**受邀私有内测获取**。允许官网在
> 服务端内测码门禁之后提供一个经过产品源码清单、机器码保护、固定 SHA-256、真实 Windows
> 安装与升级金丝雀验证的不可变候选。候选必须明确显示 `Unsigned private preview`，不得要求
> 用户关闭 Defender，不得宣传为签名候选版或稳定版。Windows Authenticode 仍是取消内测门禁、
> 进入匿名正式发行的必要条件；macOS 继续不可用。

## 决策

开发完成、运行通过和允许匿名下载是三个不同状态。当前只允许前两者：

| 表面 | 默认生产状态 |
| --- | --- |
| 官网 Windows 下载 | 仅允许内测码会话获取一个 owner 明确批准、机器码保护且固定摘要的 x64 内测候选 |
| 官网 macOS 下载 | 显示 unavailable；不存在真实下载链接 |
| 官网 Linux server 安装 | 仅在通过官网内测码后显示受控的一行命令 |
| `/install.sh` | 可匿名读取无产品字节的引导脚本；执行时必须验证内测码 |
| `/server/catalog.json`、`/releases/native/**` | 仅签名内测会话可取；匿名请求不得获得产品元数据或字节 |
| `/releases` 其他路径 | 404；接收暂存区永不公开 |
| Official Home install options | 仅指向已签名、已保护、不可变且通过来源复核的 Linux 内测发行 |
| OCI registry | 只允许发布机 loopback 使用，不作为用户获取通道 |
| 官网 JavaScript source map | 不生成、不部署 |
| 用户运行包 source map | OC 与上游依赖均剔除；整包发布门禁拒绝外部及内嵌 map |

本地及受控 VPS 可以用固定本地文件、fixture、mock origin 或受邀内测通道演练安装、认领、连接、
备份恢复和升级。内测结果不得写成“匿名公网正式发行已完成”。

## 重新开放的门

每个要公开的不可变候选都必须同时具备：

1. 安全扫描和问题处置回执；
2. 运行时与安装器加固回执；
3. owner 认可的源码保护/包加密方案及验证回执；
4. Windows Authenticode、macOS Developer ID + notarization，以及 Linux 签名清单；
5. 从发布来源到官网下载字节的闭环 hash/provenance；
6. owner 对该版本的明确公开批准。

开启必须是一次独立代码与运维变更，不能因为文件已上传、Home 已有坐标或测试需要而
自动发生。关闭状态仍允许官网、账户与已部署的私有 OC 正常工作。

## 后果

- 发布接收器和签名候选可以继续演练；受邀 Linux 内测必须走真实官网字节，公开匿名重下载仍不是当前验收手段。
- 官网重设计可以上线；通过内测码的用户只看到真实可用性，不会看到不可执行的安装承诺。
- 中心 OC 的当前端到端验证使用本机受控包完成，Windows 客户端连接测试使用 mock
  acquisition 或已安装测试构件完成。
