---
doc: design
title: "OC 顶层模块架构 — Domain 真相 · Brain MCP/Agent Profile 双投影 · Distribution 交付"
status: current
summary: "OC 顶层代码按三层组织：各 Domain 持有事实与操作语义；brain-mcp 与 agent-profile 平级地投影机器可调用面和 Agent 身份面；distribution 只消费两者的公开制品并适配 Claude Code、Codex、Cursor、Hermes 等 Hand。Team 保持 Role/Skill/Resource/selector/binding/hand 核心抽象，System Profile 不再绕经 Team。"
canon: top-level-module-architecture
adrs: ["0117", "0115", "0113", "0112", "0110", "0103", "0101", "0099", "0055", "0036", "0034"]
last_reconciled: "2026-08-16"
---

# OC 顶层模块架构

## 0. 本章裁定什么

本章是 OC **顶层目录、核心概念、所有权和依赖方向**的架构总图。它先固定模块之间的关系，不重复
每个模块内部的字段、协议和迁移批次；联合详细设计见
[`agent-interface-compilation.md`](agent-interface-compilation.md)。

本轮确定的主结构是：

> **各 Domain 持有真相与业务语义；`brain-mcp/` 和新增的 `agent-profile/` 位于同一层，分别投影
> 机器可调用面与 Agent 身份面；`distribution/` 只消费这两个模块发布的目标无关制品，
> 再生成可安装到具体 Hand 的产物。**

`agent-profile/` 已作为一级目录落地；本章描述的是当前 authority 与依赖方向，不再是待建提案。

## 1. 三层总图

```text
L0 · Domain 真相与语义层
──────────────────────────────────────────────────────────────────────
domain/ 元协议
goal/ · project/ · workitem/ · project-intent/ · team/ · infra/
architecture/ · memory/ · desk/ · notebook/ · …

编译边：
Domain Model / Manager / OperatorSpec ──→ Brain MCP + System Profile
Team public MCP Resource view ──────────→ Brain connector surface
Team Role/Skill/Resource + Hand scope ──→ Business Profile

L1 · Agent 接口投影层
──────────────────────────────────────────────────────────────────────
brain-mcp/                                agent-profile/
机器可调用面                              Agent 身份与认知面
Tool · Resource · Connector · Auth        System Profile · Business Profile
       │                                  │
       │ McpClientManifest                │ AgentProfileCatalog
       └──────────────────┬───────────────┘
                          ▼

L2 · 分发、安装与一致性层
──────────────────────────────────────────────────────────────────────
distribution/
resolve · validate · render · bundle · distribute · apply · sync
                          │
            ┌─────────────┼──────────────┬──────────────┐
            ▼             ▼              ▼              ▼
      Claude Code       Codex          Cursor         Hermes / future Hand
```

这张图同时否定三条旧路径：

```text
Domain ─X→ Team ─X→ Brain MCP
Distribution ─X→ Team/core 或任一 Domain 源码
AgentProfile ─X→ 回写 Domain/Team 真相
```

Domain、Team 与投影层之间是**单向编译**，不是互相注册。

## 2. 为什么是三层，而不是把所有东西继续放在 Team

历史上 Team 同时承担了四种角色：

1. 业务组织真相：有哪些业务 Role、Skill、Resource、division、绑定和 Hand 适用范围；
2. System Role 容器：`goal-manager`、`project-manager`、`team-builder` 等；
3. 跨 Hand 编译器：把 Role/Skill/MCP/Command/Hook 渲染到不同 Agent Runtime；
4. 分发器：`oc` 客户端、bundle、下载、安装和同步。

这四件事生命周期不同：

| 事情 | 真相/输入 | 变化原因 | 正确所有者 |
|---|---|---|---|
| 业务角色、经验、资源与适用范围 | Team as-code | 组织、业务能力或支持的 Hand 变化 | `team/` |
| 管理某个 Domain 的系统身份 | Domain Manager + Agent 管理政策 | Domain 操作面或治理方式变化 | `agent-profile/system` |
| 机器可调用 API | Domain operation + 运行时安全边界 | 操作、认证、授权变化 | `brain-mcp/` |
| 针对 Hand 的文件与安装动作 | 两份目标无关制品 + target policy | Agent 生态或目标机器变化 | `distribution/` |

