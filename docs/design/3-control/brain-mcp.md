---
doc: design
title: "OC App — 唯一机器可调用面"
status: current
canon: control
owns: [oc-app]
summary: "OC App 直接编译 Contexture Role/Tool，并在同一个 :8932 Host 上提供 MCP 与显式 REST；Account 身份、领域授权和内部 adapter 在同一运行时汇合。"
acceptance_questions:
  - "OC 的业务能力由什么模型声明，又怎样成为 MCP 与 REST？"
  - "为什么 MCP 与 REST 必须共享同一个编译结果和请求身份？"
  - "哪些内部引擎只能由 OC App adapter 调用？"
  - "为什么客户端只配置一个 OC App base URL？"
  - "新增人的 REST 路由时，哪一层决定是否公开？"
last_reconciled: "2026-08-24"
---

# OC App

OC App 是 OC 唯一的业务 Host。每个领域用 Contexture `Role`/`Tool` 声明能力，
`oc_app/app.py` 暴露惰性声明，`oc_app/bootstrap/application.py` 组合领域；`oc_app/bootstrap/runtime.py` 只编译一次，然后把同一个
Index 同时交给 MCP surface 与 REST surface。

```text
Agent ── /mcp ──┐
                ├─ OC App :8932 ─ ApplicationRuntime ─ Domain Tool ─ adapter ─ external engine
Human ── /v1/* ─┘
```

REST 不是自动公开全部 Tool 的 RPC 镜像。`oc_app/hosts/rest/routes.py` 维护明确闭集，宿主只为人的
产品面发布经过 review 的路由；MCP 根据认证 principal 披露机器能力。两条协议最终调用同一个
`ApplicationRuntime`，因此参数校验、请求身份、项目作用域、审计和业务不变量只实现一次。

Account 是身份和 credential 的唯一 owner。Panel 的 Account session、[Hand](../glossary.md#hand) token、[Runner](../glossary.md#runner) machine
credential、Distribution bootstrap credential 都在请求进入领域前变成 Contexture principal。
没有 Account [principal](../glossary.md#principal) 时不存在环境变量 founder fallback。

Prefect、Kanboard、Hermes Gateway 等是内部实现事实。它们的 adapter 分别位于
`oc_app/modules/work_plan/adapters/backlog.py`、`oc_app/hosts/machine/runner.py` 与
`oc_app/modules/agent_run/adapters/`；外部消费者不能绕过 OC App 直接驱动它们。
[Distribution](../glossary.md#distribution) 是安装前的特殊路径，但仍由同一个 Host 提供 REST bootstrap 和 content-addressed
artifact；安装后客户端只登记 `${OC_APP_BASE_URL}/mcp`。

## 漂移门

- `oc_app/tests/check_single_facade_host.py`：一次编译同时服务 MCP 与 REST。
- `oc_app/tests/check_request_principal.py`：请求 principal 不串线。
- `tools/verification/check_final_architecture_readiness.py`：禁止退役 Host、端口和拓扑变量回流。
