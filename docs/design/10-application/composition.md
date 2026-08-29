---
doc: design
title: "组合根与调用生命周期"
status: current
summary: "Bootstrap 只在一处声明 Contexture 应用和 ApplicationServices，对象图惰性构造、请求身份调用期解析、Host 生命周期与业务生命周期分离。"
canon_ref: application
last_reconciled: "2026-08-26"
owns: [composition]
---

# 组合根与调用生命周期

术语索引：[Role](../glossary.md#role)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Runner](../glossary.md#runner)。

## 1. 两个组合入口

`oc_app/bootstrap/application.py` 声明静态、惰性的 Contexture 应用：根 Role、Prompt、Resource 和
Channels 类型。`oc_app/bootstrap/services.py` 构造动态协作者：模块 Application、Repository、外部
Gateway 与跨模块 Port。术语见 [Contexture](../glossary.md#contexture)、
[principal](../glossary.md#principal) 与 [Module API](../glossary.md#module-api)。

`build_service_host` 调用 `compile_application` 一次，随后把编译结果的 server、MCP ASGI 应用和
channels 同时交给 MCP、Human HTTP、Runner Machine API。三面看到的是同一组 Module API 实例，
因此不存在“HTTP 写完但 MCP 还持有另一套内存状态”的对象图分叉。

系统能力声明跟随 owner：Hermes 在 `hermes/capability_interface.py`，Distribution 在
`distribution/capability_interface.py`，External 在 `external/capability_interface.py`；组合根只挂载这些 root factory，
不重抄它们的子结构。External 的 owner-local `runtime.yaml` 会在每次 Contexture 编译时形成分类与
运行时 child Role，因此架构查询和实际声明在同一次编译中同步。

## 2. 请求生命周期

```text
transport security → bearer authentication → principal binding
→ protocol decoding → Module API → Application/Domain → Adapter
→ protocol response → principal context released
```

MCP 由 Contexture Host 绑定 principal；HTTP 和 Machine API 用 `contexture.bound` 将认证结果绑定在
单次调用范围。`ApplicationServices.caller()` 每次读取当前 principal，不把第一个请求身份缓存进
长生命周期对象。

## 3. 启动与惰性

Contexture 编译只能解析 Python 声明和 schema，不能打开 SQLite、访问 Provider 或执行 Git。
Adapter 在首次业务调用时解析 Storage 路径或建立连接。这使编译检查既快又确定，也允许 Host 在外部
依赖短暂不可用时先启动并用具体调用返回可诊断错误。

## 4. 边界

Bootstrap 可以知道所有模块，因为它就是应用的 wiring boundary；任何业务模块都不能反向导入
Bootstrap。Host 可以知道协议适配器，但不能直接访问 Repository。Worker 通过公开 Module API 或
HTTP 客户端执行业务，而不是复用 Host 私有对象。

代码锚点：`oc_app/bootstrap/application.py:46`、`oc_app/bootstrap/services.py:55`、
`oc_app/bootstrap/service.py:17`、`oc_app/platform/invocation/principal.py:1`、
`oc_app/hosts/service/application.py:32`。
