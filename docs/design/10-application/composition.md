---
doc: design
title: "应用组合与请求生命周期"
status: current
summary: "ApplicationServices 共享模块用例，OcApplicationRuntime 管连接生命周期；HTTP 和 Runtime MCP 是平级入站适配器。"
canon_ref: application
last_reconciled: "2026-11-23"
owns: [composition]
---

# 应用组合与请求生命周期

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

组合根把可替换的存储、外部连接和模块规则接起来，而不建立跨协议的转发链。
[Host](../glossary.md#host) 管入站服务，[Application](../glossary.md#application) 管业务调用，
[Adapter](../glossary.md#adapter) 管具体 I/O。

## 1. 对象图与生命周期

[Contexture](../glossary.md#contexture) 的 `bootstrap/application.py` 声明 Runtime 树。
`ApplicationServices` 组装
Project、Work、Team、Agent、Account、Authorization、Audit、Automation、System 等模块，
并暴露对应 `*_api`。它是普通 Python 对象图，不拥有独立监听端口。
Agent 模块是一个 `AgentModule`（会话、自述、名册、断开协调）；Automation 由一次 `assemble_automation(...)`
造出五个组件并在模块内接线，组合根只传入跨模块端口。通道属性名沿用组件的旧名
（`message_api`、`notification_api`、`information_api`、`resident_api`、`automation_api`、`reconciliation_api`），
HTTP 路由表因此不随模块收拢而变。

`OcApplicationRuntime(Channels)` 包含该对象图、Plan lease refresher 和空间目录观察器。
`open()` 通过框架生命周期进入这些连接，关闭时由已登记的上下文退出。
构造服务尽量延后仓储 I/O；但真正的 Host 启动、存储配置、后台任务和请求仍可能读写数据，
不能把“可编译”理解为完整运行过程无副作用。

## 2. 请求进入路径

```text
Runtime MCP → Contexture principal 绑定 → Capability → Module API
Human HTTP → Bearer / Session 验证 → execute_operation → Module API
                                                   ↓
                                      同一 ApplicationServices
```

[principal](../glossary.md#principal) 由请求认证取得。用例从当前请求解析 actor，
授权查询当前 Membership、Scope 和资源状态，而不是接受请求体自称的 owner。
HTTP 路由显式声明目标 channel 和 operation，不执行任意名称的 Tool。
[Capability](../glossary.md#capability) 与 HTTP 都调用 [Module API](../glossary.md#module-api)。

`ServiceHost` 依次处理传输安全、健康、可选 Web Edge、浏览器跨站防线、HTTP 和 MCP；
MCP 生命周期交给已编译的服务端。服务配置负责监听端口，内部模块不重复创建服务器。

## 3. 独立 Architecture

`build_architecture_host` 编译披露专用树，只接受指定的 streamable-http 路径，
拥有自己的健康端点和凭据准入，不创建 Runtime 对象图。
Graph 配置决定声明树、shadow 或 managed 绑定方式；显式合同和种子校验不会因为
树已经存在就自动放行管理写入。Graph 细节属于对应运行合同，不改变模块的数据权威。

## 代码证据

- `oc_app/bootstrap/services.py:1`：对象图与公开面装配。
- `oc_app/bootstrap/runtime.py:1`：Channels 生命周期。
- `oc_app/modules/automation/assembly.py:1`：Automation 的模块内组装。
- `oc_app/modules/agent/application/module.py:1`：Agent 模块对象。
- `oc_app/hosts/service/application.py:1`：入站分派顺序。
- `oc_app/http_api/routing.py:1`：认证调用和错误映射。
- `oc_app/hosts/architecture/service.py:1`：独立 Host。
- `oc_app/architecture/application.py:1`：独立编译与显式 Graph 参数。
