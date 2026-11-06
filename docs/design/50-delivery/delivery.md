---
doc: design
title: "交付与分发架构"
status: current
summary: "Deployment 维护私有实例；Distribution 只安装 Hand 连接 OC App 所需的静态引导物，服务端自动化不下发到客户端。"
canon: delivery
last_reconciled: "2026-11-06"
owns: [distribution]
acceptance_questions:
  - "Deployment 与 Distribution 如何分工；Distribution 会安装和排除哪些材料？"
  - "不同外部 Agent 怎样得到同一 OC App MCP 入口？"
  - "安装事务如何认领文件并支持 reconcile、rollback 与 uninstall？"
  - "Project Binding ticket、manifest 与 receipt 分别承担什么？"
  - "为什么服务端 Task Automation 不随 Hand bootstrap 下发？"
---

# 交付与分发架构

术语索引：[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、
[Contexture](../glossary.md#contexture)。

服务端实例安装由 [ContextOctopus 实例部署](instance-deployment.md) 认领。Deployment 负责把一套
ContextOctopus 服务及其数据根安装到本机或用户自己的服务器；Distribution 只在实例 ready 之后把 Hand
接入该实例。两者可以出现在同一个引导流程中，但不共享 owned-state 或成功收据。

Distribution 把 Claude Code、Codex 等通用 Agent Client 连接到 OC App 的 live MCP endpoint。它只管理
宿主无法在线获得的 MCP 注册、宿主确实需要的 bootstrap manifest 和必要 lifecycle hook，不打包业务
Role、Profile、Task 状态或服务端执行器。Codex 直接写官方原生 MCP registry；OC 的五个 Contexture
工具不依赖本地 plugin 或 marketplace。

```text
capability manifest → resolve → plan → render → package
                    → install / reconcile / rollback / uninstall
```

安装事务只覆盖 installed-state ledger 明确认领且摘要匹配的文件；用户配置、Provider 登录态、Session
正文和仓库文件不在清单中。Client 可变状态位于 `~/.oc/client/`，包括 connection、credential、
installed-state、Project Binding journal 和 migration receipt。

Kanboard → Prefect → Omnigent 自动执行是服务端
`automation/` 的职责，不随 Hand bootstrap 安装执行 daemon、project helper 或 machine claim service。

Project Binding 仍使用一次性 ticket、immutable manifest、唯一 applier 和 receipt；manifest 只含逻辑
target 与相对路径闭集，不允许服务端指定宿主绝对路径。

Cockpit Next 当前以同一静态发布物交付桌面 Web 与可安装移动 Web（PWA）。新增
[`desktop/`](../../../desktop/README.md) 提供独立的 Windows/macOS 桌面开发预览与统一建立/加入入口，
内部复用 Deployment/Distribution，不改变 Website、Console、Workspace 的现有页面职责。
它不是第二个业务 authority；未完成的签名、真实安装与平台验收不能由模拟测试代替。
Web 发布物采用 immutable release
目录与原子 `current` symlink；Service Worker 只缓存静态 Shell，不缓存 `/api/*`。Capacitor/iOS、
Tauri/Windows、原生签名与商店通道延期，不属于当前 release gate。`oc-next` 是候选通道；正式 `oc`
切换仍要求 Founder 显式批准并预先验证 `oc-legacy` 回退入口。

代码锚点：`distribution/plan/planner.py:1`、`distribution/render/renderer.py:1`、
`distribution/apply/transaction.py:1`、`distribution/client/mcp_bridge.py:1`、
`distribution/package/build_release.py:1`。
