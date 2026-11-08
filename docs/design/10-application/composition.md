---
doc: design
title: "组合根与调用生命周期"
status: current
summary: "Bootstrap 用普通 ApplicationServices 共享内部对象图，用 OcApplicationRuntime(Channels) 只管理真正的外部连接生命周期。"
canon_ref: application
last_reconciled: "2026-10-15"
owns: [composition]
---

# 组合根与调用生命周期

术语索引：[Role](../glossary.md#role)、[Capability](../glossary.md#capability)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[authority](../glossary.md#authority)、[owner Module](../glossary.md#owner-module)。

## 1. 两个组合入口

`oc_app/bootstrap/application.py` 声明静态、惰性的 Contexture 应用：根 Role、Prompt、Resource 和
唯一 Runtime 类型。`oc_app/bootstrap/services.py` 构造普通的进程内协作者：Module Application、
Repository 与跨模块 Port；它不继承 `Channels`，也不持有外部 Gateway。术语见 [Contexture](../glossary.md#contexture)、
[principal](../glossary.md#principal) 与 [Module API](../glossary.md#module-api)。

`oc_app/bootstrap/runtime.py` 的 `OcApplicationRuntime(Channels)` 是 Contexture 生命周期 handle：

```text
OcApplicationRuntime
├── services: ApplicationServices
└── agent_gateway: AgentGatewayChannel
```

`open()` 只进入 `AgentGatewayChannel.lifespan()`。Goal、Project、Team、Memory 等 Tool 通过
`capabilities/access.py` 取得 `runtime.services` 并直接调用 Module API；Human HTTP adapter 接收同一个
`runtime.services`。内部调用不会回调本机 REST，也不经过 Channel 或 agentgateway。

`build_service_host` 调用 `compile_application` 一次，随后把编译结果的 server、MCP ASGI 应用和
channels 同时交给 MCP 与 Human HTTP。两面看到的是同一组 Module API 实例，
因此不存在“HTTP 写完但 MCP 还持有另一套内存状态”的对象图分叉。

组合根只挂载 OC App 当前稳定的产品 facade。`hands/`、`substrate/`、`storage/` 与 `ops/`
分别保存执行适配、共享底座、custody 与环境实现；仓库共置的外部 Agent 软件包不参与组合根，也不会因
顶层目录存在而自动成为同名 Role。
OC App 可以编译 `HandsRole` 和 Infrastructure facade，但具体 application/adapter 只在 bootstrap wiring
处注入。owner-local `runtime.yaml` 不参与 Capability 编译。Architecture/Brain 使用独立的
`compile_disclosure_application`，不进入 Runtime 组合根，也不持有 Channels 或执行 Binding。

## 2. 请求生命周期

```text
transport security → Account authentication → principal binding
→ live Authorization AccessContext → protocol decoding → Module API
→ AccessDecision + business policy → Adapter
→ protocol response → principal context released
```

MCP 由 Contexture Host 绑定 principal；HTTP adapter 用 `contexture.bound` 将认证结果绑定在
单次调用范围。`ApplicationServices.caller()` 每次读取当前 principal，不把第一个请求身份缓存进
长生命周期对象。

真实 `OcApplicationRuntime` 默认启用 Authorization；只有显式设置
`OC_AUTHORIZATION_ENFORCED=0` 的迁移回滚/隔离合同环境可进入旧投影。生产缺少 active Authorization authority
时请求拒绝，不从 token、Account permission 字段或 `Project.members` 回退。Account 生命周期与 Authorization
投影的跨模块编排位于 `bootstrap/access_administration.py`，两个 owner Module 不互相读取私表。

显式 managed Team 组合须同时注入 `team_catalog` 与 `graph_http_contexts: TrustedHttpContexts`。
`build_service_host` 在唯一一次 compile 后直接构造实际 `ManagedHttpApiApplication`，使用同一个
trusted adapter 的真实 `ManagedRuntime`；不再把任意返回 `HttpApiApplication` 的 wrapper 当成接线证明。
HTTP operation executor 仍把同步 Module API 放到 worker，不阻塞 event loop；managed scope 显式
委托 `AcceptedTeamCatalog.to_thread`，静态默认继续 `asyncio.to_thread`，payload/awaitable 返回语义不变。
普通响应在有界预算内暂存，真实 worker 完成、credential/live routing 与 Core request-exit authority
复核后才发送；反复取消也不能在 worker 完成前释放 generation。静态 launcher、Account/bootstrap 与
Notification/Message 无限流不取得 graph lease、不进入响应暂存。

2026-11-07 parent2 已通过本地 native HTTP qualification（12 gates、16 HTTP/executor tests +
40 related Graph tests、35 measured inputs source-stable）。实际 `build_service_host` 配置面是：
`options.transport="streamable-http"`、显式 `GraphRuntimeConfig("managed")`、reviewed `graph_manifest`、
唯一 `graph_adapter` 或 `graph_adapter_factory(compiled)`，以及同一 `AcceptedTeamCatalog` 和
`graph_http_contexts=TrustedHttpContexts(trusted_sync_resolver)`。Factory 接收唯一一次编译的结果，
wrapper 使用实际 adapter 的 `runtime`；同一 Host resolver 必须提供匹配的 request context 与
native transport evidence，controller 不得借再认证改绑身份。缺少 trusted contexts 不启动此接线；
不能以 no-op wrapper 或静态 ROSTER 兜底。
Native HTTP tests 使用真实 `ApplicationServices` 与直接装配的 HTTP wrapper、真实 Journal/runtime；
它们不等于整个 managed `build_service_host` + MCP 生产 listener 的部署验收。生产 trusted Graph
policy、credential/configuration rollout、外部 Provider 与完整 source/dependency closure 仍未签收。

## 3. 启动与惰性

Contexture 编译只能解析 Python 声明和 schema，不能打开 SQLite、访问 Provider 或执行 Git。
Adapter 在首次业务调用时解析 Storage 路径或建立连接。这使编译检查既快又确定，也允许 Host 在外部
依赖短暂不可用时先启动并用具体调用返回可诊断错误。Host 启动时 Runtime 最多等待一个有界预热窗口；
各外部 binding 独立继续 initialize/list/reconnect，任一失败不会阻止核心服务。

## 4. 边界

Bootstrap 可以知道所有模块，因为它就是应用的 wiring boundary；任何业务模块都不能反向导入
Bootstrap。Host 可以知道协议适配器，但不能直接访问 Repository。Worker 通过公开 Module API 或
HTTP 客户端执行业务，而不是复用 Host 私有对象。

代码锚点：`oc_app/bootstrap/application.py`、`oc_app/bootstrap/runtime.py`、
`oc_app/bootstrap/services.py`、`oc_app/capabilities/access.py`、
`oc_app/bootstrap/service.py:17`、`oc_app/platform/invocation/principal.py:1`、
`oc_app/hosts/service/application.py:32`。
