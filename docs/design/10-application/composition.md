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
