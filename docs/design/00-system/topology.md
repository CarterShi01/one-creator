---
doc: design
title: "系统拓扑与部署单元"
status: current
summary: "OC App 是 :8932 的单一应用门面；Cockpit、Runner、Provider 与基础服务是边界清晰的独立部署单元，通过公开协议和外部权威相连。"
canon_ref: system
last_reconciled: "2026-08-26"
owns: [runtime-topology]
---

# 系统拓扑与部署单元

术语索引：[Contexture](../glossary.md#contexture)、[owner Module](../glossary.md#owner-module)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)、[Storage Catalog](../glossary.md#storage-catalog)。

## 1. 部署单元

| 单元 | 责任 | 不拥有 |
|---|---|---|
| OC App | 编译 Contexture 应用、认证请求、执行业务用例、挂载三类协议 | 浏览器状态、Runner 流程状态、Provider 内部状态 |
| Cockpit Gateway | 浏览器准入、静态 Web 与 Panel 反向代理 | 业务授权和业务事实 |
| Cockpit Panel | 查询显式 HTTP、组装 Snapshot、提交用户动作 | owner Module 的写规则 |
| Runner | 领取工作、建立隔离 workspace、驱动 Hand、报告结果 | Card、WorkItem 与 lease 的业务权威 |
| Prefect | Runner flow 的调度、重试和运行观测 | 工作是否业务完成 |
| Kanboard | Card 与依赖图 | WorkItem 目标、验收和 ledger |
| Hermes | Agent runtime、会话、cron 与 Provider-native Home | OC 业务数据模型 |
| Storage | 逻辑 store 到介质和恢复边界的映射 | 业务语义 |

## 2. 网络与进程边界

`oc_app.hosts.service.main` 默认监听 `8932`。`ServiceHost` 的 `/health/live` 是轻量进程存活检查；
`/mcp` 进入 Contexture 编译出的 MCP 应用；显式 `/v1/*` 由 Human HTTP 处理；
`/v1/runner/*` 在路由顺序上先进入机器 API。三者不需要三个业务进程。

Cockpit Panel 默认把 `OC_APP_BASE_URL` 指到 OC App，Gateway 只代理浏览器入口。Runner 使用机器
credential 主动出站到 OC App；OC App 不向执行节点发入站命令，因此执行席位可以在防火墙之后。

## 3. 容器拓扑

`ops/compose/stack.yml` 声明 Prefect、Kanboard、Hermes、Cockpit 和 OC App 的运行关系。OC App
挂载仓内代码与统一 Storage 根；Hermes Provider Home 只挂其专属子树；Cockpit 不挂 OC 数据目录。
这使协议依赖、文件 custody 和故障域一致。

关键锚点：

- `oc_app/hosts/service/main.py:20`：OC App 进程入口与监听配置。
- `oc_app/hosts/service/application.py:37`：协议 mount 和路由优先级。
- `ops/compose/stack.yml:486`：OC App 服务声明。
- `cockpit/panel/src/config.ts:1`：Panel 到 OC App 的连接配置。
- `runner/oc_runner/oc_app_client.py:1`：Runner 出站客户端。

## 4. 故障隔离

Panel 不可用时，MCP 和 Runner 合同仍可工作；Runner 不可用时，交互式 Agent 与人工操作仍可工作；
单个 Provider 故障由 Adapter 和 readiness 投影成不可调度，不改变业务声明。OC App 或 Storage
权威不可用时，写操作失败关闭，不能用 Cockpit cache 或 Runner 本地日志冒充成功。
