---
doc: runbook
title: "Partner 上机与日常操作"
status: current
summary: "Partner 用自己的 OS 与模型账号，通过一次 OC Client bootstrap 接入唯一 OC App；以后只在 Agent 内使用 OC 命令。"
last_reconciled: "2026-08-27"
---

# Partner 上机与日常操作

现行边界只有四条：Partner 使用自己的 OS account 和模型账号；每个 Hand 使用单独签发的 OC credential；
所有 Hand 连接同一个 OC App `/mcp`；业务数据可见性由 Account principal 和 owner Module 裁决。不得复制
创始人的 OAuth、OC token、Provider Home 或 `~/.oc/client/`。

## 1. 创始人准备

1. 在 Account 管理面创建或邀请 Partner，并确认账号为 active。
2. 确认 Partner 的机器能够访问 OC App 官方 HTTPS 地址或私有网络地址。
3. 只把 bootstrap 地址和 Partner 自己的登录方式交给对方，不传任何现有 credential。

如果需要新建 OS 用户，该用户不加入 `docker` 或 `sudo` 组；需要参与源码开发时使用自己的 clone/worktree，
不共用创始人的工作树。

## 2. Partner 一次接入

先安装并登录自己的 Claude Code 或 Codex，然后运行官方 bootstrap：

```bash
curl -fsSL https://<OC_APP_HOST>/v1/bootstrap/oc | sh
```

bootstrap 会交互登录 OC Account，安装 OC Client，检测本机 Hand，为 Client/Hand/Activity 分别签发
credential，并用 owned-file transaction 安装 MCP registration 与静默 Activity hook；Activity 默认启用，
Runner 默认安装但停用。短期 Account 登录 session 不会长期保存。敏感状态只写入权限受限的
`~/.oc/client/`；不要把该目录提交、共享或复制给另一个用户。

验收：

```bash
~/.local/bin/oc doctor
```

结果必须显示已检测 Hand、安装 ledger 和 OC App MCP 均可用。失败时先修网络、账号或 Hand 登录，不要用
创始人凭证绕过。

## 3. 日常入口

bootstrap 后，人在 Agent 内使用：

- `/oc`：检查、同步、修复或离开；
- `/project`：绑定一个已存在的明确 Project；
- `/adopt`：把尚无 `.oc/project` 锚的存量目录纳入 OC；
- `/runner`：授权、启停或诊断已预置的 Runner。

`oc sync/doctor/leave/project/runner` 是 Agent 和 hook 调用的本机 protocol primitive，不是另一套日常 CLI
产品。Project Binding 必须走 ticket → immutable manifest → journaled apply → receipt，不手写 `.oc/project`
或把别人的项目锚复制过来。

## 4. 回收与故障

- 撤销 Partner：先在 Account 管理面停用账号，再在其机器的 Agent 内运行 `/oc leave --all`；Client 会先
  安全摘除 owned files，再吊销本机 workload credentials。
- credential 疑似泄漏：立即撤销 Hand/session；不要只删除本地文件后继续使用同一 token。
- 安装损坏：运行 `/oc doctor`，再由 `/oc repair` 重放安装事务；未知或用户修改的文件会 fail closed。
- MCP 不可达：核对 OC App 地址和网络，不能切回已退役的 `:8930`、Brain MCP 或共享 token。

设计依据：[Hand 安装、升级与卸载](design/50-delivery/hand-installation.md)、
[交付与分发架构](design/50-delivery/delivery.md)、[安全架构](design/10-application/security.md)。
实现锚点：`distribution/cli/oc`、`distribution/client/mcp_bridge.py`、
`distribution/tests/selftest_single_facade_bootstrap.py`。