继续塞在 Team 的直接后果是：其他 Domain 为了得到 System Role 必须先登记进 Team，Brain 又从 Team
反射注册或做白名单对账，形成“领域操作经过组织模型才能成为 API”的假层级。拆开后，Team 回到一个普通
Domain；System Profile 与 MCP surface 是同一个 Domain 的两份平级投影。

## 3. Domain 层

### 3.1 `domain/`：一级公民元协议，不是母域

`domain/` 回答“什么构成一个可管理的 Domain”，持有共享的：

- `Citizen` / `Document`：事实形状、identity、字段和 store port；
- `Manager`：读、写、状态迁移、append/amend、compile 等操作语义；
- `OperationSpec`：approval、validators、writes、exposure 和状态；
- `ContextProtocol`：宿主对象怎样声明 Context source/sink/channel；
- `DomainDefinition` / `DomainSurface`：typed metadata 与目标无关公共面；
- 反射生成、manifest/catalog 编译和结构校验。

真正类似“虚基类”的是 `Citizen / Manager / OperationSpec / schema` 这套 Python 元协议；
`DomainDefinition` 已收口无法从类型/decorator 推导的 metadata。具体 Manager 的继承与 `invoke()` 语义未变，
统一派生物是 `.gen/domain-surfaces.v2.json`。

它不拥有任何业务实例，不部署 MCP，不选择 Hand，也不安装文件。依赖方向始终是：

```text
brain-mcp / agent-profile / build tools → domain protocol → concrete Domain
```

具体 Domain 永远不反向 import `brain-mcp/`、`agent-profile/` 或 `distribution/`。

### 3.2 DomainSurface 编译链

```text
domain/ 元协议
  → <domain>/model.py + manager.py + DomainDefinition
  → domain/compiler/build_surfaces.py
  → .gen/domain-surfaces.v2.json
  ├→ Brain SurfaceRegistry/McpClientManifest
  ├→ Agent Profile System projector
  └→ Architecture system model
```

旧的全局 v1 capability catalog 与生成器已经退役。七个 object-model Domain 完全从 typed Manager 反射；
Desk/Memory/Notebook 的小型声明适配仍只服务同一 v2 catalog，不再产生第二份全局目录。

### 3.3 业务与协议 Domain

当前 Domain Manifest 闭集包含十个 owner：

| 一级目录 | 定位 | 主要真相/对象 |
|---|---|---|
| `goal/` | 注意力声明域 | Area、Goal、Focus |
| `project/` | 项目声明与生命周期域 | Project、成员、状态、项目 Context |
| `workitem/` | 一次业务改变与整体验收域 | WorkItem、关注点台账、执行绑定 |
| `project-intent/` | Project 内规范意图图 | typed node/link、Ask/Dream material |
| `team/` | **业务组织与业务能力域** | BusinessRole、BusinessSkill、BusinessResource、组织/选择关系与 Hand 适用范围 |
| `infra/` | OC 内部运行拓扑声明域 | Machine、Hand、Component、Expectation、Procedure |
| `architecture/` | 系统模型与概念归属域 | 功能轴、节点词表、边与 canon 定位 |
| `memory/` | 长期正文域 | Project/global/work-unit memory surface |
| `desk/` | principal 中心文件域 | Desk 文件、目录与版本写入 |
| `notebook/` | 人的联邦知识域 | Notebook/Vault 文档、检索与捕获 |

并非每个 Domain 都必须有 Agent 管理角色。`Manager/operator` 是可选能力；有稳定 Resource 或 mutation
但没有独立治理对话入口的 Domain，可以只发布 DomainSurface。不要为了形式对齐，把存储 service façade
硬包装成 System Profile。

### 3.4 Team 不再是其他 Domain 的注册中心

Team 保持现有业务侧核心抽象：

- Business Role：dev、qa、researcher、product-manager 等；
- Business Skill：软件开发、研究、产品分析等可积累经验；
- Business Resource：skill、业务 MCP、cc-plugin 等可供 Role 选择的资源；
- 业务组织标签、division、Role/Resource selector、binding 和组合；
- `hand` 轴与 Hand descriptor，以及 Role/Resource 对 Hand 的适用范围。

