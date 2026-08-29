---
doc: design
title: "OC 系统总览"
status: current
summary: "OC 以交互 Hand、Runner 自动执行和 Resident Hermes 三条主线路共享一个 Contexture 应用对象图，并以清晰的业务、协议、运行与数据边界保持可替换性。"
canon: system
last_reconciled: "2026-08-27"
owns: [system-overview]
acceptance_questions:
  - "OC 解决的核心问题是什么，它为什么被设计成上下文编译器？"
  - "新 oc_app 与 Contexture 框架分别承担什么职责？"
  - "OC 的三条使用主线路是什么，Hermes 在每条线路中分别承担什么角色？"
  - "三类入站接口为什么共享业务实现却保持不同协议？"
  - "判断一个新功能应该放在哪里时应遵守哪些架构规则？"
---

# OC 系统总览

术语索引：[Capability](../glossary.md#capability)、[Role](../glossary.md#role)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)、[Object DB](../glossary.md#object-db)。

OC 帮一个人把不断增长的目标、项目、工作、知识和执行现场，编译成当前接收者能够使用的有限上下文。
人的界面需要把异常和决策压到一眼可见；Agent 需要足够保真的目标、边界和材料；自动执行器需要一个
可领取、可重放、可审计的机器合同。系统让三者看到同一批业务事实的不同[投影](../glossary.md#projection)，
而不是维护三套业务系统。

## 1. 一句话架构

`oc_app` 是基于 [Contexture](../glossary.md#contexture) 构建的能力型模块化单体。Contexture 提供
`Contexture → Role → Skill / Tool / Resource` 的声明、编译、渐进披露、调用期依赖注入和 MCP
投影；`oc_app/modules` 提供业务用例、不变量、授权和持久化端口。框架决定能力怎样被发现和调用，
[owner Module](../glossary.md#owner-module) 决定调用意味着什么。

Contexture 项目索引：

- 上游项目：[`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture)
- 本仓依赖入口：`pyproject.toml:7`、`pyproject.toml:19`、`pyproject.toml:21`
- 应用声明：`oc_app/bootstrap/application.py:1`
- 编译与 Host 组装：`oc_app/bootstrap/service.py:1`

## 2. 三条使用主线路（终态）

| 主线路 | 入口与目的 | Hermes 的角色 | OC App 接口 |
|---|---|---|---|
| 交互式 Hand | 用户在任意受管机器上用 Agent 同步管理工作空间 | 与 Claude Code、Codex 平级的可选 Hand | Contexture MCP `/mcp` |
| Runner 自动执行 | 执行节点常驻领取、消化和执行任务 | Runner 可驱动的 Hand Provider，不拥有任务真相 | `/v1/runner/*` Machine API |
| Resident Hermes | 响应 cron、外部事件与手机 Cockpit Action Chat | 必选常驻 Provider；可按 profile/故障域拆成隔离进程 | Human HTTP、AgentRun 与 Provider Adapter |

三条线路共享同一个逻辑工作空间和 owner Module 业务语义，不形成三套数据系统。Hermes 在前两条是
可替换的 Hand kind；第三条才是它不可替代的常驻定位。所谓“信息中心化在 OC App”是指业务访问和
解释统一经过 OC App；Storage、Kanboard、Prefect、Notebook 与 Hermes Home 仍可保留登记过的物理
[authority](../glossary.md#authority)。

## 3. 结构地图

```text
Claude Code / Codex / Hermes ── MCP /mcp ───────┐
Browser ── Cockpit Panel ── Human HTTP /v1/* ──┼─► Service Host :8932
Runner ── five machine routes /v1/runner/* ─────┘          │
                                                           ▼
                                              Contexture compiled application
                                                           │
                                              shared ApplicationServices
                                                           │
                    ┌──────────────────────────────────────┼──────────────────┐
                    ▼                                      ▼                  ▼
             owner Module APIs                       outbound ports      context compiler
                    │                                      │
             Object DB / files               Kanboard / Prefect / Hermes / Notebook
                    │
              Storage Catalog
```

一个 `ServiceHost` 同时挂载三种并列入站适配器。它们共享同一个 `ApplicationServices` 对象图和
请求身份，却分别维护自己的路由、DTO、错误和幂等合同。Cockpit 不是第四套后端；Runner 也不直连
数据库或看板来绕开业务规则。

## 4. 关键设计规则

1. **事实只有一个解释者。** 每类业务事实由一个 owner Module 拥有；缓存、观测、恢复副本和 UI
   视图都不能成为第二解释者。
2. **同名能力进同名模块。** Capability 调同名 Module API；跨模块用例只能调用目标模块公开 API，
   不导入其 Domain、Repository 或 Adapter。
3. **协议在边缘。** MCP、人面 HTTP 和 Runner API 只翻译协议，不复制授权与业务状态机。
4. **Host 只管运行。** 进程生命周期、监听、传输安全、认证和 mount 属于 Host；业务事实不属于 Host。
5. **物理地址由目录解释。** 业务模块用逻辑 store id，经
   [Storage Catalog](../glossary.md#storage-catalog) 解析位置，不自行拼 `OC_STORAGE_ROOT`。
6. **外部系统可拥有事实。** Kanboard、Prefect、Notebook 和 Provider Home 的权威边界被显式登记，
   OC 只通过 Adapter 翻译它们。
7. **生成物可重建。** capability manifest、系统模型和安装 bundle 都由声明编译，并有漂移闸。

## 5. 代码导航

| 想回答的问题 | 入口 |
|---|---|
| Contexture 应用有哪些根能力 | `oc_app/bootstrap/application.py:46` |
| 二十一个模块怎样装成一个对象图 | `oc_app/bootstrap/services.py:55` |
| 三种协议怎样挂到同一进程 | `oc_app/hosts/service/application.py:32` |
| 人面 HTTP 允许哪些操作 | `oc_app/http_api/routes.py:25` |
| Runner 的机器合同是什么 | `oc_app/machine_api/runner.py:22` |
| 数据物理位置怎样解析 | `storage/core/layout.yaml:3` |
| 生产拓扑怎样声明 | `ops/compose/stack.yml:486` |

阅读细节时按本目录顺序下钻：应用内核解释“内部怎么组成”，业务模块解释“谁拥有事实”，接口和运行时
解释“外部怎样进入”，交付、数据、运维和验证解释“怎样长期可靠地运行”。
