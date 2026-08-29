---
doc: design
title: "系统拓扑与部署单元"
status: current
summary: "OC Runtime 是业务与用户上下文门面，独立 Architecture 是只读决策面；Hands 管理执行资源，Omnigent 是其当前 Provider。"
canon_ref: system
last_reconciled: "2026-08-29"
owns: [runtime-topology]
---

# 系统拓扑与部署单元

术语索引：[Contexture](../glossary.md#contexture)、[Application](../glossary.md#application)、[Role](../glossary.md#role)、[owner Module](../glossary.md#owner-module)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[Hands Plane](../glossary.md#hands-plane)、[Runtime Role](../glossary.md#runtime-role)、[Runtime Provider](../glossary.md#runtime-provider)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)、[Storage Catalog](../glossary.md#storage-catalog)。

## 1. 部署单元

| 单元 | 责任 | 不拥有 |
|---|---|---|
| OC App | 编译 Contexture 应用、认证请求、执行业务用例、挂载三类协议 | 浏览器状态、Runner 流程状态、Provider 内部状态 |
| OC Architecture | 编译独立静态架构数据和 unbound Index，提供渐进查询与 Brain Prompt | Runtime Index、业务执行、live health、Provider client |
| Cockpit Gateway | 浏览器准入、静态 Web 与 Panel 反向代理 | 业务授权和业务事实 |
| Cockpit Panel | 查询显式 HTTP、组装 Snapshot、提交用户动作 | owner Module 的写规则 |
| Omnigent Server | Session/Agent/Host/Harness、ACL、运行控制与 Workbench API | Goal、WorkItem、Card、Team、Prefect flow |
| Omnigent Host | 机器侧 Harness 检测、workspace/sandbox 和 Session Runner 生命周期 | OC Machine 声明、业务 placement policy |
| Hands Control | Host/Harness/Session inventory、binding 与控制回执 | WorkItem ordering、结果和验收 |
| Runner | 领取工作、驱动 Prefect flow、请求 Hands/WorkExecution API、报告结果 | Card、WorkItem、Session 与 lease 的权威 |
| Prefect | Runner flow 的调度、重试和运行观测 | 工作是否业务完成 |
| Kanboard | Card 与依赖图 | WorkItem 目标、验收和 ledger |
| Hermes Resident | 外部事件、原生 cron clock、Agent runtime 与会话 | OC 业务数据模型与 Runner 监督职责 |
| Hermes Schedule API | 在 Provider 边界内管理物理 cron store 与 run-now | Schedule ownership、用户授权与 OC App 业务语义 |
| Storage | 逻辑 store 到介质和恢复边界的映射 | 业务语义 |

## 2. 三条线路怎样落到部署单元

- 交互式 Hand 可以位于其他机器。业务操作走 OC App MCP；terminal/chat/file/session 操作在 Cockpit
  Workbench 直接到 Omnigent Server，不经 OC App。Claude Code、Codex、Hermes 都是一等 Hand。
- Runner 主动出站到 OC App Machine API 领取/收敛 Card；Omnigent lane 只经 Hands API 创建或控制
  managed Session，随后 snapshot/SSE/items/HITL 直连 Omnigent。workspace/process 由选中 Host 管理。
- Resident Hermes 位于常驻节点。WebUI 与 Cockpit Action 进入同一 `hermes-agent`，
  共用 Provider Home、SOUL、记忆、会话、凭据和完整工具面；业务写都返回 OC App。

`hermes-schedule` 和 `hermes-provider` 可作为窄合同 sidecar 独立进程，但它们不是独立
Agent/profile；进程数量不改变 Resident Hermes 的唯一性。

## 3. 网络与进程边界

`oc_app.hosts.service.main` 默认监听 `8932`。`ServiceHost` 的 `/health/live` 是轻量进程存活检查；
`/mcp` 进入 Contexture 编译出的 MCP 应用；显式 `/v1/*` 由 Human HTTP 处理；
`/v1/runner/*` 在路由顺序上先进入机器 API。三者不需要三个业务进程。

`oc_app.hosts.architecture.main` 独立监听 `8933`。它不挂载 Runtime HTTP/Machine API，不初始化
`ApplicationServices`，只在 `/architecture/mcp` 暴露 discover/open 与 Brain Prompt。两个进程 readiness
互不依赖；生产 ingress 可在同一域名映射两个路径，但不得在一个进程内按参数切换。

Cockpit Panel 默认把 `OC_APP_BASE_URL` 指到 OC App，Gateway 只代理浏览器入口。Runner 使用机器
credential 主动出站到 OC App；OC App 不向执行节点发入站命令，因此执行席位可以在防火墙之后。

Workbench 的 Runtime origin 与 Cockpit 是同站 HTTPS sibling，由浏览器直接访问。它的 `/v1`、`/api`、
WebSocket 和 SSE 必须完整路由到 Omnigent Server，不能经 Panel/OC App BFF。OC App 不感知日常打开、输入、
steer、terminal、files、fork 等操作；只感知自身发起的 Session CRUD/control 及其最小 binding receipt。

## 4. 容器拓扑

各 owner 的 `compose.yaml` 声明自己的服务；`ops/environments/core.yaml` 选择 fragments，并由
`ops/generate_runtime.py` 生成 `ops/compose/stack.yml`。OC App
挂载仓内代码与统一 Storage 根；Hermes 进程只挂 Provider 专属子树；Cockpit 不挂 OC 数据目录。
`hermes-schedule` 使用 Hermes 镜像与 Home 执行物理 cron 操作，只在 compose 内网暴露窄 API；纯
OC App 镜像不再导入 Hermes 私有 `cron` 包。这使协议依赖、文件 custody 和故障域一致。

关键锚点：

- `oc_app/hosts/service/main.py:20`：OC App 进程入口与监听配置。
- `oc_app/hosts/service/application.py:37`：协议 mount 和路由优先级。
- `oc_app/runtime/compose.yaml:1`：OC App owner-local 服务声明。
- `ops/environments/core.yaml:1`：核心环境装配选择。
- `cockpit/panel/src/config.ts:1`：Panel 到 OC App 的连接配置。
- `hands/runner/oc_runner/oc_app_client.py:1`：Runner 出站客户端。

## 5. 故障隔离

Panel 不可用时，MCP 和 Runner 合同仍可工作；Runner 不可用时，交互式 Agent 与人工操作仍可工作；
单个 Provider 故障由 Adapter 和 readiness 投影成不可调度，不改变业务声明。OC App 或 Storage
权威不可用时，写操作失败关闭，不能用 Cockpit cache 或 Runner 本地日志冒充成功。
OC App 故障时，已有 Workbench/人工 Session 仍可操作；Omnigent 故障时，OC 业务上下文仍可读写，但
linked Host 调度与自动 Session create 失败关闭；Prefect 故障只暂停 durable 自动 flow。
