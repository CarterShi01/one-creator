---
doc: design
title: "交付与分发架构"
status: current
summary: "Distribution 只安装 Hand 连接 OC App 所需的静态引导物；服务端自动化不下发到客户端。"
canon: delivery
last_reconciled: "2026-08-30"
owns: [distribution]
---

# 交付与分发架构

Distribution 把 Claude Code、Codex、Hermes 等 Hand 连接到 OC App 的 live MCP endpoint。它只管理
宿主无法在线获得的 MCP 注册、plugin/marketplace manifest 和必要 lifecycle hook，不打包业务 Role、
Profile、Task 状态或服务端执行器。

```text
capability manifest → resolve → plan → render → package
                    → install / reconcile / rollback / uninstall
```

安装事务只覆盖 installed-state ledger 明确认领且摘要匹配的文件；用户配置、Provider 登录态、Session
正文和仓库文件不在清单中。Client 可变状态位于 `~/.oc/client/`，包括 connection、credential、
installed-state、Project Binding journal 和 migration receipt。

Activity probe 可以作为独立 managed unit 安装。Kanboard → Prefect → Omnigent 自动执行是服务端
`automation/` 的职责，不随 Hand bootstrap 安装执行 daemon、project helper 或 machine claim service。

Project Binding 仍使用一次性 ticket、immutable manifest、唯一 applier 和 receipt；manifest 只含逻辑
target 与相对路径闭集，不允许服务端指定宿主绝对路径。

代码锚点：`distribution/plan/`、`distribution/render/`、`distribution/apply/`、
`distribution/client/`、`distribution/package/`。