Team 的 Hand 表达静态的 Agent 生态类型与业务适用性；Infra 中的 Hand/seat 表达某台机器上真实存在的运行
实例。Distribution 用前者检查 Business Profile 是否适用，用后者决定本次把制品装到哪里，两者不能合成
一个字段。

Team 不再拥有：

- `goal-manager`、`project-manager`、`workitem-manager` 等 System Profile；
- 其他 Domain 的 operation/tool schema；
- OC 自有 Brain MCP endpoint、认证和 server-side allowlist；
- Claude Code/Codex/Cursor/Hermes 的落盘格式；
- command/hook 的目标 Runtime 适配；
- bundle、下载、apply 和 sync。

这里收窄的是 Team Resource 的 `command/hook` kind 以及安装实现，不是重写 Team Core。业务 MCP 的
connector 描述、cc-plugin 和 `hands.yaml` 仍由 Team 持有；Brain/Agent Profile 从 Team public view 做
只读投影，Distribution 只负责对应 Runtime adapter 与安装副作用。

Team 自身仍是普通 Domain，所以有两条独立投影：

```text
TeamManager ───────────────→ System Profile: team-builder
Team BusinessRole/Skill/Resource/Hand applicability
                    ───────→ Business Profile: dev / qa / researcher / …
```

这不是 Team 特例或循环；任何 Domain 的 Manager 都走第一条，只有 Team 恰好拥有第二条所需的业务角色
事实。

## 4. `brain-mcp/`：机器可调用面

### 4.1 定位

Brain MCP 是 Domain 操作语义的运行时承载和控制边界。它把 DomainSurface 投影成 MCP/HTTP 可调用面，
并提供 Domain 自己不应知道的横切机制：

- principal、role、scope 与 tenancy；
- Tool/Resource 注册和输入 schema；
- egress trimming、visibility 和 row-level guard；
- host-injected identity/provenance；
- approval、审计、错误整形；
- 跨 Domain usecase 的次序和补偿；
- application 操作面以及 MCP server 组装。

对 Team 声明的业务 MCP Resource，Brain 还从 Team public Resource view 生成受控的 connector binding 和
Client Manifest；Team 拥有业务资源定义，Brain 拥有机器协议规范化与运行安全边界，双方不互相回写。

Brain MCP 是运行服务，但不是业务 truth owner，也不是 Agent Profile 仓库。

### 4.2 输入与输出

输入：

```text
DomainSurface + TeamMcpResourceView + DomainRuntimeBinding + application surface policy
```

目标输出是仓库 release store 的 `.gen/mcp-client-manifest.v1.json`，其协议名为 `McpClientManifest`。

`McpClientManifest` 至少描述：

- server identity、transport、endpoint/address policy；
- 逻辑 OperationRef/ResourceRef 到 MCP tool/resource 的映射；
- input/output schema 与 surface version/hash；
- 认证接入要求和支持的调用形态；
- 供 Distribution 做客户端配置的非 secret 信息。

Hand 通过 MCP 协议动态获得工具面；Distribution 不复制 Brain 服务端实现，只消费这份客户端契约。

### 4.3 与 Agent Profile 同层的含义

“同层”不是说两者技术形态相同：Brain MCP 是运行服务，Agent Profile 主要是声明和编译产物。同层指
它们都在把 Domain/Team 的上游语义转换成 Agent 可消费的公共接口，任何一方都不是另一方的真相源。

Agent Profile 若需要一个操作，只引用稳定的逻辑 OperationRef，不引用 Brain 内部 Python 模块或实际
endpoint；Brain ClientManifest 独立声明这个 OperationRef 由哪个 MCP tool 承载。二者最终在
Distribution 处 join。

## 5. `agent-profile/`：Agent 身份与认知面

### 5.1 定位

`agent-profile/` 回答：

> OC 中不同来源的角色，在进入具体 Agent Runtime 之前，应该统一表达成什么目标无关形态？

它统一两种来源：

