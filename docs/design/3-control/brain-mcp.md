---
doc: design
title: "OC App — 单一业务门面与模块化控制中心"
status: current
canon: control
owns: [oc-app]
summary: "OC App 在 :8932 的一个 Service Host 上挂载 MCP、显式人面 HTTP 与 Runner 机器协议；三种入站适配器共享同一组 Module API 服务、身份与业务规则，但各自拥有独立协议合同。"
acceptance_questions:
  - "Agent、人和 Runner 分别怎样进入 OC App？"
  - "三种入口共享什么，又刻意不共享什么？"
  - "Capability、Module API、Host 与 Bootstrap 的边界是什么？"
  - "新增人的 REST 路由时，哪一层决定是否公开？"
  - "内部 Provider 与数据库为什么不能被外部消费者直接驱动？"
last_reconciled: "2026-08-25"
---

# OC App

术语：[Capability](../glossary.md#capability) · [Module](../glossary.md#module) ·
[Module API](../glossary.md#module-api) · [Application](../glossary.md#application) ·
[Domain](../glossary.md#domain) · [Adapter](../glossary.md#adapter) · [Host](../glossary.md#host) ·
[principal](../glossary.md#principal) · [Provider](../glossary.md#provider) ·
[Goal](../glossary.md#goal) · [Project](../glossary.md#project) ·
[WorkItem](../glossary.md#workitem) · [Work Unit](../glossary.md#work-unit) ·
[Team](../glossary.md#team) · [Hand](../glossary.md#hand) · [Runner](../glossary.md#runner) ·
[Storage](../glossary.md#storage) · [Distribution](../glossary.md#distribution)

## 这一枝解决什么问题

系统既要让 Agent 发现能力，也要让人通过稳定 URL 操作，还要让 Runner 使用严格的机器协议。
三套入口如果各自实现业务逻辑，就会产生三套授权、事务和事实。OC App 把协议翻译分开，把业务
对象图合一：入口各说自己的协议语言，进入 Module API 后走同一条业务路径。

## 一个 Host，三种并列入站面

```text
Agent  ── /mcp ─────────────► Contexture Capability ─┐
Human  ── /v1/* ────────────► http_api              ├─► Module API
Runner ── /v1/runner/* ─────► machine_api           ┘
                         OC App :8932
```

`oc_app/hosts/service/application.py:33` 只拥有 ASGI 生命周期、transport security、health 与 mount
顺序。MCP 由 `oc_app/hosts/service/mcp.py:17` 从已经编译的 Contexture app 构造；人面 HTTP 由
`oc_app/http_api/application.py:31` 组合；Runner 协议由 `oc_app/machine_api/runner.py:32` 声明。

三种入口**共享**：同一个 `ApplicationServices` 对象图、认证后的 principal、Module API、领域授权、
事实和 adapter。它们**不共享**：路由、schema、HTTP 状态、交互 DTO 与客户端披露方式。

人的 HTTP 不是 Tool 的 RPC 镜像。`oc_app/http_api/routes.py:27` 维护显式闭集，每条路由直指
`channel.operation`；未登记的 `/v1/*` 返回 404。Runner 也不调用 Tool，而由专用协议层校验机器
credential、project scope、machine identity 与 `Idempotency-Key` 后调用 Execution/WorkPlan/Activity API。

## 编译与装配

`oc_app/app.py:8` 是无 I/O 的稳定导出；`oc_app/bootstrap/application.py:56` 平铺注册 Contexture
Role、Prompt 与 Resource。`oc_app/bootstrap/service.py:17` 在建 Host 时只编译一次，并把同一个
Channels 实例注入 MCP、HTTP 与 Machine API。

具体实现只允许在 Bootstrap 相遇：

```text
bootstrap/application.py      Contexture 声明
bootstrap/services.py         Module Application + Adapter 对象图
bootstrap/service.py          常驻 Service Host 工厂，不监听端口
bootstrap/authentication.py   verifier 链
bootstrap/operations.py       CLI/Worker 对象图工厂
hosts/service/main.py         环境配置、uvicorn 与进程生命周期
```

CLI 与 Worker 的 argv、stdin/stdout、退出码和调度留在 `oc_app/hosts/cli`、`oc_app/hosts/workers`；
生产运行代码不得从仓库 `tools/` 借实现。

## Module API 是统一业务边界

一条 Agent 调用是 `Capability Tool → modules/<name>/api → Application → Domain/Port → Adapter`；
人面和机器面的区别只是把最左侧换成 HTTP/Machine adapter。Capability 只能依赖同名 Module API，
HTTP/Machine adapter 只能依赖公开 Module API，Host 不导入业务模块。

`oc_app/bootstrap/services.py:68` 构造 20 个细粒度模块的 Application 与 Adapter。模块间调用也只能
经过目标模块的 `api`，所以 Project 校验 Goal、Execution 读取 Team placement、WorkItem 绑定
WorkPlan 时都不会越过对方的业务边界。

## 内部引擎与 Authority

Storage、Object DB、Kanboard、Prefect、Hermes、Gateway 与 Notebook Git 都位于对应模块的 Adapter
之后。外部消费者只认识 OC App 或模块公开的资源地址；不能直接驱动 Repository 或内部 Provider。
Distribution 的 bootstrap、manifest、artifact 同样挂在这个 Host 上，安装后的 Hand 只登记
`${OC_APP_BASE_URL}/mcp`。

## 机器守卫

- `tools/architecture/check_oc_app_architecture.py:99`：层级、同名 Capability、跨模块 API 与无环依赖。
- `oc_app/tests/check_single_facade_host.py:49`：一次编译、同一 Channels、44 条显式人面路由。
- `oc_app/tests/check_runtime_http.py:64`：真实进程认证与并发 principal 隔离。
- `tools/verification/check_final_architecture_readiness.py:64`：单一 :8932 门面与 outbound-only Runner。
