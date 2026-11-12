---
doc: design
title: "Hand 安装、升级与卸载"
status: current
summary: "Agent MCP 接入、桌面安装与 Autopilot 安装是独立事务；宿主登记、凭据、文件认领和执行就绪分别留证。"
canon_ref: delivery
last_reconciled: "2026-11-12"
owns: [hand-installation]
---

# Hand 安装、升级与卸载

术语：[Hand](../glossary.md#hand)、[Adapter](../glossary.md#adapter)、
[Role](../glossary.md#role)、[principal](../glossary.md#principal)、
[authority](../glossary.md#authority)、[Managed Unit](../glossary.md#managed-unit)。

## 1. 不混淆三种安装

OC 桌面安装器交付客户端和本机 runtime；连接已有实例时不建立第二份业务数据。
Hand bootstrap 只让用户已有的 Agent 接入该实例 MCP，不安装供应商 CLI、登录或模型。
Autopilot 是另一个 Linux 驱动包，携带本机 Omnigent、轮询 Work 并驱动已有 Agent；
它不是桌面默认附送的一份远程执行开关。

## 2. 接入与状态

`oc enroll --agent claude/codex/...` 经过实例选择/授权、Client 状态、MCP 登记和
`initialize/tools/list` 验证。授权未完成时写 waiting-approval 收据；
能连代理但宿主仍需外部登记时写 partial，不谎报 ready。
Claude/Codex 的原生登记与其他 MCP 宿主的外部登记能力不同，见
[Agent 目录](../40-runtime/agent-adapters.md)。

Client 可变状态默认在用户 `.oc/client` 或 `OC_CLIENT_HOME`，
包括连接、独立凭据、installed-state、Project Binding 事务和回执。
MCP Hand、人类桌面 `app_session` 与 client-device 凭据不能互用；
退出桌面连接不等于吊销所有 Hand，Hand 授权也不等于获得其他用户数据。

Windows Hand 的 `oc.ps1` 要求 WSL 并把 MCP/凭据留在 WSL，再登记宿主桥。
Windows 原生桌面/实例无须 WSL，二者的 prerequisites 和状态不能共用一个“已安装”灯。

## 3. 文件事务与升级

确定性包携带 payload、摘要、applier 和离线 uninstall。
package applier 支持 prepare/commit/rollback：先备份将替换和清除的受管路径、
保存 pending 收据，健康校验后提交 installed-state；中断后可按收据恢复。
同版本且文件摘要健康时可 noop。

已有但未认领的文件阻止安装；对已经认领的文件，当前实现并不普遍拒绝用户修改后的覆盖。
因此 ledger 是安装所有权清单，不是对目录中每一份人工编辑的冲突保护器。
payload 摘要保护下载/准备内容，也不是供应商运行状态证明。

宿主原生 MCP registry 由专用登记器操作。Codex 使用其原生 MCP 入口；
Claude 的目标还声明 plugin/lifecycle 能力。包内的 bootstrap 来源固定静态接入，
业务上下文和权限仍由在线 MCP 决定。

## 4. Workspace 与卸载

Project Binding 先取得 ticket/manifest，在本地选择机器目录并应用，回执证明同机器/根；
`oc workspace observe` 优先识别本地绑定，否则 Git root，否则当前目录。
观察请求带机器身份和根指纹，不上传整个源码树，也不使该目录成为 OC Storage。
关联可信度和固定执行路由由 Project 模块判定。

卸载根据 ledger、目标声明的 runtime paths 与受管规则块工作，
普通项目源码和供应商会话不是安装器认领的内容。
但声明为独占的受管目录会整体回收，不应在其中存放用户自有文件。
uninstall、吊销凭据、停止本机实例和删除业务数据是四件不同的事。
原生实例卸载默认保留数据；本地 ZIP 也不包含任意执行目录。

代码锚点：`distribution/client/enrollment.py:1`、
`distribution/client/state/layout.py:1`、`distribution/client/mcp_registration.py:1`、
`distribution/apply/package_applier.py:1`、`distribution/apply/uninstall.py:1`、
`distribution/client/workspace_observation.py:1`、
`distribution/targets/claude-code.yaml:1`、`distribution/targets/codex.yaml:1`、
`distribution/tests/selftest_uninstall.py:1`。