```text
Domain Manager + OperatorSpec + system policy
        └──→ AgentProfile(kind=system)

Team BusinessRole + BusinessSkill + BusinessResource + Hand applicability
        └──→ AgentProfile(kind=business)
```

System 与 Business Profile 的差异停留在来源、所有权与验证规则；对 Distribution 来说，它们使用相同
的 `AgentProfileSpec`。

### 5.2 System Profile

System Profile 是“怎样让 Agent 管理一个 Domain”的投影，由两类事实合成：

| 内容 | 唯一来源 |
|---|---|
| profile id、managed domain、Operation/Resource surface | Domain Manager / OperatorSpec 反射 |
| routing summary | OperatorSpec |
| 管理工作方式、交付物、边界与经验 | `agent-profile/system/policies/` |
| 仅系统治理使用的 skill | `agent-profile/system/skills/` |

机械事实不在 policy 文档中抄写，Agent 政策也不塞回 Domain operation class。两者在编译时合成，分别
演化，避免“一个类既承担 API，又塞满几十页 Agent prompt”。

### 5.3 Business Profile

Business Profile 是 Team 业务事实的 Agent 形态。逻辑上 Team 多出一条 Business Profile 投影，但代码
依赖必须保持单向：

```text
agent-profile/business/team_projector.py
        → 只读 team 的公共 Role/Skill/Resource/Hand view
        → 产出 AgentProfileSpec(kind=business)
```

Team 不 import `agent-profile`，Agent Profile 也不回写 roster。编译器放在消费侧，是为了避免
`team → agent-profile → team` 的 Python/package 循环；从架构语义上，它仍然是“Team 生成 Business
AgentProfile”的那条投影。

### 5.4 公共协议

目标协议的最小形状：

```text
AgentProfileSpec
├── id
├── kind                  system | business
├── source                domain-manager | team-role
├── applicability
│   └── hands[]            Business Role 的稳定适用范围；不是本次安装目标
├── identity
│   ├── routing_description
│   └── instructions[]
├── requirements
│   ├── skills[]
│   ├── operations[]      稳定逻辑 OperationRef
│   └── resources[]       稳定 ResourceRef/URI template
├── scopes[]
├── constraints
└── source_digest
```

示意：

```yaml
schema: oc.agent-profile/1
id: project-manager
kind: system
source:
  kind: domain-manager
  ref: domain://project/manager
identity:
  routing_description: 管理 Project 身份、生命周期、归属与上下文
  instructions:
  - agent-profile://system/policies/project-manager
requirements:
  skills:
  - skill://project-governance
  operations:
  - domain://project/operation/project_upsert
  - domain://project/operation/project_archive
  resources:
  - project://index
```

Business Profile 使用相同形状：

```yaml
schema: oc.agent-profile/1
id: dev
kind: business
source:
  kind: team-role
  ref: team://role/dev
applicability:
  hands:
  - hand://claude-code
identity:
  routing_description: 实现、修复与重构软件
  instructions:
  - team://role/dev/body
requirements:
  skills:
  - skill://software-development
  operations:
  - application://work/next
  - application://work/report
  resources:
  - team://resource/github
```

### 5.5 Agent Profile 不包含目标 Runtime 细节

Agent Profile 靠近 Hand，但仍是与具体安装实例无关的协议。Business Profile 可以携带 Team 声明的
`applicability.hands`，用于约束它适用于哪些 Agent 生态；它不等于选择某台机器上的某个 Hand，也不包含：

- `.claude/agents`、Codex/Cursor/Hermes 的物理路径；
- MCP 实际 URL、token 或本机 secret；
- provider-specific command/hook/settings 格式；
- model 的最终部署选择；
- bundle、下载地址、安装脚本和本地状态目录。

可以声明“需要哪些逻辑操作/内容”，不能声明“在某台机器把哪段 JSON 写到哪个产品目录”。后者属于
Distribution adapter。

### 5.6 目标目录结构

