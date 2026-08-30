---
doc: design-index
title: "OC 系统设计文档"
status: current
last_reconciled: "2026-08-27"
---

# OC 系统设计文档

本目录是 OC 当前架构的连贯技术说明。它写“系统现在怎样组成和运行”，不记录决策过程，也不描述尚未
落地的方案。决策原因在 [`docs/adr`](../adr/README.md)，未来方案在 [`docs/briefs`](../briefs/)，代码是
最终可执行事实。

## 最短介绍

OC 是一个面向超级个体的上下文与执行系统。它把目标、项目、工作、知识、团队和运行现场保存在明确的
业务边界中，再针对人、交互式 Agent 和自动 Runner 编译不同分辨率的投影。

新 `oc_app` 是基于 [Contexture](glossary.md#contexture) 构建的能力型模块化单体。Contexture 提供
Role / Skill / Tool / Resource 声明、惰性应用编译、依赖注入、渐进披露与 MCP 投影；二十一个 owner
Module 提供业务用例、不变量、授权和数据端口。框架项目可从
[`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture) 继续阅读，本仓依赖与入口在
`pyproject.toml:7` 和 `oc_app/bootstrap/application.py:46`。

```text
Hand ── Contexture MCP ─┐
Human ── Cockpit/HTTP ──┼─► OC App :8932 ─► Module APIs ─► Domain + Adapters
Runner ── Machine API ──┘                         │
                                                 └─► Storage / external authorities
```

## 阅读路线

1. `00-system` 建立目的、拓扑和端到端旅程；
2. `10-application` 解释 Contexture 与模块化单体怎样组合；
3. `20-modules` 查业务事实的 owner 与协作关系；
4. `30-interfaces` 查 MCP、HTTP、Runner API 和 Cockpit 合同；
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
| [`00-system/system.md`](00-system/system.md) | OC 以交互 Hand、Runner 自动执行和 Resident Hermes 三条主线路共享一个 Contexture 应用对象图，并以清晰的业务、协议、运行与数据边界保持可替换性。 |
| &nbsp;&nbsp;↳ [`00-system/flows.md`](00-system/flows.md) | 交互 Hand、Runner 自动执行和 Resident Hermes 三条使用主线路展示同一逻辑工作空间如何经不同生命周期被使用而不分叉。 |
| &nbsp;&nbsp;↳ [`00-system/topology.md`](00-system/topology.md) | OC Runtime 是业务与用户上下文门面，独立 Architecture 是只读决策面；Hands 管理执行资源，Omnigent 是其当前 Provider。 |

### 10-application/ — 单体内部如何组合能力、约束依赖、渐进披露上下文并执行安全策略

| 文件 | 摘要 |
|---|---|
| [`10-application/application.md`](10-application/application.md) | OC Runtime 与 Architecture 使用两套独立 Contexture Application：前者绑定业务执行，后者只渐进披露静态架构事实。 |
| &nbsp;&nbsp;↳ [`10-application/capabilities.md`](10-application/capabilities.md) | Capability 用 Contexture Role、Skill、Tool 与 Resource 描述可发现的 Agent 接口，并通过同名 Module API 执行业务；声明树不是第二套业务模型。 |
| &nbsp;&nbsp;↳ [`10-application/composition.md`](10-application/composition.md) | Bootstrap 只在一处声明 Contexture 应用和 ApplicationServices，对象图惰性构造、请求身份调用期解析、Host 生命周期与业务生命周期分离。 |
| &nbsp;&nbsp;↳ [`10-application/context.md`](10-application/context.md) | Context 是 Goal、Project、WorkItem 持有的 child Role；它按派生类 instruction 渐进披露，并把长期或跨机器协作信息读写到明确的 Storage authority。 |
| &nbsp;&nbsp;↳ [`10-application/security.md`](10-application/security.md) | Host 认证凭据并绑定请求 principal，owner Module 执行资源授权；高影响写操作再叠加审批、幂等、CAS 与审计。 |

### 20-modules/ — owner Module 分别拥有哪类事实，又怎样协作完成业务用例

| 文件 | 摘要 |
|---|---|
| [`20-modules/modules.md`](20-modules/modules.md) | Owner Module 组成按事实权威切分的模块化单体；每类事实只有一个解释者，跨模块协作只经过公开 Module API。 |
| &nbsp;&nbsp;↳ [`20-modules/collaboration.md`](20-modules/collaboration.md) | 协作模块把身份凭据、团队能力、对话、Agent 运行与审计收据分开治理，防止聊天或 Profile 成为万能业务容器。 |
| &nbsp;&nbsp;↳ [`20-modules/governance.md`](20-modules/governance.md) | 系统治理模块分别管理运行观测、物理底座、内部运营投影、定时委托和交付能力；Architecture 暂停。 |
| &nbsp;&nbsp;↳ [`20-modules/knowledge.md`](20-modules/knowledge.md) | Memory 管长期语义追加，Notebook 适配外部知识库，Content Ingress 负责材料分类与路由；三者不复制彼此正文。 |
| &nbsp;&nbsp;↳ [`20-modules/portfolio.md`](20-modules/portfolio.md) | Goal 给出持续领域与有终点目标，Project 划定持续工作线，Project Intent 保存项目内部规范图；三者通过 ref 关联而不互相吞并。 |
| &nbsp;&nbsp;↳ [`20-modules/work.md`](20-modules/work.md) | 一个业务 DAG、一个运行资源权威、一个自动化尝试权威；OC 只保留薄关联。 |

### 30-interfaces/ — Agent、人、Runner 与 Cockpit 分别通过什么稳定合同访问同一应用

| 文件 | 摘要 |
|---|---|
| [`30-interfaces/interfaces.md`](30-interfaces/interfaces.md) | MCP、人面 HTTP、Runner Machine API 与 Cockpit 是同一 OC App 的四种接收者接口；它们共享 Module API 和 principal，不共享协议合同。 |
| &nbsp;&nbsp;↳ [`30-interfaces/cockpit.md`](30-interfaces/cockpit.md) | Cockpit 业务页经 Panel 查询 OC App；Runtime Workbench 由浏览器直连 Omnigent origin。Panel 不代理运行流量，也不拥有任一侧状态。 |
| &nbsp;&nbsp;↳ [`30-interfaces/http.md`](30-interfaces/http.md) | Human HTTP 用显式路由把 Cockpit 所需查询和动作映射到 Module API；没有通用 Tool RPC，也不泄漏 Application 或 Repository 类型。 |
| &nbsp;&nbsp;↳ [`30-interfaces/mcp-role-map.md`](30-interfaces/mcp-role-map.md) | 从两个 MCP 的命令面到完整子 Role 树，统一展示职责、Skill 与 Tool 数量。 |
| &nbsp;&nbsp;↳ [`30-interfaces/mcp.md`](30-interfaces/mcp.md) | Runtime `/mcp` 提供渐进发现与业务执行；独立 Architecture `/architecture/mcp` 只提供渐进查询和 Brain Prompt。 |
| &nbsp;&nbsp;↳ [`30-interfaces/runner-api.md`](30-interfaces/runner-api.md) | Runner Machine API 是三个闭集：五条 Card 路由、五条 Hands Session 路由和四条 WorkExecution orchestration 路由；它不提供通用 Tool RPC。 |

### 40-runtime/ — 进程、Worker、Runner 与外部 Provider 如何部署、调度并保持权威边界

| 文件 | 摘要 |
|---|---|
| [`40-runtime/runtime.md`](40-runtime/runtime.md) | OC App 维护业务上下文，Omnigent 维护 Agent Runtime，Prefect 维护 durable flow，Resident Hermes 保持常驻身份；四者并存且互不镜像真相。 |
| &nbsp;&nbsp;↳ [`40-runtime/integrations.md`](40-runtime/integrations.md) | Provider 通过 application Port 与 owner-local Adapter 接入；Host/Worker 管生命周期，反腐层把 Provider-native 形状限制在边缘。 |
| &nbsp;&nbsp;↳ [`40-runtime/runner.md`](40-runtime/runner.md) | Runner 以 Prefect 保持 flow；Omnigent lane 经 Hands 管 Session、经 WorkExecution 管 ordering，并直连运行面观察和 HITL。 |

### 50-delivery/ — 一个已编译的 OC 能力如何被安全、可回滚地安装进不同 Hand

| 文件 | 摘要 |
|---|---|
| [`50-delivery/delivery.md`](50-delivery/delivery.md) | OC Client 是 OC App 在用户 OS account 上的本地 client/collector；Distribution 为它和各 Hand 编译可回滚 release，用户只在一次 curl bootstrap 时感知本地安装。 |
| &nbsp;&nbsp;↳ [`50-delivery/hand-installation.md`](50-delivery/hand-installation.md) | 一次 curl bootstrap 安装并登录 OC Client、注册已检测 Hand；之后本机生命周期全部由 Agent 内命令驱动，安装仍是可重复事务。 |

### 60-data/ — 每类事实由谁解释、物理上放在哪里、怎样隔离、备份与恢复

| 文件 | 摘要 |
|---|---|
| [`60-data/data.md`](60-data/data.md) | 业务 owner 解释事实，Storage Catalog 解释物理 custody；Object DB、Git 文本、普通目录与外部 Provider authority 按增长、事务和恢复需求分别托管。 |
| &nbsp;&nbsp;↳ [`60-data/authorities.md`](60-data/authorities.md) | OC Object DB 承载业务结构与最小 Runtime binding；Omnigent、Markdown/Git、Notebook、Kanboard、Prefect 与 Provider Home 各自保留 authority。 |
| &nbsp;&nbsp;↳ [`60-data/storage.md`](60-data/storage.md) | Storage Catalog 以版本化 layout 将 store id 和 scope 参数解析到 OC_STORAGE_ROOT 下的受管路径，并统一执行边界、激活、健康、备份与恢复政策。 |

### 70-operations/ — 系统如何声明期望状态、观察现场、诊断故障并安全地执行运维动作

| 文件 | 摘要 |
|---|---|
| [`70-operations/operations.md`](70-operations/operations.md) | 运维目录和部署事实保持内部投影；独立 Architecture 只读取显式设计声明，不把现场或目录变成产品 Role。 |
| &nbsp;&nbsp;↳ [`70-operations/observability.md`](70-operations/observability.md) | 存活、依赖健康、席位在场、业务状态和验证收据各自独立；页面查询保留 unknown/unavailable，不把缺信号解释为正常。 |

### 80-verification/ — 系统如何用分层证据证明代码、接口、生成物、安装和文档仍然一致

| 文件 | 摘要 |
|---|---|
| [`80-verification/verification.md`](80-verification/verification.md) | 验证从模块纯规则、架构依赖、Contexture 编译和协议合同逐级扩到真实 Host、安装、live Hand、Runner 与模型内容收据。 |
| &nbsp;&nbsp;↳ [`80-verification/documentation.md`](80-verification/documentation.md) | 设计文档只写当前系统，按九个读者分区组织；schema、canon、owns、活锚点、术语与生成索引共同防止遗漏、重复和漂移。 |
| &nbsp;&nbsp;↳ [`80-verification/e2e.md`](80-verification/e2e.md) | E2E 同时覆盖统一 Host、Bearer 身份、Contexture 四网关、安装后的真实 Hand、Runner 机器轴和真实模型回答内容，并保存可审计报告。 |
<!-- DOC-INDEX:END -->
