---
doc: design-index
title: "OC 系统设计文档"
status: current
last_reconciled: "2026-11-12"
---

# OC 系统设计文档

本目录面向开发者，解释当前系统怎样组成、怎样调用、数据由谁负责以及失败怎样处理。代码、schema、
manifest 和实际装配是依据，不以方案、交接单或历史报告证明当前能力。

四层阅读路径：[README 全景](../../README.md) → [Product 定位与边界](../product/README.md) →
[Handbook 用户旅程](../handbook/README.md) → 本目录实现合同。产品能力的跨层映射由
[Product](../product/P-0001-current-system.md) 维护；四层的更新责任见
[文档维护合同](80-verification/documentation.md)。决策历史放 ADR，未完成工作放 Work，不进入当前正文。

## 最短介绍

OC 是面向超级个体的上下文操作系统：在人、Agent 和机器之间维护可授权、可携带、可复用的项目与工作事实，
把必要上下文交给当前接收者。OC App 不是 Agent Runtime：模型、推理、会话、工具凭据和实际执行归 Agent。
Task 由 Agent 主动领取并持租约执行；服务端保存业务状态、人的控制与提交证据。独立可选 Autopilot 是本机
Agent 执行伴随工具，不属于默认业务服务集合，详见[运行时](40-runtime/runtime.md)。