```text
agent-profile/
├── README.md
├── api.py                         # 只读公共门:catalog/profile/system/business
├── profile_model.py               # AgentProfileSpec
├── profile_refs.py                # 稳定 refs
├── profile_catalog.py             # 合并与索引
├── profile_release.py             # deterministic release
├── schema/                        # JSON Schema
├── system/
│   ├── system_projector.py        # DomainSurface operator → System Profile
│   ├── policies/                  # 系统角色的 Agent 工作方式与边界
│   └── skills/                    # 仅系统治理使用的内容件
├── business/
│   └── team_projector.py          # Team public view → Business Profile
├── ops/
│   ├── compile.py
│   ├── validate.py
│   └── check_drift.py
├── tests/
└── .gen/
    └── release/                    # catalog + manifest + content-addressed blobs
```

这里刻意不设 `core/`：Agent Profile 不是业务 Domain Citizen。`system/policies` 是 Agent 接口层的人写
政策，不是业务实例真相；Catalog 仍是可重建派生物。

## 6. `distribution/`：只消费两个公开制品

### 6.1 唯一输入

Distribution 的业务输入闭集是：

```text
1. Brain MCP 发布的 McpClientManifest v1
2. Agent Profile 发布的 AgentProfileCatalog v1
```

它不得直接读取：

- `team/core/roster.yaml`、roles 或 skills；
- 任一 `<domain>/manager.py`、model.py 或旧 domain manifest；
- Agent Profile 的未编译 policy 内部结构；
- Brain MCP 的 Python 注册代码；
- Infra 的机器/服务部署声明。

上游变化必须先重新编译公开制品；Distribution 只理解制品协议。

### 6.2 两份制品怎样 join

```text
AgentProfile.requirements.operations
                    ⋈ OperationRef
McpClientManifest.operations
                    │
                    ▼
ResolvedProfile
  identity + instructions + content
  + server/transport/tool mapping
  + target-independent constraints
                    │
                    ▼
ResolvedEntrypoint（Distribution 自有入口与逻辑依赖）
                    │
                    ▼
InstallationPlan（logical disclosure / MCP filter / lifecycle；无文件 bytes）
                    │
                    ▼
RenderedTree → Runtime Adapter
```

缺失 OperationRef、重复 tool mapping、目标 Hand 不支持某种内容件或 schema 版本不兼容时，Distribution
必须 fail closed，不能悄悄少装一个能力。

### 6.3 动词闭集

| 动词 | 语义 |
|---|---|
| `resolve` | 两份制品与 EntrypointSpec join，得到 ResolvedProfile + ResolvedEntrypoint |
| `validate` | 校验引用、兼容性、安全和目标支持矩阵 |
| `plan` | resolved IR + target policy → 无 bytes 的 InstallationPlan |
| `render` | InstallationPlan → 带 owner/mode/bytes 的 RenderedTree |
| `bundle` | 把 apply 所需内容打成无 secret、自足制品 |
| `distribute` | 发布或下载 bundle，不修改目标 Runtime |
| `apply/install` | 在目标 Runtime 产生本地副作用 |
| `sync/reconcile` | 让已安装状态收敛到期望版本 |

“物化”是从声明/协议生成确定性产物的总称；在代码里优先使用精确动词，不再用一个
`materialize` 同时表示编译、打包、传输和安装。

### 6.4 与 Infra install 的边界

Distribution 给 Hand 安装身份、内容和 MCP 客户端接线。它不负责：

- 部署或升级 Brain MCP 服务端；
- 启动 Storage、数据库、router/gateway；
- 配机器、网络、证书和 service unit；
- 备份、恢复和灾备演练。

这些是 `infra/` 与相应 `*-ops/` 的 OC 内部服务部署问题。Distribution 可以携带 Runner/Hand 客户端，
但运输关系不取得 Runner/Brain/Domain 的源码所有权。

## 7. 其他一级目录的位置

三层主干之外还有正交模块，它们不能硬塞进 Domain→投影→Distribution 一条线：

