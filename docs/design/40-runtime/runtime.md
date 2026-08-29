---
doc: design
title: "运行时架构"
status: current
summary: "OC App 维护业务上下文，Omnigent 维护 Agent Runtime，Prefect 维护 durable flow，Resident Hermes 保持常驻身份；四者并存且互不镜像真相。"
canon: runtime
last_reconciled: "2026-08-29"
acceptance_questions:
  - "OC App Service Host 在启动和请求生命周期中负责什么？"
  - "哪些后台行为属于 Worker，为什么不应塞进入站请求？"
  - "Runner、Prefect、Kanboard、WorkItem 各自拥有哪部分运行事实？"
  - "Resident Hermes 的 Gateway 与 Schedule/metadata sidecar 为什么可以拆进程却仍是同一个 Provider？"
  - "外部 Provider 通过什么边界接入，故障时怎样失败关闭？"
---

# 运行时架构

术语索引：[Role](../glossary.md#role)、[WorkItem](../glossary.md#workitem)、[Substrate](../glossary.md#substrate)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Runtime Provider](../glossary.md#runtime-provider)、[authority](../glossary.md#authority)。

OC 的运行时不是微服务网络，而是一个应用进程加若干目的明确的执行/维护进程。业务模块仍在
`oc_app` 模块化单体中；Worker 与 [Runner](../glossary.md#runner) 通过公开合同工作，外部系统经
Adapter 接入。进程拆分服务于生命周期、隔离和调度，不服务于复制业务模型。

Hermes 是唯一常驻 agent provider，同时承担 `external-interaction`、`scheduled-trigger`
和 `resident-agent-runs`。Hermes WebUI、Cockpit Action、Cron 和对外 adapter 是它的
多个入口，必须共用 Provider Home、SOUL、记忆、会话、凭据和工具面；不得因交互面
不同而复制第二个 resident/profile。

## 1. 进程类型

| 类型 | 生命周期 | 典型实例 |
|---|---|---|
| Service Host | 长驻、被动接收请求 | `oc_app.hosts.service.main` |
| Worker Host | 长驻或定时、主动执行维护用例 | learning report、usage sweep |
| Runner | 长驻轮询并为每次工作建立隔离执行 | `hands.runner.oc_runner` |
| Runtime Provider | 独立 Server + Host + 每 Session controller | Omnigent |
| Provider | 其他外部常驻能力或 authority | Hermes、Prefect、Kanboard、Notebook |
| UI service | 长驻的人类投影 | Cockpit Gateway/Panel/Web |

## 2. Host 规则

Host 拥有启动、监听、传输安全、认证、health 与 adapter mount，不拥有业务事实。应用对象图由
Bootstrap 构造；Host 不能直接打开 Repository。`/health/live` 只证明进程能响应，不把全量 Doctor
放进请求路径。

## 3. Worker 规则

需要周期、重试、批量扫描或长时 I/O 的行为进入 Worker。Worker 使用 Module API 或显式 HTTP client，
并产生可观察收据；它不导入另一个 Host 私有对象。定时调度由 Schedule/Provider 管，业务写仍回到
owner Module。

## 4. Resident Hermes 运行单元

Resident Hermes 是终态三条使用主线路中的常驻线。默认 `hermes-agent` 负责 Gateway、平台事件循环与
原生 cron clock，并直接响应 Hermes WebUI 与 Cockpit Action。Cockpit 只是 ingress，不启动
第二个 Agent/profile；两个入口共用 Provider Home、SOUL、记忆、会话、凭据与完整工具面。

`hermes-schedule` 在 Provider 边界内托管物理 cron API 和 run-now；`hermes-provider` 只投影
metadata-only usage。它们是窄合同 sidecar，可与 resident 共享 Provider-native Home custody，
但不是独立 Agent，也不共享或解释 OC 业务数据库。

OC App 通过 AgentRuntime 和 ScheduleProvider 两个窄 Port 调用 Resident Hermes。Provider 故障必须
返回 unavailable 并失败关闭，不能退回本地导入 Hermes 私有包，也不能扫描 Provider Home 冒充 API。

## 5. 运行时证据

Substrate Machines 声明 Machine owner/trust/platform；显式 Host link 连接动态 Omnigent Host。linked Machine 的
Host/Harness/Session live truth 由 Runtime Provider 即时投影到 Activity/Doctor，linked Machine 的
Activity probe 写入口关闭；unlinked Machine 继续 Activity fallback。分页或 Provider 故障时容量失败关闭，不能按已读
前缀少算 active。

Prefect 记录 flow，Omnigent 记录 Session 现场，Audit 记录高影响写。每份证据回答不同问题，不能将
health=green 推导为业务完成。

多 Session 自动流程另外由 WorkExecution 保存 content-free ordering ledger：只记录 WorkItem/Card/Role、
binding 依赖、step outcome 和 evidence digest；Prefect 仍保存 cursor/retry/wait，Omnigent 仍保存各 Session
正文与 live state。review acceptance 和 WorkItem acceptance 是两个不同状态，不能互相推导。

固定 Omnigent 版本的 `hermes-native` 会启动 runner-owned tmux 和 per-Session `HERMES_HOME`，不具备附着
现有 Resident 进程/Home 的 observer-only seam。因此普通 Hermes Session 可进入 Workbench，但不得投影成
Resident；AgentRun、Action Chat、Schedule 与 IM/webhook 保持原路径，直到公开 attach seam 和同一性收据
通过 GJ03。

代码锚点：`oc_app/hosts/service/main.py:1`、`oc_app/hosts/service/application.py:32`、
`oc_app/hosts/workers/maintenance_trigger.py:1`、`hands/runner/oc_runner/prefect_flow.py:1`、
`hermes/scheduling/system_jobs/jobs.json:1`。
