---
doc: design
title: "运行时架构"
status: current
summary: "运行时由单一 OC App Service Host、显式 Worker、outbound-only Runner 和经 Adapter 隔离的外部 Provider 构成；进程边界不改变业务 authority。"
canon: runtime
last_reconciled: "2026-08-26"
acceptance_questions:
  - "OC App Service Host 在启动和请求生命周期中负责什么？"
  - "哪些后台行为属于 Worker，为什么不应塞进入站请求？"
  - "Runner、Prefect、Kanboard、WorkItem 各自拥有哪部分运行事实？"
  - "外部 Provider 通过什么边界接入，故障时怎样失败关闭？"
  - "运行时扩展新进程时怎样避免形成第二应用门面？"
---

# 运行时架构

术语索引：[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[authority](../glossary.md#authority)。

OC 的运行时不是微服务网络，而是一个应用进程加若干目的明确的执行/维护进程。业务模块仍在
`oc_app` 模块化单体中；Worker 与 [Runner](../glossary.md#runner) 通过公开合同工作，外部系统经
Adapter 接入。进程拆分服务于生命周期、隔离和调度，不服务于复制业务模型。

## 1. 进程类型

| 类型 | 生命周期 | 典型实例 |
|---|---|---|
| Service Host | 长驻、被动接收请求 | `oc_app.hosts.service.main` |
| Worker Host | 长驻或定时、主动执行维护用例 | reflux/reflect、usage sweep |
| Runner | 长驻轮询并为每次工作建立隔离执行 | `runner.oc_runner` |
| Provider | 外部常驻能力或 authority | Hermes、Prefect、Kanboard、Notebook |
| UI service | 长驻的人类投影 | Cockpit Gateway/Panel/Web |

## 2. Host 规则

Host 拥有启动、监听、传输安全、认证、health 与 adapter mount，不拥有业务事实。应用对象图由
Bootstrap 构造；Host 不能直接打开 Repository。`/health/live` 只证明进程能响应，不把全量 Doctor
放进请求路径。

## 3. Worker 规则

需要周期、重试、批量扫描或长时 I/O 的行为进入 Worker。Worker 使用 Module API 或显式 HTTP client，
并产生可观察收据；它不导入另一个 Host 私有对象。定时调度由 Schedule/Provider 管，业务写仍回到
owner Module。

## 4. 运行时证据

Infra 声明期望部署，Activity 记录席位观测，Doctor 生成健康收据，Prefect 记录 flow，Audit 记录高影响
写。每份证据回答不同问题，不能将 health=green 推导为业务完成。

代码锚点：`oc_app/hosts/service/main.py:1`、`oc_app/hosts/service/application.py:32`、
`oc_app/hosts/workers/reflux_reflect.py:1`、`runner/oc_runner/prefect_flow.py:1`、
`ops/compose/stack.yml:486`。
