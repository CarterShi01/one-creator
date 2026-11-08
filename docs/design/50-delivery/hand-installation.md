---
doc: design
title: "Hand 安装、升级与卸载"
status: current
summary: "下载 OC 后启动或连接主脑；Agent 按同一指引主动执行一次接入，Client/MCP 与明确批准的 Host 各自保留可恢复事务。"
canon_ref: delivery
last_reconciled: "2026-11-07"
owns: [hand-installation]
---

# Hand 安装、升级与卸载

同一个 [OC 桌面应用](../../../desktop/README.md) 只有启动主 OC 与连接已有 OC 两种身份。
它不发现、安装或托管本机 Agent；只显示指引。用户把指引交给目标机器的 Agent，由 Agent 执行本机
Client、设备授权与 [Host](../glossary.md#host) 生命周期，不另引入“机器助手”产品。

桌面优先入口见[产品流程](../../briefs/oc-desktop-first-entry-product-design.md)：
官网直接下载 → 启动自己的 OC 或连接已有 OC → Agent 根据指引主动接入。
账户、方案与组件设置由客户端打开同一个低权限 `/account` 页面；浏览器保留恢复入口，
旧 `/console`、`/app` 仅兼容跳转。Workspace 的 `/cockpit` 及业务深链接不变。
账户登录、机器接入、Agent 注册与受管执行是四个独立授权面；退出账户不停止机器或撤销 Agent。

术语索引：[Contexture](../glossary.md#contexture)。

## 1. 安装后形态

每个 OS account 先有一个 OC Client；每个 [Hand](../glossary.md#hand) 只登记同一个 `oc mcp proxy` 的 stdio invocation，
由 bridge 读取私有 credential 并连接唯一 OC App MCP endpoint。Agent 在运行时通过 Contexture
discover/open/invoke 获取能力。目标原生 command 或 plugin 只负责让宿主易于找到入口，不注入项目锚、
业务 Profile、内部拓扑或任何 Session 正文。项目上下文由 Agent 在需要时通过 MCP resource/Project Binding 主动取得。

普通 profile 仍只登记 `oc-app`。严格 Architecture/Brain profile 是另一份 release，只登记
`oc-architecture`，bridge 显式使用 `--surface architecture` 并从独立私有路径读取 endpoint/token；它不含
Runtime MCP、写能力声明或 lifecycle hook。Claude Code、Codex 等通用 target 分别发布并以同一
owned-file ledger 支持幂等安装、升级和卸载。

现行生产无界面接入流程只有一次：官方 `curl … | sh` 下载固定 endpoint 的 launcher，随后在同一 bootstrap 内登录、
安装 Client managed unit、检测 Claude Code/Codex、为各 workload 签发独立 credential、安装 target adapter。
Task 自动化由服务端 Prefect 部署负责，不向每台 Hand 安装 OC 的业务编排器。Agent 接入可明确启用
本机 Provider Host；会话生命周期和控制仍由 Provider 承重。
不要求随后配置 PATH、export Token 或再运行 Project 命令；安装器也不修改 shell profile。

## 2. 安装事务

安装先读取 release 和现有 ledger，计算 desired plan，在临时树渲染，验证文件摘要、配置语法和 MCP
registration，再提交并写收据。相同 release 重复安装是幂等操作。目标健康检查失败时不能把半成品
标为 installed。

## 3. 升级与回滚

升级按 release digest 比较差异，仅修改 owned files。提交前保存可恢复状态；新树不健康时恢复原树和
原 ledger。配置 schema 变化由显式 migration adapter 处理，不在 shell hook 中散布一次性判断。

## 4. 卸载

卸载读取 ledger，逐项确认路径仍在目标根内、仍由 OC 认领且内容符合政策，然后删除并清理空的 owned
目录。未知文件或用户改写文件 fail closed，报告冲突交给人处理。

## 5. bootstrap 之后

用户在 Agent 中运行 `/oc` 检查/升级/修复/离开 Client，运行 `/project`
绑定明确 Project，运行 `/adopt` 接管当前目录存量。Agent 调用 Client 绝对路径 primitive；人不需要知道
CLI、后台服务、journal、token 或 checkpoint 文件。旧 `oc join` 和 `/project materialize` 不存在可写
路径；无锚目录用 `/adopt`，明确已有 Project 用 `/project bind`。

Project 元数据不属于 Hand adapter。普通 target leave 不碰 `.oc/project` 或 `.oc/project.json`；只有明确
传入 `--project` 的 Project 解绑流程才处理它们。Adoption checkpoint/outbox 也不会因 adapter/managed unit
卸载而删除。

代码锚点：`distribution/apply/package_applier.py:1`、
`distribution/apply/uninstall.py:1`、
`distribution/client/mcp_bridge.py:1`、`distribution/client/managed_units.py:1`、
`distribution/tests/selftest_uninstall.py:1`。
