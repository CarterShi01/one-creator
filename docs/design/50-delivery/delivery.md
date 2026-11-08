---
doc: design
title: "交付与分发架构"
status: current
summary: "桌面只启动或连接主 OC；Agent 按指引主动运行 Distribution 接入 MCP 与经批准的 Host，业务自动化不下发到桌面。"
canon: delivery
last_reconciled: "2026-11-07"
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
[Contexture](../glossary.md#contexture)、[Host](../glossary.md#host)。

服务端实例安装由 [ContextOctopus 实例部署](instance-deployment.md) 认领。Deployment 负责把一套
ContextOctopus 服务及其数据根安装到本机或用户自己的服务器；Distribution 只在实例 ready 之后把 Hand
接入该实例。两者可以出现在同一个引导流程中，但不共享 owned-state 或成功收据。

官网的一条命令、Linux 中心与 Windows/Mac 远程访问的完整旅程见
[Linux 中心获取与远程客户端旅程](linux-center-acquisition.md)。云 Marketplace 独立验收，不阻塞已有服务器安装。

Distribution 把 Claude Code、Codex 等通用 Agent Client 连接到 OC App 的 live MCP endpoint。它只管理
宿主无法在线获得的 MCP 注册、宿主确实需要的 bootstrap manifest 和必要 lifecycle hook，不打包业务
Role、Profile、Task 状态或服务端执行器。Codex 直接写官方原生 MCP registry；OC 的五个 Contexture
工具不依赖本地 plugin 或 marketplace。

```text
capability manifest → resolve → plan → render → package
                    → install / reconcile / rollback / uninstall
```

Hand package 和外部 release manifest 保存同一个 `bootstrap_source`：输入 capability manifest 的
content digest、Runtime/Architecture profile 和唯一 MCP server ref；这份来源参与 immutable package
version。ReleaseCatalog 在返回新格式 artifact 前同时验证 tar digest、内外 package version、安装计划
digest 和来源闭包，不能用新 manifest 给旧 tar 换标签。构建 `--check` 仍按当前输入逐字节检查生成物。
旧 component/Hand artifact 保持兼容；新发布物须重新构建后再切换。这个来源锁只证明静态连接入口的
构建来源，不是 live accepted Graph/Profile、worker 安装证明或执行权限；Team 变化仍由在线 MCP 获取，
离线包不新增业务正文、Tree authority 或第二个 catalog。

安装事务只覆盖 installed-state ledger 明确认领且摘要匹配的文件；用户配置、Provider 登录态、Session
正文和仓库文件不在清单中。Client 可变状态位于 `~/.oc/client/`，包括 connection、credential、
installed-state、Project Binding journal 和 migration receipt。

Kanboard → Prefect → Omnigent 自动执行是服务端 `automation/` 的职责，不下发业务编排器到每台机器。
Agent 执行接入时可明确确认并安装/复用 Provider Host，承接本机执行；Host 不是新的业务权威，
也不意味着普通 MCP 接入自动获得后台执行、任意目录或历史 Session 读取权。

Project Binding 仍使用一次性 ticket、immutable manifest、唯一 applier 和 receipt；manifest 只含逻辑
target 与相对路径闭集，不允许服务端指定宿主绝对路径。

`cockpit/desktop` 是完整客户端前端主入口，`cockpit/web-next` 是浏览器/mobile/Account/setup 适配。
两者共用 `cockpit/workspace` 内核，分别构建与发布；`/cockpit?surface=desktop` 在同一 OC origin
选择独立客户端发布物及 `/_oc_desktop/` 资源，普通 `/cockpit` 使用 Web/PWA 发布物。
[`desktop/`](../../../desktop/README.md) 提供 Windows/macOS 同一个 OC 应用，内部复用
Deployment 的本机生命周期，承接启动主 OC / 连接已有 OC 和账户入口。桌面不调用 Agent 安装或 Host
激活；只提供交给 Agent 执行的指引。官网提供原生下载，Linux 无界面主脑与 Agent 接入继续走公开 CLI；
`/account` 承接身份、方案、组件和认领，`/console`、`/app` 仅兼容跳转，`/cockpit` 及业务深链接保留。
客户端连接态只保存地址和角色，不触碰 Client 凭据、WSL 或独立 Host；连接权限由 Workspace 的浏览器
身份判断。右上角显示原生连接/运行状态；共享桌面业务壳提供完整导航与左下角账户，连接工具页在需要时
单独显示，不占据业务工作面的第二条侧栏。全宽隔离视图不获得 native IPC。
客户端不成为第二个业务 [authority](../glossary.md#authority)。开发预览的真实安装与平台验收已有
[交付验收记录](../../../desktop/README.md#status-and-honest-boundaries)；正式发行仍需发布者签名与 Apple notarization。
客户端与 Web 各自使用 immutable release 和原子 `current` 指针；客户端发布可以不构建或替换 Web，
并保留已打开页面依赖的旧哈希资源。客户端没有 Web Service Worker，Web Worker 也不接管客户端请求；
Web Service Worker 不缓存 `/api/*`。客户端发布物缺失必须明确失败，不用旧 Web 冒充完整客户端。
Capacitor/iOS、商店通道不属于当前桌面开发预览。原生签名与 notarization 是正式发行门槛。`oc-next` 是候选通道；正式 `oc`
切换仍要求 Founder 显式批准并预先验证 `oc-legacy` 回退入口。

代码锚点：`distribution/plan/planner.py:1`、`distribution/render/renderer.py:1`、
`distribution/apply/transaction.py:1`、`distribution/client/mcp_bridge.py:1`、
`distribution/package/build_release.py:1`。