| 一级目录 | 定位 | 与主干关系 |
|---|---|---|
| `storage/` | address、backend、custody、backup/restore 底座 | 被 Domain/Brain 经 port 使用；不拥有业务语义 |
| `runner/` | hand-neutral 无人值守 Supervisor 与 Driver | 源码独立；可由 Distribution 运输到 Hand |
| `cockpit/` | 人的全局接触面 | 调 Brain、读 Agent/Profile 路由视图；不持业务 truth |
| `founder-ambient/` | 创始人与 OC 的声明式环境事实 | 被 Profile/Context 按需消费，不主动推理 |
| `external/` | 第三方预构建服务配置与薄 glue | 由 Infra 运行；不是 OC 业务 Domain |
| `vendor/` | 本地从源码构建的钉版本上游 | 可重建依赖，不是业务 truth |
| `docs/` | Design Canon、ADR、研究、runbook | 描述决策和当前架构，不进入运行时 |
| `tools/` | 跨模块开发/校验工具 | 不成为业务依赖层 |
| `e2e/` | 端到端验收 | 验证公共契约，不被生产代码 import |
| `.gen/`、各模块 `.gen/` | 可重建生成物 | 允许作为漂移基线，永不手改 |
| `hermes-home/`、`oc-runner-home/`（若本机存在） | legacy/开发期运行物化 | 不进入 Git 顶层源码树，也不是产品模块或 authority |

## 8. 核心概念定位

| 概念 | 是什么 | 唯一所有者/来源 | 不是什么 |
|---|---|---|---|
| Domain | 一类事实、identity、规则与操作语义 | 各 owner 目录 | MCP server、Agent prompt 或安装包 |
| Citizen | Domain 中可寻址的事实类型 | Domain model | Runtime profile |
| Manager | Domain 的操作接口 | Domain | Team Role 或 MCP adapter |
| OperatorSpec | “谁/怎样管理本 Domain”的机械声明 | Domain Manager | 完整 Agent instructions |
| System Profile | 管理某 Domain 的 Agent 身份 | Domain operator + Agent Profile system policy | Team 业务角色 |
| Business Role | 公司业务分工与经验主体 | Team | Domain Manager |
| Business Profile | Business Role 的目标无关 Agent 投影 | Agent Profile business projector | Hand-specific 文件 |
| AgentProfileSpec | System/Business Profile 的统一接口 | `agent-profile/` 协议 | 业务真相或最终安装格式 |
| Brain MCP surface | 可认证调用的 Tool/Resource | Brain runtime projection | Role 指令或能力目录 |
| McpClientManifest | Brain 给下游的客户端接线契约 | `brain-mcp/` 派生物 | 服务端源码/secret |
| Distribution | 两份公开制品到 Hand 原生形态的编译与交付 | `distribution/` | Domain/Team 管理者 |
| Hand | Engine × Machine 的具体执行席位 | Infra 声明/运行拓扑 | Role、Profile 或 Domain |
| Engine/Runtime | Claude Code、Codex、Cursor、Hermes 等执行平台 | 外部产品 + Infra 接入 | 业务身份 |

## 9. 依赖与所有权不变量

### 9.1 允许的主依赖

```text
concrete Domain ─→ domain protocol
brain-mcp ───────→ domain public surface
agent-profile ───→ domain/operator public surface
agent-profile ───→ team business public view
distribution ────→ brain-mcp ClientManifest
distribution ────→ AgentProfileCatalog
cockpit/Brain routing ─→ agent-profile public API（需要角色视图时）
```

同层模块之间只能经公开制品/API 协作。Brain 可以读取 AgentProfileCatalog 做 dispatch/profile consultation，
但不能深读其 policy 文件；Agent Profile 不能读取 Brain 注册实现，只能持逻辑 OperationRef。

### 9.2 禁止的依赖

```text
Domain ─X→ brain-mcp / agent-profile / distribution
Team ─X→ agent-profile internal compiler
System Profile ─X→ 注册回 Team roster
Agent Profile ─X→ Brain Python tool 名单或 endpoint
Distribution ─X→ team/core 或 Domain source
Hand adapter ─X→ 修改上游声明真相
Storage ─X→ 解释业务状态机
```

### 9.3 一件事实一个所有者

| 事实 | 唯一位置 |
|---|---|
| Project 有哪些字段、能怎样改 | `project/model.py` + `project/manager.py` |
| `project_upsert` 怎样注册/鉴权/审计 | Brain runtime binding |
| `project-manager` 管什么 surface | Project OperatorSpec 反射 |
| `project-manager` 怎样工作和守什么边界 | Agent Profile system policy |
| `dev` 是什么业务角色 | Team business truth |
| AgentProfile 的公共字段 | `agent-profile/model.py` |
| Claude Code 具体写哪些文件 | Distribution Claude Code adapter |
| Brain MCP 服务部署在哪 | Infra 声明/部署 |

