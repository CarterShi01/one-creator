# 术语表

OC 专有名词的唯一定义处。这里只回答“是什么”；实现和边界展开在对应章节。

### 一级公民

一类拥有独立事实、标识、生命周期和治理规则的产品对象。实现上由一个 owner
[Module](#module)负责；“一级公民”不是 Python 基类或自动编译协议。

### Module

`oc_app/modules/<name>` 下的一条业务边界。一个 Module 独占一类事实和规则，并只通过自己的
[Module API](#module-api)与入站面或其他 Module 通信。

### Module API

Module 在 `api/` 暴露的进程内业务合同：稳定的 Command、Query、DTO 与公开错误。它不是 HTTP，
也不暴露 Application、Domain、Repository 或 Provider 类型。

### Capability

Agent 可发现的 Contexture `Role / Skill / Tool` 声明，住 `oc_app/capabilities/<name>`。Capability
负责导航、schema 与调用翻译；业务事实和规则属于同名 Module。

### Application

Module 内实现用例的层：处理授权、事务、幂等、跨对象协调和 outbound Port，并调用 Domain。

### Domain

Module 内不依赖框架和 I/O 的业务层：实体、值对象、状态机、不变量与业务政策。

### Adapter

把 Module 的 Port 接到具体技术或外部 authority 的实现，如 Object DB、Storage、Git、Kanboard、
Prefect、Hermes 或外部 HTTP API。Adapter 翻译外部形状，不决定业务策略。

### Host

拥有一个进程的启动、生命周期、监听和协议 mount 的运行容器。Host 不拥有业务事实，也不直接访问
业务 Module；具体对象图由 Bootstrap 装配。

### truth

某类事实的唯一权威及其 owner。权威可以是 OC 自己的数据库/文件，也可以是外部系统；Projection、
Observation、Cache 和 Recovery evidence 都不是第二份 truth。

### operator

对某类系统能力负责的业务角色，不等于发起本次调用的 principal，也不等于实际执行的 Hand。

### approval

高影响操作执行前必须满足的可信人工或政策凭据。客户端布尔参数、Agent 自己的确认和认证成功都不能
代替业务 approval receipt。

### WorkItem

一次完整业务改变的最小持久单元：有目标、有验收、有 ledger。它是“这件事做完了没有”的答案所在。

### Work Unit

一个 WorkItem 在 Storage 中对应的目录，装它这一期的上下文、产出、证据与 Backlog 地址。

### Backlog

Work Unit 的卡片及依赖图。当前由 WorkPlan Module 通过 Kanboard adapter 读写。

### Project

一条持续的工作线。它给 WorkItem 提供归属，并划定成员、可见性、组件和上下文边界。

### Goal

一个有终点的业务目标；Area 则是持续维护的注意力领域。Goal 回答为什么开展一条工作线。

### Project Intent

Project 内部的规范图：节点和带类型的边表达“这个项目内部什么该是什么样”，不新增业务层级。

### Team

业务 Profile、Skill、Tool 与 Hand 的声明，以及 Squad、Placement、DraftDecision 等运行治理。它回答
谁来做和能调用什么，不拥有工作完成事实。

### Hand

实际执行工作的 Agent 运行时。Claude Code、Codex、Hermes 是平级且可替换的 Hand kind。

### OC App MCP

OC App 在 `/mcp` 暴露的 Agent 入站面。它由 Contexture Capability 编译而成，与人面 HTTP 和 Runner
机器协议共享 Module API 对象图，但不是独立业务服务。

### Brain MCP

[OC App MCP](#oc-app-mcp) 的产品语义称呼；当前指同一个 `:8932/mcp` endpoint，不是独立进程或数据层。

### Agent Profile

Team Capability 中声明的一种业务身份：职责、Skill、Tool 和 Hand 选择。它在 OC App 运行时成为
Contexture Role；Distribution 不复制第二份业务 Profile 模型。

### Distribution

把目标无关的 OC 发布物装进 Claude Code、Codex、Hermes 等生态的流水线，并用 ledger 管理安装、
升级、回滚和卸载。

### Cockpit

给人的座舱：从公开 Module HTTP 查询组装接收者投影，把系统状态压缩成可决策摘要，并把动作路由回
OC App；它不拥有业务 truth。

### Runner

outbound-only 自动执行 Worker。它用 machine credential 从 OC App 领取工作，在隔离 workspace 中
运行 Hand，并通过机器协议写回结果。

### Agent Node

一个执行席位带 TTL 的在场观测。缺行或过期读作 unknown；它不是声明出来的 Hand，也不是任务权威。

### Candidate

有真实 Agent 活动、却还没有 `.oc/project` 锚的目录。它是观测差集，每次重算，不是持久业务清单。

### Provider

常驻的外部能力提供方。Hermes 同时可作为 Hand，并提供 cron、会话和 Agent runtime 能力。

### Storage

统一托管真相物理位置的底座：地址、介质、隔离、原子性、备份和恢复。它不解释业务语义。

### Storage Catalog

逻辑存储位到物理位置、介质、托管与恢复边界的地址簿。

### principal

Host 验证凭据后绑定到一次请求的身份主体。数据和能力按它的 claims、scope 与 Module 规则隔离。

### canon

一根设计枝干的当前真相源章节。Canon 只写终态；决策史属于 ADR，未落地方案属于 brief。