`oc_app` 是基于 [Contexture](glossary.md#contexture) 构建的能力型模块化单体。Contexture 提供
Role / Skill / Tool / Resource 声明、惰性应用编译、依赖注入、渐进披露与 MCP 投影；`oc_app/modules/` 下的 owner
Module 提供业务用例、不变量、授权和数据端口。框架项目可从
[`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture) 继续阅读，本仓依赖与入口在
`pyproject.toml:7` 和 `oc_app/bootstrap/application.py:46`。

```text
Hand ── Contexture MCP（含 work/claim）─┐
Human ── Cockpit/HTTP ─────────────────┴─► OC App :8932 ─► Module APIs ─► Domain + Adapters
                                                                │
                                                                ├─► OC data / authorized external sources
                                                                └─► Message ─► 唤醒意图 / 人的消息
```

## 阅读路线

1. `00-system` 建立目的、拓扑和端到端旅程；
2. `10-application` 解释 Contexture 与模块化单体怎样组合；
3. `20-modules` 查业务事实的 owner 与协作关系；
4. `30-interfaces` 查 Runtime MCP、Architecture MCP、HTTP、领任务与 Cockpit 合同；
5. `40-runtime` 到 `70-operations` 查部署、执行、交付、数据和运维；
6. `80-verification` 查系统如何证明这些描述仍与现实一致。

不认识的词先查 [`glossary.md`](glossary.md)。只需要理解一个子系统时，读本页、对应分区 canon，再按
索引下钻即可，不需要从头读完所有章节。

## 文档纪律

- 每个分区恰有一篇 canon，总述本区责任、边界和运行模型；
- `owns` 将分区责任闭集分配给章节，避免遗漏和重复建章；
- 每篇至少有三个可解析的仓根代码锚点，结论必须落到当前实现；
- 术语只在词表定义，章节首次使用时链接；
- 不设机械的篇数或行数上限，但新增内容必须带来新的读者问题、责任边界或运行合同；可由现有章节
  清楚表达的内容应合并，重复表格、同义介绍和历史叙述应删除。

## 章节

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### 00-system/ — OC 解决什么问题，系统由哪些部分组成，一次工作怎样贯穿全链路

| 文件 | 摘要 |
|---|---|
| [`00-system/system.md`](00-system/system.md) | OC 是 Contexture 模块化业务应用：人和外部 Agent 共用 owner API，Work 管工作与租约，Project 管长期上下文，Architecture MCP 独立披露结构。 |
| &nbsp;&nbsp;↳ [`00-system/flows.md`](00-system/flows.md) | 项目材料、交互式 Agent 和租约工作都经相同 owner API；Agent 自主执行，OC 负责授权、依赖、问答、控制意图和证据终态。 |
| &nbsp;&nbsp;↳ [`00-system/topology.md`](00-system/topology.md) | Web 和桌面界面连接同一个 OC App；业务运行时与外部 Agent 分离，私有云增加 HTTPS edge，Architecture 披露服务独立。 |

### 10-application/ — 单体内部如何组合能力、约束依赖、渐进披露上下文并执行安全策略

| 文件 | 摘要 |
|---|---|
| [`10-application/application.md`](10-application/application.md) | Contexture 声明能力，owner Module 解释业务事实；Runtime 与独立 Architecture 使用不同的应用和认证入口。 |
| &nbsp;&nbsp;↳ [`10-application/capabilities.md`](10-application/capabilities.md) | Role、Skill、Tool 和 Resource 形成可编译的能力树；资源动作在 owner module 内声明，不形成第二个执行中枢。 |
| &nbsp;&nbsp;↳ [`10-application/composition.md`](10-application/composition.md) | ApplicationServices 共享模块用例，OcApplicationRuntime 管连接生命周期；HTTP 和 Runtime MCP 是平级入站适配器。 |
| &nbsp;&nbsp;↳ [`10-application/context.md`](10-application/context.md) | Task Context 归 Work 并独立于 Project；执行 Role 按 DAG 成员关系选择，长期文档通过 Project 知识提升进入受治理目标。 |
| &nbsp;&nbsp;↳ [`10-application/security.md`](10-application/security.md) | Host 验证凭据并绑定请求身份，Authorization 提供实时资源裁决；披露选择、动作指令与服务端授权相互独立。 |

### 20-modules/ — owner Module 分别拥有哪类事实，又怎样协作完成业务用例

| 文件 | 摘要 |
|---|---|
| [`20-modules/modules.md`](20-modules/modules.md) | 十个业务模块按事实权威分界并与前端一级入口对应；能力树、HTTP、文件视图和 Agent 动作都是公开面的投影，不产生重复业务模型。 |
| &nbsp;&nbsp;↳ [`20-modules/automation.md`](20-modules/automation.md) | Automation 是一个模块六个组件：inbox（消息）、router（中控）、schedules（定时）、delivery（推送与唤醒）、sources（外部事件）、reports（Agent 上报）；别的模块只经 MessageSink 写消息，执行归 Work；OC 不带模型，不为定时设计时器。托管（驾驶本机 Agent）不在本模块，在桌面应用的托管组件里。 |
| &nbsp;&nbsp;↳ [`20-modules/collaboration.md`](20-modules/collaboration.md) | Account 管身份凭据，Authorization 管实时资源裁决，Team 管可复用能力与审核草稿，Audit 管收据。 |
| &nbsp;&nbsp;↳ [`20-modules/governance.md`](20-modules/governance.md) | System 模块拥有实例地址与更新、健康、接入交付合同与套餐；Agent 的常驻上报归 Automation 的 reports 组件。 |
| &nbsp;&nbsp;↳ [`20-modules/information.md`](20-modules/information.md) | Automation 的 sources 组件拥有外部事件、分流轨迹和投递意图；外部处理器与连接目录的存在不等于现场连接成功。 |
| &nbsp;&nbsp;↳ [`20-modules/knowledge.md`](20-modules/knowledge.md) | Project 管笔记、资源及六文种长期文档，Work 管独立 Task Context，Space 提供回 owner 的文件视图而非另一份知识权威。 |
| &nbsp;&nbsp;↳ [`20-modules/message.md`](20-modules/message.md) | Automation 的 inbox 组件维护 principal 的持久收件事实；Producer 只经 MessageSink 写入，业务对象和通知通道分别保有自己的权威。 |
| &nbsp;&nbsp;↳ [`20-modules/portfolio.md`](20-modules/portfolio.md) | Project 组织长期上下文；Agent 模块的会话把有授权的来源证据转换为可审阅 owner 操作。 |
| &nbsp;&nbsp;↳ [`20-modules/work-planning-two-stage-disclosure.md`](20-modules/work-planning-two-stage-disclosure.md) | 规划先筛选 Team Profile 描述再检查候选结构，以 digest 校验的预览提交原生 Task DAG，并记录精确分配与版本证据。 |
| &nbsp;&nbsp;↳ [`20-modules/work.md`](20-modules/work.md) | Work 拥有可无项目的 Task、DAG、分配、独立 Context 和执行租约；Agent 经领取合同执行，Autopilot 是独立会话驱动进程。 |

### 30-interfaces/ — Agent、人、Task Automation 与 Cockpit 分别通过什么稳定合同访问同一应用

| 文件 | 摘要 |
|---|---|
| [`30-interfaces/interfaces.md`](30-interfaces/interfaces.md) | Runtime MCP 与 Human HTTP 进入同一业务公开面，独立 Architecture MCP 只披露结构，客户端与动作目录不拥有业务执行权威。 |
| &nbsp;&nbsp;↳ [`30-interfaces/action-writing.md`](30-interfaces/action-writing.md) | An action is a procedure a person hands to their own Agent with one copied sentence; this guide sets how its five texts are written, where an action sits, how consent is obtained, with a template and a review checklist. |
| &nbsp;&nbsp;↳ [`30-interfaces/cockpit-floorplan-system-v1.md`](30-interfaces/cockpit-floorplan-system-v1.md) | 共享路由清单将对象选择映射到页面家族；URL、局部状态、焦点和端限制分别控制刷新恢复、详情呈现与可用性。 |
| &nbsp;&nbsp;↳ [`30-interfaces/cockpit.md`](30-interfaces/cockpit.md) | Client 与 Web 复用 Workspace 路由、查询和业务工作面；人类操作经 /v1 到 owner，界面声明、交付产物和实例可用性分别验证。 |
| &nbsp;&nbsp;↳ [`30-interfaces/contextoctopus-visual-system.md`](30-interfaces/contextoctopus-visual-system.md) | 官网、共享工作区、原生宿主与静态手册共享品牌标记和语义基础，但保留独立组件、资源和交付边界。 |
| &nbsp;&nbsp;↳ [`30-interfaces/http.md`](30-interfaces/http.md) | HTTP 由闭集路由与专用控制器组成，直接调用模块 API；动作目录只返回 owner-local Skill 的按钮元数据。 |
| &nbsp;&nbsp;↳ [`30-interfaces/mcp-role-map.md`](30-interfaces/mcp-role-map.md) | 以生成的两个独立 MCP 节点目录展示完整 Role 树；节点声明和数量不证明现场连接、执行或发布状态。 |
| &nbsp;&nbsp;↳ [`30-interfaces/mcp.md`](30-interfaces/mcp.md) | Runtime 暴露五个渐进发现及调用工具，独立 Architecture 只有三个披露工具；稳定 ref、展示语言与资源授权分别处理。 |
| &nbsp;&nbsp;↳ [`30-interfaces/task-automation-api.md`](30-interfaces/task-automation-api.md) | Agent 经 work/claim 持租约执行，人经 Work 与 HTTP 查看并控制；独立 Autopilot 使用同一任务权威驱动自己的会话。 |

### 40-runtime/ — 进程、Worker、Task Automation 与外部 Provider 如何部署、调度并保持权威边界

| 文件 | 摘要 |
|---|---|
| [`40-runtime/runtime.md`](40-runtime/runtime.md) | OC App 持有业务与租约，原生实例监督服务进程；独立 Autopilot 在 Agent 机器轮询租约并驱动本机会话。 |
| &nbsp;&nbsp;↳ [`40-runtime/agent-adapters.md`](40-runtime/agent-adapters.md) | MCP 接入目录与 Autopilot 引擎是两份不同合同；连接成功和真实执行分别验收，普通 Agent 由人告诉它去领取任务。 |
| &nbsp;&nbsp;↳ [`40-runtime/integrations.md`](40-runtime/integrations.md) | 原生服务、独立后台入口与 Agent 侧 Autopilot 分别组装；Provider 通过公开边界接入，上报新鲜度不等于控制权。 |
| &nbsp;&nbsp;↳ [`40-runtime/task-automation-runtime.md`](40-runtime/task-automation-runtime.md) | Work 以独占租约管理 Task 执行、人工控制和超时；Autopilot 通过同一合同驱动机器本机会话，不建立另一份完成状态。 |

### 50-delivery/ — 私有实例与已编译的 OC 能力如何被安全、可回滚地安装到用户环境

| 文件 | 摘要 |
|---|---|
| [`50-delivery/delivery.md`](50-delivery/delivery.md) | 原生实例、桌面客户端、Agent MCP 接入和独立 Autopilot 分开交付；Windows-first 发布有签名与原生验收门，源码不等于已发布产品。 |
| &nbsp;&nbsp;↳ [`50-delivery/external-source-supply.md`](50-delivery/external-source-supply.md) | 依赖、固定上游源码、宿主工具与参考材料有独立来源合同；受保护产品包按显式清单与摘要组装，不把开发仓库整体交付。 |
| &nbsp;&nbsp;↳ [`50-delivery/hand-installation.md`](50-delivery/hand-installation.md) | Agent MCP 接入、桌面安装与 Autopilot 安装是独立事务；宿主登记、凭据、文件认领和执行就绪分别留证。 |
| &nbsp;&nbsp;↳ [`50-delivery/instance-deployment.md`](50-delivery/instance-deployment.md) | 原生实例以独立数据根运行 oc-app；Linux 公网放置增加 HTTPS edge 与 systemd；身份认领、更新和备份保持明确边界。 |
| &nbsp;&nbsp;↳ [`50-delivery/linux-center-acquisition.md`](50-delivery/linux-center-acquisition.md) | Linux 自托管具有签名 runtime、官方安装目录与 systemd 生命周期；下载入口取决于已验证 publication，远程客户端只连接受信 HTTPS origin。 |
| &nbsp;&nbsp;↳ [`50-delivery/local-first-personal-product.md`](50-delivery/local-first-personal-product.md) | 完整桌面可建立本机实例或连接已有实例；官方身份、实例授权、业务 Project、执行目录和存储根分别持有自己的状态。 |

### 60-data/ — 每类事实由谁解释、物理上放在哪里、怎样隔离、备份与恢复

| 文件 | 摘要 |
|---|---|
| [`60-data/data.md`](60-data/data.md) | 业务模块解释事实，Storage 管物理边界；当前产品以单实例 SQLite 和 local 正文组合，账户、Project、执行 Workspace 与外部会话不混存为同一种数据。 |
| &nbsp;&nbsp;↳ [`60-data/authorities.md`](60-data/authorities.md) | 单实例 Object DB 由模块分别解释，业务正文在 local 树；官方 Home、机器执行目录和 Agent 会话保留各自权威，投影或收据不复制控制权。 |
| &nbsp;&nbsp;↳ [`60-data/storage.md`](60-data/storage.md) | Catalog 声明受管 store 的路径与策略；当前正文由 local store 承载，原生 ZIP、POSIX owner 备份和官方 Home 备份有不同覆盖与恢复前提。 |

### 70-operations/ — 系统如何声明期望状态、观察现场、诊断故障并安全地执行运维动作

| 文件 | 摘要 |
|---|---|
| [`70-operations/operations.md`](70-operations/operations.md) | 用户原生实例、仓库 core 环境和官方发布各有生命周期；声明、观察、业务回执与执行动作分开，不以目录或 CI 定义冒充在线状态。 |
| &nbsp;&nbsp;↳ [`70-operations/observability.md`](70-operations/observability.md) | 存活、原生就绪、账户完成、派发可达、业务完成和发布验收分别给证据；请求读收据，缺失或过时信号不推断为健康。 |

### 80-verification/ — 系统如何用分层证据证明代码、接口、生成物、安装和文档仍然一致

| 文件 | 摘要 |
|---|---|
| [`80-verification/verification.md`](80-verification/verification.md) | 验证依次覆盖模块规则、应用编译、HTTP/MCP、生成物、用户旅程和发布安装；每种结果只证明其实际执行的合同。 |
| &nbsp;&nbsp;↳ [`80-verification/documentation.md`](80-verification/documentation.md) | README、Product、Handbook、Design 共享代码事实，分别拥有全景、产品承诺、用户旅程和实现解释；能力映射与本地链接门约束跨层引用。 |
| &nbsp;&nbsp;↳ [`80-verification/e2e.md`](80-verification/e2e.md) | E2E 从可见页面验证请求、权威终态与刷新后持久性；contract 证明隔离合同，full 只证明显式绑定的真实现场。 |
<!-- DOC-INDEX:END -->