### 9.4 扩展点：一件新事落在哪一层

§9.3 回答"已有的事实归谁"，本节回答它的逆问题：**一个还不存在的诉求，该往哪一层加、改什么声明、过哪道门。**
这是 `/brain` 回答"落位"类问题（见 [`brain-command.md`](brain-command.md)）时的唯一判据来源，不另立第二份。

| 你想加的东西 | 落在哪 | 改什么声明 | 门 |
|---|---|---|---|
| 一类新的业务事实（新一级公民） | L0 新 Domain | `<domain>/model.py` + `manager.py` + `DomainDefinition` | `domain/ops/compile-surfaces.py --check` |
| 给已有公民加一个操作 | L0 该 Domain 的 Manager | `OperationSpec` | 同上 + Brain wire fixture |
| 一个新的数据落盘位置 | L-1 Storage | `storage/core/layout.yaml` 增 store | `custody` 与 `recovery` 必填 |
| 一个新的 Agent 身份 | L1b `agent-profile/` | System Profile（Domain 派生）或 Business Profile（Team 派生） | `agent-profile/ops/compile.py --check` |
| 一个新的业务角色、经验或外部工具接入 | L0 `team/` | BusinessRole / BusinessSkill / BusinessResource | **先落 draft，经人工晋级** |
| 一个新的用户命令 | L3 `distribution/entrypoints/specs/` | 命令 spec + `oc.requirements` | 封顶法：先证明它对应人的一个真实动作 |
| 给已有命令加一项能力 | L3 该命令的 frontmatter | `oc.requirements.operations/resources` | `release_resolver` 闭包校验，查不到即 fail |
| 一个新的定时或外部事件触发 | Hermes Provider（cron / Gateway） | cron 声明 | 不新建第二套调度 |
| 一只新的 Hand | L2 `distribution/` | renderer + applier 各一 | install / no-op / upgrade / rollback 全绿 |
| **只是想问或查一件事** | **不加东西** | — | 先确认既有面答不了，再谈新增 |

最后一行是 CLAUDE.md `glue-only` 总纲在本章的落地形态：**"能不能不加"永远是第一个要问的问题。**

三条不变量约束这张表本身：

1. 新增只能发生在**恰好一层**。同一个诉求要在两层各加一半，说明层的划分错了，先改层不改诉求。
2. 表中每一行的"门"必须是**已存在的确定性校验**。新增一类扩展点若没有对应的门，先补门。
3. 本表只说"落在哪"，不说"值不值得做"。后者是 `/ask` 的事，不进本章。

## 10. 生成与运行时链路

### 10.1 编译时

```text
Domain Model/Manager ─→ DomainSurface
        ├──────────────→ Brain surface/catalog/client manifest
        └──────────────→ System AgentProfile

Team business truth ───→ Business AgentProfile

System + Business ─────→ AgentProfileCatalog

AgentProfileCatalog + McpClientManifest
                      ─→ Distribution resolve/validate/render/bundle
```

### 10.2 运行时

```text
User / Event
    → Hand loads installed Agent Profile
    → Profile selects instructions/content and logical operation
    → MCP client calls Brain MCP
    → Brain auth/guard/usecase
    → Domain Manager.invoke
    → Domain truth via Storage port
```

Agent Profile 影响 Agent 看见什么、怎样理解和选择；Brain 决定调用是否存在、是否被允许、怎样审计；
Domain 决定业务规则是否成立。三道边界不能互相替代。

## 11. 目标代码树

