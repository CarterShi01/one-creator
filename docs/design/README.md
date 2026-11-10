---
doc: design-index
title: "OC 系统设计文档"
status: current
last_reconciled: "2026-11-10"
---

# OC 系统设计文档

本目录是 OC 当前架构的连贯技术说明。它写“系统现在怎样组成和运行”，不记录决策过程，也不描述尚未
落地的方案。决策原因在 [`docs/adr`](../adr/README.md)，未来方案在 [`docs/briefs`](../briefs/)，代码是
最终可执行事实。

## 最短介绍

OC 是一个面向超级个体的上下文与执行系统。它把目标、项目、工作、知识和团队保存在明确的业务边界中，
再针对人、交互式 Agent 和自动 Task 执行编译不同分辨率的投影。自动 Task 由 Agent 经 MCP 领取并持租约
执行；OC 不运行 Agent，也不运行或触发 Agent 上的自动化，只记录它们。

新 `oc_app` 是基于 [Contexture](glossary.md#contexture) 构建的能力型模块化单体。Contexture 提供
Role / Skill / Tool / Resource 声明、惰性应用编译、依赖注入、渐进披露与 MCP 投影；`oc_app/modules/` 下的 owner
Module 提供业务用例、不变量、授权和数据端口。框架项目可从
[`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture) 继续阅读，本仓依赖与入口在
`pyproject.toml:7` 和 `oc_app/bootstrap/application.py:46`。

```text
Hand ── Contexture MCP（含 work/claim）─┐
Human ── Cockpit/HTTP ─────────────────┴─► OC App :8932 ─► Module APIs ─► Domain + Adapters
                                                                │
                                                                ├─► Storage / external authorities
                                                                └─► Message ─► 唤醒 Agent / 提醒人
```

## 阅读路线

1. `00-system` 建立目的、拓扑和端到端旅程；
2. `10-application` 解释 Contexture 与模块化单体怎样组合；
3. `20-modules` 查业务事实的 owner 与协作关系；
4. `30-interfaces` 查 MCP、HTTP、领任务与派发和 Cockpit 合同；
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
| [`00-system/system.md`](00-system/system.md) | OC 用 Contexture 暴露业务能力，Work 保存 Task/DAG 与执行租约，Agent 经 MCP 领取并完成 Task，并通过独立 Architecture MCP 披露全局结构。 |
| &nbsp;&nbsp;↳ [`00-system/flows.md`](00-system/flows.md) | 三条入口共享 OC 业务边界；自动 Task 由 Agent 经 MCP 领取并持租约执行，OC 用 Message 唤醒 Agent。 |
| &nbsp;&nbsp;↳ [`00-system/topology.md`](00-system/topology.md) | OC App 是唯一服务进程，Work 管 Task 与执行租约；Agent 在自己的环境里运行并主动连接 OC。 |

### 10-application/ — 单体内部如何组合能力、约束依赖、渐进披露上下文并执行安全策略

| 文件 | 摘要 |
|---|---|
| [`10-application/application.md`](10-application/application.md) | OC Runtime 与 Architecture 使用两套独立 Contexture Application：前者绑定业务执行，后者只渐进披露静态架构事实。 |
| &nbsp;&nbsp;↳ [`10-application/capabilities.md`](10-application/capabilities.md) | Capability 用 Contexture 原生树表达责任；内部 Tool 直调 Module API，外部 MCP Tool 由固定合同和 McpBinding 经统一 Channel 执行。 |
| &nbsp;&nbsp;↳ [`10-application/composition.md`](10-application/composition.md) | Bootstrap 用普通 ApplicationServices 共享内部对象图，用 OcApplicationRuntime(Channels) 只管理真正的外部连接生命周期。 |
| &nbsp;&nbsp;↳ [`10-application/context.md`](10-application/context.md) | Work 以 Execution Role 和 Publication 收口 Task 结果；Task Context 与长期知识都使用 Project Resource 地址，Root 再提交受治理的知识提升。 |
| &nbsp;&nbsp;↳ [`10-application/security.md`](10-application/security.md) | Host 认证凭据并绑定请求 principal，owner Module 执行资源授权；高影响写操作再叠加审批、幂等、CAS 与审计。 |

### 20-modules/ — owner Module 分别拥有哪类事实，又怎样协作完成业务用例

| 文件 | 摘要 |
|---|---|
| [`20-modules/modules.md`](20-modules/modules.md) | Owner Module 按事实权威切分；Message 拥有 principal 收件事实，Work 同时拥有 Task 与执行租约，Resident 只记录 Agent 上报的自动化。 |
| &nbsp;&nbsp;↳ [`20-modules/collaboration.md`](20-modules/collaboration.md) | 协作模块把身份凭据、团队能力、Agent 种类目录与审计收据分开治理；OC 不保存 Agent 的会话。 |
| &nbsp;&nbsp;↳ [`20-modules/governance.md`](20-modules/governance.md) | 系统治理模块分别管理物理底座、内部运营投影和交付能力；OC 没有日程功能，Agent 的定时任务只被记录。 |
| &nbsp;&nbsp;↳ [`20-modules/information.md`](20-modules/information.md) | Information 统一拥有外部事件、Officer 处理轨迹和可靠送达意图；外部 Agent/连接器只提交 transport envelope。 |
| &nbsp;&nbsp;↳ [`20-modules/knowledge.md`](20-modules/knowledge.md) | 项目记忆、长期文档与 Task Context 收敛到 Project Resource；Notebook 保留外部 Markdown/Git Authority。 |
| &nbsp;&nbsp;↳ [`20-modules/message.md`](20-modules/message.md) | Message 拥有面向 principal 的可靠投递、生命周期和收件处置；Human HTTP 与 Runtime MCP 共用同一 Application。 |
| &nbsp;&nbsp;↳ [`20-modules/portfolio.md`](20-modules/portfolio.md) | Project 以 parent、Type 和 Tag 表达结构、强制行为与筛选；Intent 保存项目内部规范图；Source Reconciliation 把授权的 Agent 证据转成精确可审阅的 Owner 计划。 |
| &nbsp;&nbsp;↳ [`20-modules/project-workspace-lifecycle.md`](20-modules/project-workspace-lifecycle.md) | Project Binding、WorkspaceInstance 与 ProjectWorkspace 分别表达目录授权、目录可用性和 Project 当前选中的目录。 |
| &nbsp;&nbsp;↳ [`20-modules/work-planning-two-stage-disclosure.md`](20-modules/work-planning-two-stage-disclosure.md) | Planning shortlists Team Profiles by description, inspects candidate structure without activation, then commits an allocated Task DAG and immutable evidence. |
| &nbsp;&nbsp;↳ [`20-modules/work.md`](20-modules/work.md) | 完整事项直接落成 OC Work 的原生 Task DAG，Root 是唯一汇点；Agent 经 MCP 领取 Task，持租约汇报、提问、提交，OC 只做租约到期回收与「有任务可领」提醒。 |

### 30-interfaces/ — Agent、人、Task Automation 与 Cockpit 分别通过什么稳定合同访问同一应用

| 文件 | 摘要 |
|---|---|
| [`30-interfaces/interfaces.md`](30-interfaces/interfaces.md) | Runtime MCP、Architecture MCP、Human HTTP 与 Cockpit 分别服务 Agent、架构决策和人类界面；它们共享概念但不共享执行面。 |
| &nbsp;&nbsp;↳ [`30-interfaces/cockpit-floorplan-system-v1.md`](30-interfaces/cockpit-floorplan-system-v1.md) | Cockpit Next 用 F0–F10 页面家族把稳定路由、对象层级、响应式布局和恢复语义编译为桌面与移动 Web 工作面。 |
| &nbsp;&nbsp;↳ [`30-interfaces/cockpit.md`](30-interfaces/cockpit.md) | 客户端是完整前端主入口，Web 是兼容适配；两者复用 Workspace 内核、独立发布，直接调用 OC App 唯一的人类 API `/v1`。 |
| &nbsp;&nbsp;↳ [`30-interfaces/contextoctopus-visual-system.md`](30-interfaces/contextoctopus-visual-system.md) | One brand language, a plain-language public website with its own signed-in home, a complete client-first frontend, shared Workspace features, and thin native OC chrome. |
| &nbsp;&nbsp;↳ [`30-interfaces/http.md`](30-interfaces/http.md) | Human HTTP 用显式路由把 Cockpit 查询和动作映射到 Module API；没有通用 Tool RPC。 |
| &nbsp;&nbsp;↳ [`30-interfaces/mcp-role-map.md`](30-interfaces/mcp-role-map.md) | 从两个 MCP 的命令面到完整子 Role 树，统一展示职责、Skill 与 Tool 数量。 |
| &nbsp;&nbsp;↳ [`30-interfaces/mcp.md`](30-interfaces/mcp.md) | Runtime `/mcp` 提供渐进发现与业务执行；独立 Architecture `/architecture/mcp` 只提供渐进查询和 Brain Prompt。 |
| &nbsp;&nbsp;↳ [`30-interfaces/task-automation-api.md`](30-interfaces/task-automation-api.md) | Agent 经 Runtime MCP 的 work/claim 领取并提交 Task，人经 Work 工具与 /v1/work/lease、/v1/work/dispatch 查看和控制租约。 |

### 40-runtime/ — 进程、Worker、Task Automation 与外部 Provider 如何部署、调度并保持权威边界

| 文件 | 摘要 |
|---|---|
| [`40-runtime/runtime.md`](40-runtime/runtime.md) | OC App 拥有 Task、租约与业务事实；外部 Agent 拥有自己的模型、会话与自动化，经 MCP 领取 Task 并持租约执行。 |
| &nbsp;&nbsp;↳ [`40-runtime/agent-adapters.md`](40-runtime/agent-adapters.md) | Agent 种类目录只记身份；接入目录声明连接档位与唤醒方式；Agent 用 oc enroll 接入 MCP，再按 /api/setup 的 dispatch 段设置唤醒并领取 Task。 |
| &nbsp;&nbsp;↳ [`40-runtime/integrations.md`](40-runtime/integrations.md) | Provider 通过 owner-local Port/Adapter 接入；Resident 只记录 Agent 上报的 Provider、自动化与连接。 |
| &nbsp;&nbsp;↳ [`40-runtime/task-automation-runtime.md`](40-runtime/task-automation-runtime.md) | Agent 经 MCP 的 work/claim 领取自动 Task 并持租约执行；租约到期回收，连续过期阻塞；OC 用 Message 通知有任务可领。 |

### 50-delivery/ — 私有实例与已编译的 OC 能力如何被安全、可回滚地安装到用户环境

| 文件 | 摘要 |
|---|---|
| [`50-delivery/delivery.md`](50-delivery/delivery.md) | 桌面只启动或连接主 OC；Agent 按指引主动运行 Distribution 接入 MCP，再经 MCP 领取 Task；OC 不在任何机器上安装或运行 Agent。 |
| &nbsp;&nbsp;↳ [`50-delivery/external-source-supply.md`](50-delivery/external-source-supply.md) | 外部来源按包依赖、固定源码、运行时工具和研究引用四种模式供给；上游正文不以普通 Git 文件混入 OC 自有源码。 |
| &nbsp;&nbsp;↳ [`50-delivery/hand-installation.md`](50-delivery/hand-installation.md) | 下载 OC 后启动或连接主脑；Agent 按同一指引主动执行一次接入，Client 与 MCP 登记保留可恢复事务。 |
| &nbsp;&nbsp;↳ [`50-delivery/instance-deployment.md`](50-delivery/instance-deployment.md) | 三种入口共用同一套私有实例生命周期；Deployment 安装服务端，Distribution 只连接 Agent，版本与付费不改变基础运维能力。 |
| &nbsp;&nbsp;↳ [`50-delivery/linux-center-acquisition.md`](50-delivery/linux-center-acquisition.md) | 官网以一条经校验的安装命令交付 Linux 中心；桌面只粘贴 HTTPS origin 并登录，云 Marketplace 独立保持未开放。 |
| &nbsp;&nbsp;↳ [`50-delivery/local-first-personal-product.md`](50-delivery/local-first-personal-product.md) | 50-delivery/local-first-personal-product.md |

### 60-data/ — 每类事实由谁解释、物理上放在哪里、怎样隔离、备份与恢复

| 文件 | 摘要 |
|---|---|
| [`60-data/data.md`](60-data/data.md) | 业务 owner 解释事实，Storage Catalog 解释物理 custody；Object DB、Git 文本、普通目录与外部 Provider authority 按增长、事务和恢复需求分别托管。 |
| &nbsp;&nbsp;↳ [`60-data/authorities.md`](60-data/authorities.md) | OC 保存自身业务数据、Task 与执行租约；Agent 的会话与外部系统的原始状态不进入 OC。 |
| &nbsp;&nbsp;↳ [`60-data/storage.md`](60-data/storage.md) | Storage Catalog 以版本化 layout 将 store id 和 scope 参数解析到 OC_STORAGE_ROOT 下的受管路径，并统一执行边界、激活、健康、备份与恢复政策。 |

### 70-operations/ — 系统如何声明期望状态、观察现场、诊断故障并安全地执行运维动作

| 文件 | 摘要 |
|---|---|
| [`70-operations/operations.md`](70-operations/operations.md) | 运维目录和部署事实保持内部投影；独立 Architecture 只读取显式设计声明，不把现场或目录变成产品 Role。 |
| &nbsp;&nbsp;↳ [`70-operations/observability.md`](70-operations/observability.md) | 存活、依赖健康、Agent 可达性、业务状态和验证收据各自独立；页面查询保留 unknown/unavailable，不把缺信号解释为正常。 |

### 80-verification/ — 系统如何用分层证据证明代码、接口、生成物、安装和文档仍然一致

| 文件 | 摘要 |
|---|---|
| [`80-verification/verification.md`](80-verification/verification.md) | 验证从纯规则、模块边界、Contexture 编译和生成物漂移逐级扩展到 Kanboard、Work 租约与真实模型旅程。 |
| &nbsp;&nbsp;↳ [`80-verification/documentation.md`](80-verification/documentation.md) | 设计文档只写当前系统，按九个读者分区组织；schema、canon、owns、活锚点、术语与生成索引共同防止遗漏、重复和漂移。 |
| &nbsp;&nbsp;↳ [`80-verification/e2e.md`](80-verification/e2e.md) | 系统 E2E 只从 Cockpit Next 进入；对外按检查改动、发布验证、线上验收、查看和清理操作，内部才选择 isolated/live 证据。 |
<!-- DOC-INDEX:END -->