```text
one-creator/
├── domain/                         # Domain 元协议、反射 IR、结构闸
├── goal/ project/ workitem/ ...    # 各 Domain 的事实与操作真相
├── team/                           # 业务角色、业务技能和组织真相
│   ├── core/
│   ├── team-ops/
│   ├── ops/ team-ops/ eval/
│   └── api.py resolver.py          # Business public view
│
├── brain-mcp/                      # Agent 机器可调用面
│   ├── domains/ usecases/ kernel/ app/
│   └── ops/compile-client-manifest.py → .gen/mcp-client-manifest.v1.json
│
├── agent-profile/                  # Agent 身份与认知面
│   ├── profile_{model,refs,catalog,release}.py api.py schema/
│   ├── system/ business/ ops/ tests/
│   └── .gen/release/
│
├── distribution/                   # 两制品 join + target adapters + bundle/apply
│   ├── model/
│   ├── resolve/ render/ package/ apply/
│   ├── targets/ entrypoints/ lifecycle/
│   ├── bundle/ cli/ tests/
│   └── README.md
│
├── storage/ runner/ cockpit/       # custody、无人执行、人接触面
├── infra/ external/                # OC 内部服务部署、第三方运行配置
└── docs/ tools/ e2e/               # 设计、开发工具、验收
```

Team materialize compiler、旧 bundle path 与旧 profile 生成器已删除；运行期只消费预编译 release。

## 12. 从当前代码到目标结构的边界

迁移已按以下顺序执行，实施和验收细节由全局计划记录：

1. 定义并 shadow 生成 `AgentProfileSpec/Catalog`；
2. System Profile 从 Domain Manager/OperatorSpec 生成，先与 Team 中现有 meta roles 做等价性对比；
3. Business Profile 从 Team 公共 view 生成，先与当前 Team Manifest IR 做逐字段对比；
4. Brain 发布 ClientManifest，保持 MCP tool/resource 名与行为不变；
5. Distribution 改为只消费两份制品，完成 repo apply 与 bundle apply 等价证明；
6. 消费者切换后，才从 Team 删除 System Role 数据、target adapter、command/hook kind 与安装/bundle 残留；
   Role/Skill/Resource/labels/selector/binding/hand 核心抽象不变；
7. 最后收紧依赖闸，禁止 Distribution 深读 Team/Domain。

任何阶段都不允许同时保留两条可写真相；生成物可以双跑对比，写入口不能双写。

## 13. 终态不变量

1. `brain-mcp/` 与 `agent-profile/` 是同一层的两个平级 Agent 接口投影。
2. Distribution 的业务输入只有 McpClientManifest 与 AgentProfileCatalog。
3. Team 拥有 Business Role/Skill/Resource、选择绑定和 Hand applicability；System Profile 不登记回 Team。
4. TeamManager 与其他 Domain Manager 完全同构地生成 System Profile。
5. System/Business Profile 使用同一 AgentProfileSpec，来源和验证规则不同。
6. Agent Profile 只引用稳定逻辑 OperationRef，不绑定 Brain 内部模块或 endpoint。
7. Brain 是运行授权边界，Profile 的 allowlist/提示词不能替代 server-side authorization。
8. Agent Profile 不绑定安装实例；Business Profile 可携带 Hand applicability，Hand-specific
   command/hook/path/settings 和 adapter 实现归 Distribution。
9. Infra install/up 管 OC 内部服务；Distribution install/apply 管 Hand 本地制品，二者不混。
10. 所有编译单向、确定、可重建；下游不得回写上游真相。

## 14. 相邻设计章

| 主题 | 章节 |
|---|---|
| 系统职责轴与运行关系 | [`system-model.md`](system-model.md) |
| 当前物理目录视图 | [`system-directory-functional-view.md`](system-directory-functional-view.md) |
| Domain 对象与反射 | [`citizen-object-model.md`](citizen-object-model.md) |
| Domain Manifest/Resource 协议 | [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| Brain 内部结构 | [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |
| Team 当前目录与迁移基线 | [`team-layout.md`](team-layout.md) |
| 安装/分发动词现状 | [`install-architecture.md`](install-architecture.md) |
| 全局实施、逐 Wave 测试与最终 E2E | [`../briefs/agent-interface-compilation-implementation-plan.md`](../briefs/agent-interface-compilation-implementation-plan.md) |
| Storage custody | [`storage-plane.md`](storage-plane.md) |

---

*维护：顶层模块、所有权、公共制品或依赖方向变化时先更新本章；模块内部字段和实施波次由后续设计章与
实施计划承接，不在本章堆积。*
