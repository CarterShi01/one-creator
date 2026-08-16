---
doc: design
title: "OC Agent 接口编译架构 — Domain / Brain MCP / Agent Profile / Distribution 联合详细设计"
status: current
summary: "已实施的 Agent 接口编译架构：Domain 语义面、Brain MCP 机器面、Agent Profile 身份面与 Distribution 安装面，以及安装事务、验证门和迁移证据。"
canon: agent-interface-compilation
adrs: ["0117", "0115", "0113", "0112", "0110", "0103", "0101", "0099", "0055", "0045", "0046", "0036", "0034"]
last_reconciled: "2026-08-16"
---

# OC Agent 接口编译架构

## 0. 结论

四个模块不是四套互相调用的业务系统，而是一条**有两个并行分支的编译链**：

```text
source truth
─────────────────────────────────────────────────────────────────────────────
各 Domain 的事实、对象与操作语义       Team 的 BusinessRole / BusinessSkill
                 │                                   │
                 ▼                                   │
DomainSurfaceCatalog                                 │
          │                                           │
          ├───────────────────────┐                   │
          ▼                       ▼                   ▼
Brain MCP                    Agent Profile ←──────────┘
机器可调用面                  System + Business 身份面
McpClientManifest            AgentProfileRelease
          │                       │
          └───────────┬───────────┘
                      ▼
Distribution: resolve → validate → render → package → publish → apply/reconcile
                      │
        Claude Code · Codex · Cursor · Hermes · future Hand
```

设计只允许两次合并：

1. Agent Profile 编译时，把 Domain `OperatorSpec` 与 system policy 合成 System Profile，把 Team
   BusinessRole 与 BusinessSkill 合成 Business Profile；
2. Distribution 编译时，用稳定的 `OperationRef/ResourceRef` 把 `AgentProfileRelease` 与
   `McpClientManifest` join 成目标 Runtime 的安装计划。

禁止再出现第三次“隐式合并”：Domain 不登记到 Team 才能成为 MCP，Brain 不读取 Team profile 来决定
注册什么，Distribution 不深读 Team/Domain/Brain 源码来临时补齐事实。

本章拥有这四个模块之间的**现行边界与公共协议**。Wave 0–7 的代码迁移已于 2026-08-16 实施；第 2 节保留的是
迁移前 master `ae8d8965` 的审计快照，第 12–13 节保留迁移计划和映射用于追溯，不代表当前路径。
其他章节若仍描述 Team materialize、Domain capability v1、命令属于 Team 或 Distribution 深读源码，
均是迁移前历史，以本章和 `top-level-module-architecture.md` 为准。

## 1. 设计方法与顺序

### 1.1 为什么不能按四个目录依次设计

如果先独立设计某个目录，它会把相邻模块的字段吸进来：

- 先设计 Domain，容易继续把 profile、skill、command 和 MCP binding 塞进 Manager；
- 先设计 Agent Profile，容易把 endpoint、已选择的 Hand 实例、文件路径塞进 Profile；
- 先设计 Distribution，容易让 bundle 直接打包所有上游源码；
- 先整理 Brain，容易把当前注册清单当作业务真相，固化手写分支。

因此采用“契约三明治”方法：

```text
第 1 遍：所有权
  每一字段先回答「谁有权定义它」，不讨论文件放哪。

第 2 遍：公共协议
  固定稳定引用、DomainSurfaceCatalog、McpClientManifest、AgentProfileRelease。

第 3 遍：模块内部
  按 Domain → Brain/Agent Profile（并行）→ Distribution 细化目录和实现。

第 4 遍：反向验收
  从最终 Claude Code/Codex/Cursor/Hermes 安装树反推，每个字节是否都有唯一来源。
```

### 1.2 已执行的实施顺序

设计顺序与搬代码顺序不同。本次迁移按以下次序完成：

1. 建立稳定引用与 DomainSurface v2 的 shadow artifact；
2. 建立 Brain `SurfaceRegistry`，让运行注册和 Client Manifest 同源；
3. 新建 `agent-profile/`，先从现有 Team 只读投影，生成统一 Profile Release；
4. 让 Distribution v2 只消费两份 Release，同时继续渲染与旧 applier 等价的结果；
5. 迁移 System Profile、system skill、entrypoint 和 lifecycle policy 的所有权；Team Hand/Resource 元模型保留；
6. 删除 Team materialize、Domain profile 字段和 Brain 对 Team Profile 的依赖。

这个顺序的原则是：**先让新消费者可用，再切生产者；先有等价性门，再搬所有权。**

## 2. 现状全量摸排

本节是 2026-08-15 对 master `ae8d8965` 的代码快照，不是目标设计。

### 2.1 模块规模与现有制品

排除 `reference/`、`.gen/` 和 `__pycache__` 后：

| 模块 | 文件数 | 当前主要产物/入口 |
|---|---:|---|
| `domain/` | 20 | `<domain>/domain.yaml`、`.gen/domain-capabilities.v1.json` |
| `brain-mcp/` | 297 | FastMCP server；没有独立 Client Manifest |
| `team/` | 214 | roster/catalog、44 个 profile/card、Hand 配置、编译器和安装器 |
| `distribution/` | 6 | `oc`、CC/Codex bundle builder/server/selftest |

当前 Domain 闭集有 10 个：Team、Project、Goal、Infra、Memory、Desk、Notebook、WorkItem、Architecture、
Project Intent。其中 7 个已经使用通用 `domain.Manager` 反射；Memory、Desk、Notebook 仍主要走显式
Brain adapter/resource provider。

### 2.2 Domain 的真实状态

`domain.Manager` 当前明确承载“两种身份”：操作协议和 Profile 身份。代码锚点是
`domain/manager.py:268-296`：`__profile__`、`profile=` 与 `manifest` 中的
`providers/api_bindings/hand/skills/tasks` 同时存在。

当前 Domain Manifest schema 还强制要求：

- Brain 实现位置 `resources.api_bindings`；
- Team/System Profile 字段 `manager.profile/hand/skills/profile_ask`；
- Agent 入口 `commands`；
- 渐进暴露策略 `disclosure`。

锚点：`domain/core/domain-manifest.schema.json:17-211`。

更直接的反向依赖出现在 `domain/ops/validate_domains.py:580-781`：Domain 校验器读取 Team roster、
Team catalog、resolved skill 与 `team/core/commands`，验证 Manager Profile 是否存在。这说明当前
Domain 并非只表达 Domain，它还在校验 Team 和 Hand 接口层。

已有的正确底座应保留：

- `Citizen/Document/Field/Store` 的对象与真相协议；
- typed `OperationSpec`、CAS、injected parameter、write family 和 validator；
- `Manager.invoke()` 作为操作统一入口；
- `citizen_reflect` 从同一操作定义派生 schema、Tool 和 Resource；
- 生成物 `--check` 与反射等价性测试。

要拆掉的是接口层字段，不是这套 typed Domain kernel。

### 2.3 Brain MCP 的真实状态

Brain 已有成熟的运行边界：principal、scope、approval、audit、egress、storage port、usecase 与
Domain adapter。`brain-mcp/kernel/boundary/citizen_reflect.py` 已能从 Manager 生成 Tool/Resource 并
调用 `Manager.invoke()`。

问题在装配真相仍分散：

- `brain-mcp/server.py:100-260` 直接创建 FastMCP，并通过二十多个条件分支调用各模块 `register(mcp)`；
- reflected Manager、手写 usecase tool、资源 provider 和 custom HTTP route 使用不同注册路径；
- `persona.py/FULL_SURFACE`、`server.py` 分支和真实 FastMCP registry 需要测试手工对账；
- 没有一份可供 Distribution 消费的、由真实注册图生成的 `McpClientManifest`；
- `/oc` 与 `/bundle/*` 实现在 Brain 的 HTTP app 中，但读取 `team/.gen/bundles`，代码所有权与进程
  承载混在一起；
- `brain-mcp/domains/team/profile_ask.py` 同时读取 Domain capability catalog 和 Team materialize API，
  用 Team role 作为 system management allowlist。

当前 `surface_for()` 已恒等返回 `FULL_SURFACE`，真实数据隔离在 request-time row gate；但 server 和
README 仍保留大量 persona/条件注册历史结构。目标不能继续把启动时 principal 当成每次资源请求的身份。

### 2.4 Team / Agent Profile 前身的真实状态

Team roster 当前有 44 个 Role：Claude Code 23、Hermes 18、Codex 3。业务 Role 与 7 个 system manager
角色混在同一 roster。

`team/core/catalog.yaml` 共 117 项：

| kind | 数量 | 目标所有者 |
|---|---:|---|
| skill | 42 | Business skill 留 Team；system skill 迁 Agent Profile |
| cc-plugin | 38 | 留 Team Core，作为带 Hand 适用范围的 Business Resource；经 Profile Release 给 Distribution |
| mcp | 21 | 留 Team Core，作为 Business Resource；同时投影为 Profile requirement 与 Brain connector binding |
| command | 10 | Distribution EntrypointSpec |
| hook | 6 | Distribution LifecyclePolicy |

`team/materialize/model/manifest.py:31-171` 已经形成有价值的中间表示，但它仍包含：

- `target.engine/hand/project`；
- MCP `transport/endpoint/identity`；
- profile/scope/hand 三条不同 line；
- command/hook 与 Profile resource 混合。

所以它不是目标无关的 Agent Profile IR，而是 Profile compiler、target resolver 与 Distribution plan 的
混合体。

`team/materialize/api.py:126-176` 进一步同时暴露 render、compile、bundle build 和 deploy；它已经越过
Team Domain 边界，实际承担了 Agent Profile 与 Distribution 两个模块。

### 2.5 Distribution 的真实状态

`distribution/` 已抽出产品 CLI 和 bundle 运输，但还只是兼容壳：

- `build_bundle.py:28-86` 直接打包 `team/core`、Team materialize 源码与 Runner 源码；
- bundle 是“把编译器也运到目标机器再执行”，不是“运输已编译制品”；
- `oc` 的 repo fast path 仍直接调用 `team/materialize/install/oc-init.sh`；
- `oc sync` 没有先比较远端 manifest，当前会无条件重拉/重装；
- 远端 `oc join` 只写本地 `.oc/project`，中央 Project registry/board 需要 founder 另跑一次；
- 目标闭集只有 CC/Codex；Bundle HTTP 实现有 Distribution standalone 与 Brain custom route 两份。

正确底座也应保留：secret scan、内容 hash、幂等 apply、repo/bundle 等价性测试、`oc` 单一用户入口。

### 2.6 当前验证基线

本轮执行了现有校验：

- Domain Manifest、Capability Catalog 和 7 个 reflected manifest drift check：通过；
- Brain Domain Manifest、reflection、Resource、layering、architecture 静态/离线测试：通过；
- Team Manifest IR 与 emit capability matrix 自测：通过；
- Team roster 校验：存在 2 处既有 `.gen` 漂移（`architect.skills` 与
  `info-interaction-officer.mcp`），本轮未自动重生、未混入架构改动。

这两个漂移不是新架构结论，但在迁移开始前必须单独清零，以免等价性门拿错误基线作 golden output。

## 3. 不变量与所有权

### 3.1 六条硬边界

1. **Domain 不知道 Agent 产品。** Domain 中不能出现 Hand、MCP URL、plugin、command、hook、安装路径。
2. **Brain 不知道 Profile 身份。** Brain 发布可调用面，不决定哪个 Role 应拥有哪套知识。
3. **Agent Profile 不知道 wire binding。** Profile 只引用逻辑 Operation/Resource，不写 server/tool/endpoint。
4. **Distribution 不知道业务源码。** 它只消费发布制品，不 import Team/Domain/Brain 内部模块。
5. **Runtime 不编译源码。** Hand 上的 `oc join/sync` 下载并应用已发布产物，不运行 Team/Domain 生成器。
6. **安全不靠 Profile。** Profile 的工具需求用于最小上下文与安装选择；真实 auth、scope、approval 和
   write guard 始终在 Brain request boundary。

### 3.2 字段所有权表

| 字段/事实 | 唯一所有者 | 消费者 |
|---|---|---|
| Citizen schema、truth、invariant | concrete Domain | Brain runtime、Domain compiler |
| operation semantic、effects、risk、precondition | Domain / Brain application usecase | Brain surface、Profile requirement |
| MCP tool/resource wire name 与 schema | Brain SurfaceRegistry | MCP client、Distribution |
| auth、scope、approval、audit | Brain kernel | Brain runtime |
| BusinessRole、BusinessSkill、Business Resource、selector/binding | Team Domain | Agent Profile business projector、Brain connector projector |
| Hand identity、Role/Resource 的 Hand 适用范围 | Team Domain | Agent Profile business projector、Distribution target resolver |
| System Profile policy、system skill | Agent Profile | Agent Profile compiler |
| Profile identity、routing、logical requirements | Agent Profile Release | Distribution |
| Hand feature matrix、native paths、plugin manifest | Distribution adapter | renderer/applier |
| user entrypoint 与 lifecycle intent | Distribution | target adapter |
| endpoint environment、token/keychain value | deployment/runtime local state | Distribution apply、MCP client |
| Machine/Hand seat inventory | Infra + Brain runtime registry | scheduler、Distribution target selection |

### 3.3 源码、生成物与安装态

```text
Source                    Generated Release                 Installed State
───────────────────────   ──────────────────────────────    ─────────────────────
Domain model/manager  →   DomainSurfaceCatalog         ┐
Brain binding/policy  →   McpClientManifest            ├→  Runtime plugin/config
Team Role/Skill       →   AgentProfileRelease           ┘   + ~/.oc state ledger
Profile system policy →
Distribution adapters →  target bundle/package              （不回写 source）
```

任何 `.gen` 都必须可重建；任何已安装文件都必须能由 release digest 和 adapter version 解释。

## 4. 稳定引用协议

四模块通过引用相遇，不通过 Python import、文件路径或 MCP tool name 相遇。

### 4.1 引用闭集

| 类型 | 形状 | 例子 |
|---|---|---|
| Domain | `domain://<domain>` | `domain://project` |
| Object type | `domain://<domain>/object/<id>` | `domain://project/object/project` |
| Domain operation | `domain://<domain>/operation/<id>` | `domain://project/operation/upsert` |
| Domain resource | `domain://<domain>/resource/<id>` | `domain://project/resource/detail` |
| Application operation | `application://<surface>/operation/<id>` | `application://work/operation/next` |
| Connector operation | `connector://<provider>/operation/<id>` | `connector://lark/operation/doc-read` |
| Profile | `profile://<kind>/<id>` | `profile://system/project-manager` |
| Skill | `skill://<owner>/<id>` | `skill://team/software-development` |
| Content | `content://<owner>/<kind>/<id>` | `content://agent-profile/policy/project-manager` |
| MCP server | `mcp-server://<id>` | `mcp-server://brain` |
| Team resource | `team://resource/<id>` | `team://resource/lark` |
| Hand | `hand://<id>` | `hand://claude-code` |

逻辑 id 使用小写 kebab-case。Python 方法和现有 wire name 可继续是 snake_case，但必须作为 binding 字段，
不能成为跨模块主键。

### 4.2 稳定性规则

- ref 一旦进入发布制品，重命名必须保留 `aliases` 并经过 deprecation 周期；
- ref 不包含版本，版本属于实体的 `revision/schema/digest`；
- OperationRef/ProfileRef 不编码已选择的 Hand 实例、principal、project instance、endpoint 或物理路径；
  Hand 类型使用独立 `hand://...` ref 表达 applicability；
- 一个 ref 在同一 release graph 中只能有一个 owner；
- `OperationRef → MCP tool` 可以改变，Profile 不随之改变；
- wire name 改变必须由 Brain Manifest compatibility test 捕获；
- alias 只用于读取旧制品，新的 compiler 永远发 canonical ref。

### 4.3 共享信封

三份 Catalog/Manifest 都使用相同发布信封：

```yaml
schema: oc.release/1
kind: domain-surface | mcp-client | agent-profile
version: 2026.08.15.1
created_at: 2026-08-15T00:00:00Z
source_revision: <git-sha-or-source-digest>
content_digest: sha256:<digest>
compatibility:
  min_reader: 1
  max_reader: 1
```

构建必须可重复。`created_at` 不参与内容 digest，或由 `SOURCE_DATE_EPOCH` 固定，避免同内容不同包。

## 5. 三份中间协议与两份 Distribution 输入

### 5.1 DomainSurfaceCatalog

它是 Domain 层的公共编译产物，供 Brain 和 Agent Profile system projector 消费，但不是最终 Hand 制品。

```yaml
schema: oc.domain-surface-catalog/2
domains:
- ref: domain://project
  title: Project
  summary: 项目身份、生命周期、归属与上下文
  objects:
  - ref: domain://project/object/project
    schema_digest: sha256:...
  resources:
  - ref: domain://project/resource/detail
    uri_template: project://{project}
    media_type: application/json
    visibility: scoped
    status: implemented
  operations:
  - ref: domain://project/operation/upsert
    kind: mutation
    input_schema: {...}
    result_schema: {...}
    effects: [writes-domain-truth]
    risk: controlled-write
    approval: required
    status: implemented
  operator:
    id: project-manager
    summary: 管理 Project 身份、生命周期、归属与上下文
    operations:
    - domain://project/operation/upsert
    resources:
    - domain://project/resource/detail
```

它不含 `api_binding`、MCP tool name、Profile skill、command、disclosure 或 Hand。

### 5.2 McpClientManifest

它是 Brain 机器可调用面的发布产物，也是 Distribution 的第一个业务输入。

```yaml
schema: oc.mcp-client-manifest/1
servers:
- ref: mcp-server://brain
  protocol: mcp
  transports: [streamable-http, stdio]
  endpoint_template: "${OC_BRAIN}/mcp"
  auth:
    methods: [bearer, private-network]
    secret_refs: [env://OC_TOKEN]
operations:
- ref: domain://project/operation/upsert
  server: mcp-server://brain
  primitive: tool
  wire_name: project_upsert
  input_schema_digest: sha256:...
  result_schema_digest: sha256:...
  risk: controlled-write
resources:
- ref: domain://project/resource/detail
  server: mcp-server://brain
  primitive: resource-template
  uri_template: project://{project}
  media_type: application/json
```

Manifest 可以声明受 OC 审批的第三方 connector server。其 Business Resource identity、transport、
endpoint template 与 Hand applicability 来自 Team Core 的公共 MCP Resource view；Brain 只把它规范化成
“客户端怎样连接、逻辑操作怎样映射”的机器面，并补安全/协议校验，不拥有第三方服务的部署与凭证：

```yaml
- ref: connector://lark/operation/doc-read
  server: mcp-server://lark
  primitive: tool
  wire_name: doc_read
```

secret 值永远不进入 release，只允许声明 secret ref 或 auth method。

### 5.3 AgentProfileRelease

它是 Agent 身份与认知面的自足发布产物，也是 Distribution 的第二个业务输入。

```text
agent-profile-release/
├── manifest.json
├── catalog.json
├── schemas/
└── content/
    └── sha256/<digest>          policy、role body、skill、reference、script
```

Catalog 示例：

```yaml
schema: oc.agent-profile-catalog/1
profiles:
- ref: profile://system/project-manager
  kind: system
  source:
    ref: domain://project
    digest: sha256:...
  identity:
    display_name: Project Manager
    routing_description: 管理 Project 身份、生命周期、归属与上下文
    instructions:
    - content://agent-profile/policy/project-manager
  requirements:
    skills:
    - ref: skill://agent-profile/project-governance
      mode: required
    operations:
    - ref: domain://project/operation/upsert
      mode: required
    resources:
    - ref: domain://project/resource/detail
      mode: required
  constraints:
    invocation: manage
    scope: project
    target_features: [isolated-profile]
```

Business Profile 还保留 Team 声明的 Hand 适用范围，但它只是 eligibility，不是本次安装目标：

```yaml
applicability:
  hands:
  - hand://claude-code
requirements:
  resources:
  - ref: team://resource/github
    mode: required
```

Profile 不含 `wire_name`、endpoint、MCP server name、Claude/Codex/Cursor 路径或安装动作。

### 5.4 为什么 Distribution 只有两个业务输入

`DomainSurfaceCatalog` 已经被 Brain 和 Agent Profile 各自编译进其 Release。Distribution 不需要再读它：

```text
DomainSurfaceCatalog  ─→ Brain release
          └────────────→ AgentProfile release

Distribution inputs = {Brain release, AgentProfile release}
```

否则 Distribution 会拥有第三条“从 Domain 猜目标配置”的路径，Brain/Profile 与实际安装又会漂移。

Distribution 自己可以有 adapter、entrypoint、lifecycle 和 target policy 源码；它们是编译器自身政策，不是
第三份业务输入。

## 6. Domain 详细设计

### 6.1 定位

`domain/` 是所有一级公民共享的**对象与操作元协议**；各 concrete Domain 是协议实现。它统一接触协议，
但不成为所有数据的“母域”，也不持有其他 Domain 的实例。

### 6.2 目标源码形态

每个 concrete Domain 最终保持“基协议 → 具体实现 → 生成 Manifest”的派生关系：

```text
project/
├── domain.yaml                 # 生成：该具体 Domain 的 compiled manifest/surface
├── model.py                    # Citizen / Document / Field / invariant
├── manager.py                  # typed operations + 不可反射的 typed metadata；可选
├── resources.py               # 非 Manager 读面 provider；可选
├── api.py                      # Domain 内公共门；可选
└── tests/
```

当前真正的“虚基类”是顶层 `domain/` 的 `Citizen / Manager / OperationSpec / schema` 协议；目标态只在
该元协议中增加 typed `DomainDefinition`，不替换已有 Manager/Citizen 派生关系。
`goal/domain.yaml`、`project/domain.yaml` 等是具体实现的**派生制品**。它们不是基类，但已经是
Architecture/Catalog/validator 的公共输入，因此文件位置、生成属性和 concrete-domain identity 都保留。

不可反射的 metadata 从松散的 `Manager(manifest={...})` 收敛为 typed `DomainDefinition`，但仍与 Manager
实现放在同一个 `manager.py`，不为每个 concrete Domain 新造一层目录或第二份声明源：

```python
PROJECT_DEFINITION = DomainDefinition(
    ref="domain://project",
    title="Project",
    summary="项目身份、生命周期、归属与上下文",
    truth=TruthSpec(owner="project", kinds=("declaration", "object-store")),
    operator=OperatorSpec(
        id="project-manager",
        summary="管理 Project 身份、生命周期、归属与上下文",
    ),
)
```

编译器合并 Definition、Manager、Model 与 ResourceProvider，继续生成 `<domain>/domain.yaml`；全局
`DomainSurfaceCatalog` 再由各 concrete manifest 汇总。操作、Resource schema 与 object schema 不在
Definition 或 YAML 手抄第二遍。

v2 迁移先 shadow 生成并做 v1↔v2 语义等价；等所有消费者都通过同一 compatibility API 后，可以在一次
变更中把 `domain.yaml` 原子切为 schema v2。一步到位指“消费者同批切换”，不指取消派生关系或绕过
兼容门。

### 6.3 Manager 终态

保留 `Manager` 名称和统一 `invoke()`，移除 Profile 身份：

```python
class ProjectManager(
    Manager,
    owns=[Project],
    context=ProjectContext(),
    domain="project",
    definition=PROJECT_DEFINITION,
):
    ...
```

删除：

- `profile=` / `__profile__`；
- `manifest.hand/skills/tasks/commands/disclosure`；
- Brain `providers/api_bindings/mutation_api_binding` 路径；
- MCP 词汇 `tool/hidden` 作为 Domain publication 语义。

`OperationSpec` 改用目标无关字段：

```text
kind              query | mutation | transition | append | amend | document | compile
publication       public | internal
target            ObjectTypeRef
input/result       typed schema
effects            read/write/append/transition/external-effect
risk               read-only | controlled-write | irreversible | external-effect
approval           none | required | policy-ref
precondition       CAS / domain condition
validators         deterministic post-write gate
injected           host identity/provenance/context
status             planned | implemented | deprecated
```

Brain 决定 public operation 怎样成为 MCP Tool；Domain 不使用 `wire_name`。

### 6.4 OperatorSpec

`OperatorSpec` 是 Domain 到 System Profile 的最小桥，不是 Role：

```text
OperatorSpec
├── id                         稳定 system profile id
├── summary                    路由摘要
├── default OperationRef[]     机械操作闭集
├── default ResourceRef[]      机械资源闭集
└── invocation                 manage | consult（可选）
```

不含 SOUL、Skill body、model、Hand、MCP、command 或 endpoint。Agent Profile system projector 再把它与
policy/skill 合成完整身份。

不是每个 Domain 都必须有 OperatorSpec。只有稳定存在“让 Agent 管理这个 Domain”的用户意图时才声明。

### 6.5 多种 SurfaceProvider

为了让现有机制渐进融入，不要求所有 Domain 一次改成 Manager 子类：

```text
DomainSurfaceProvider Protocol
├── ReflectedManagerProvider       默认：7 个已迁 Domain
├── ResourceProvider               Memory/Desk/Notebook 读面过渡
├── DeclaredOperationProvider      外部/遗留 façade 过渡
└── CompositeProvider              合并同一 Domain 的多个 provider
```

所有 provider 只产出 `DomainSurface`，并经过唯一 validator。`DeclaredOperationProvider` 是迁移口，不允许
绕过 schema、risk、owner 和 duplicate-ref 校验。

### 6.6 `domain/` 目录终态

这里优先保持 kernel 的 import/path 兼容，不为目录美观搬动现有 `schema.py`、`core/` 或 `ops/`：

```text
domain/
├── __init__.py
├── citizen.py
├── document.py
├── field.py
├── store.py
├── manager.py
├── operation.py
├── context.py
├── schema.py                     # 现有类型反射模块保留原路径
├── atomic_file.py
├── refs.py
├── definition.py
├── surface.py
├── provider.py
├── core/
│   ├── domain-manifest.schema.json # v1 compatibility，消费者退役前保留
│   └── domain-surface.schema.json  # v2
├── surface_compile/                 # 避免覆盖既有公开装饰器 domain.compile
│   ├── discover.py
│   ├── reflect.py
│   ├── catalog.py
│   └── serialize.py
├── ops/
│   ├── gen-citizen-manifest.py     # 现有 concrete manifest 入口保留
│   ├── gen-domain-capabilities.py  # v1 compatibility
│   ├── compile-surfaces.py         # v2 shadow/release
│   ├── validate_domains.py         # 现有入口保留
│   └── check-surface-drift.py
├── tests/
└── .gen/
    ├── domains/<domain>.json
    └── domain-surfaces.v2.json
```

新增的是 refs/definition/surface/provider 与 v2 compiler；编译器目录使用 `surface_compile/`，因为 Python
加载 `domain.compile` 子包会覆盖同名公开装饰器，直接破坏 concrete Manager 的
`from domain import compile`。`Citizen/Manager/OperationSpec/schema` 的现有
模块路径、方法语义和 concrete Manager 继承方式都不是搬迁对象。

### 6.7 Domain 编译门

编译必须检查：

- DomainRef、ObjectTypeRef、OperationRef、ResourceRef 全局唯一；
- Operation target 由本 Domain owns；
- signature 与 typed spec 一致，injected 参数不进入 caller schema；
- public mutation 有 effects、risk、approval 与 validator 决策；
- URI template 变量和 handler signature 一致；
- OperatorSpec 只引用本 Domain 的 public surface；
- Domain 生产代码不 import Team、Brain、Agent Profile 或 Distribution；
- 生成物与 source digest 一致。

## 7. Brain MCP 详细设计

### 7.1 定位

Brain MCP 是机器调用控制边界。它承担两件不同但同源的工作：

1. 把 logical surface 绑定到运行时 callable；
2. 把同一 binding graph 投影为 MCP wire 与 `McpClientManifest`。

因此目标核心不是更多 `register()`，而是一个与 FastMCP 解耦的 `SurfaceRegistry`。

### 7.2 SurfaceRegistry

```text
SurfaceRegistry
├── servers: ServerSpec[]
├── operations: OperationBinding[]
├── resources: ResourceBinding[]
├── prompts: PromptBinding[]            仅真正用户选择模板；不承载 Profile 身份
└── routes: HttpRouteBinding[]           非 MCP 产品/人面路由，单独 namespace
```

Operation binding 示例：

```yaml
ref: domain://project/operation/upsert
owner: domain://project
implementation: <callable object, runtime only>
mcp:
  server: mcp-server://brain
  wire_name: project_upsert
  input_schema: {...}
  result_schema: {...}
boundary:
  auth: authenticated
  scope: project
  approval: required
  audit: mutation
```

`implementation` 只存在于内存 registry，不序列化 Python path。Manifest projector 删除 callable，只输出
客户端需要的非 secret 字段。

### 7.3 三类 Surface source

| source | 稳定 ref | 例子 | owner |
|---|---|---|---|
| Domain | `domain://...` | `project_upsert` | concrete Domain |
| Application/usecase | `application://...` | `work_next`、`learn_deposit` | Brain application layer |
| Connector | `connector://...` | Lark/Notion/GitHub leaf operation | connector provider declaration |

Domain source 从 `DomainSurfaceCatalog` 加载，并在 composition root 注入实际 Manager/store port。Application
operation 使用与 Domain 相同的 decorator/spec 协议，但 owner 是 Brain usecase。Connector 使用经审批的
schema snapshot 与 server binding；若可在线发现，CI/doctor 对 `tools/list` 做 drift check。

### 7.4 一份注册图，两种投影

```text
build_registry()
      │
      ├── validate_registry()
      ├── FastMcpProjector.register(registry)  → live MCP wire
      └── ClientManifestProjector.emit(registry) → release/client-manifest.json
```

禁止 Tool 实现直接持有 `@mcp.tool()`。迁移期间可以有 compatibility registrar，但它必须先产出 registry
entry，再由 FastMcpProjector 注册。

这样可删除当前最脆弱的“三份清单”：`persona.FULL_SURFACE`、`server.py` 条件分支、真实 FastMCP registry。
如果仍需要 surface subset，它是 `SurfacePolicy` 对 registry 的纯过滤结果，并由同一结果驱动
`tools/list` 和 call gate。

### 7.5 MCP 协议边界

MCP 官方把 Prompts、Resources、Tools 分别定位为 user-controlled、application-controlled、
model-controlled。OC 对应关系固定为：

| MCP primitive | OC 用途 | 不放什么 |
|---|---|---|
| Tools | query、mutation、usecase intent | Role instructions、安装动作 |
| Resources | Domain 正文与稳定 URI template | 复制的 Tool JSON、Team roster 全量常驻 prompt |
| Prompts | 用户显式选择的少量交互模板（若需要） | System/Business Profile 身份 |

Profile 在 Agent plugin/skill/subagent 层，不部署在 Brain MCP prompts 中。这样 Profile 与 API 能分别更新，
但通过 OperationRef 保持一致。

### 7.6 request-time 安全

- principal、project、owner、visibility 必须从 request context 解析；不能在 server startup 固化；
- `tools/list/resources/list/read/call` 使用同一 auth/scope policy；
- Profile 要求某 Tool 不代表授权；缺 Profile 也不能绕过 Brain；
- write 调用必须统一进入 approval、precondition、audit、egress/error mapper；
- input schema 不暴露 injected identity/provenance；
- unauthorized 与 not-found 的外部形状按 Domain policy 合并，避免侧信道；
- manifest 只描述 auth method/secret ref，不携带 token。

### 7.7 HTTP Route 所有权

进程承载与代码所有权分开：

- `/mcp`、Brain application API、cockpit data route 可由 Brain app 承载；
- `/oc`、`/bundle/*` 的 handler、manifest、缓存和发布语义归 `distribution/serve`；
- Brain 可以通过 `mount_distribution_routes(app, distribution_port)` 挂载它，但不能读取 Team bundle 路径。

### 7.8 Brain 目录终态

```text
brain-mcp/
├── README.md
├── server.py                       # <100 行 composition root
├── app/
│   ├── bootstrap.py
│   └── http/
├── surface/
│   ├── model.py
│   ├── registry.py
│   ├── policy.py
│   ├── validate.py
│   ├── client_manifest.py
│   └── sources/
│       ├── domain.py
│       ├── application.py
│       └── connector.py
├── bindings/
│   ├── domain/
│   ├── application/
│   └── connector/
├── runtime/                        # 当前 domains/ 的 Brain-owned runtime services
├── usecases/
├── kernel/
├── transport/
│   ├── fastmcp.py
│   └── http.py
├── ops/
│   ├── compile_client_manifest.py
│   ├── validate_surface.py
│   └── check_wire_drift.py
├── tests/
└── .gen/release/
    ├── manifest.json
    ├── client-manifest.json
    └── schemas/
```

当前 `domains/` 不要求第一波物理改名；先把注册协议收口，最后再做目录迁移，避免大范围 flat-import 风险。

### 7.9 Brain 编译门

- registry logical ref 唯一、wire name 在 server 内唯一；
- Domain binding 的 schema digest 与 DomainSurface 一致；
- live FastMCP `tools/list/resources/list` 与 release manifest 等价；
- application operation 有 owner、risk、auth、scope、audit；
- connector snapshot 未漂移或明确标记 unavailable；
- startup principal 不进入编译制品；
- Distribution route 只通过 port mount，不 import Team；
- Brain 生产代码不 import `agent-profile`。

## 8. Agent Profile 详细设计

### 8.1 定位

Agent Profile 是“Agent 应该以什么身份、知识和逻辑能力工作”的目标无关编译层。它不是 Team 的新名字，
也不是 MCP server registry。

四个概念必须分开：

| 概念 | 含义 | 例子 |
|---|---|---|
| BusinessRole | Team 的业务经验与职责源 | dev、qa、researcher |
| OperatorSpec | Domain 对 system identity 的机械声明 | project-manager |
| AgentProfileSpec | 编译后的统一 Agent 身份 | system/project-manager、business/dev |
| RuntimeProfile | Distribution 安装到具体 Hand 的形态 | CC agent、Codex agent、Hermes profile |

### 8.2 两个 projector，一份 schema

```text
DomainSurface.operator + agent-profile/system policy/skill
                           └── SystemProfileProjector ─┐
                                                      ├→ AgentProfileCatalog
Team public BusinessRole/Skill/Resource/Hand view
                           └── BusinessProfileProjector┘
```

System 与 Business 只在 source/validator 不同，Distribution 看到的 schema 相同。

### 8.3 Team 终态边界

Team 保留：

- BusinessRole 的 name、description、routing 与业务职责正文；
- BusinessSkill 与内容；
- Business Resource（包括 skill、mcp、cc-plugin）及其元数据；
- division、业务标签、Role/Resource selector、binding 和组合；
- `hand` 轴、Hand descriptor，以及 Role/Resource 对 Hand 的适用范围；
- Role 对逻辑 OperationRef/ResourceRef/Team ResourceRef 的业务需求；
- Team 自身 Citizen/Manager。

Team 移出：

- goal/project/workitem/infra 等 system manager role 与 system skill；
- command、hook；
- materialize compiler、installer、bundle、CLI。

Team 的 `hand` 是 BusinessRole applicability 的核心轴，长期保留：

- Business projector 把 Role 的有效 `hand` 编译成 `AgentProfile.applicability.hands`；
- Team Resource 继续用同一 hand label/selector 决定哪些 skill/MCP/plugin 对该 Role 适用；
- Distribution 只能给匹配的 Hand 制定安装计划，不得覆盖 Team 的 applicability；
- Brain scheduler 根据实时 Hand/seat registry 与任务约束选择执行位置。

`hand` 不进入 Profile identity，也不携带本机路径或 credential；它是适用范围，不是某次安装产生的
RuntimeProfile 实例。

### 8.4 System policy 与 system skill

机械操作面来自 Domain，Agent 工作方式来自 Agent Profile：

```text
agent-profile/system/
├── policies/project-manager.md       先读什么、怎样管理、交付物、边界
└── skills/project-governance/        可复用系统治理知识
```

policy 不能手抄 Tool name/schema；使用 OperationRef/ResourceRef。Domain 操作变更时由 compiler 检查引用，
而不是靠人同步 prompt。

### 8.5 Business Profile

Business projector 只读 Team 公共门，例如：

```python
team_api.business_roles()
team_api.business_skills()
team_api.role_requirements(role_ref)
```

它不导入 `team/materialize` 内部 resolver，也不修改 roster。Team 仍是 source owner，projector 放在消费侧，
从代码依赖上保持 `agent-profile → team` 单向。

### 8.6 Profile 内容打包

Distribution 不能再去 Team 找 role/skill 文件，因此 Release 必须自足：

- content URI 指向 catalog 中的 content record；
- content record 带 media type、digest、size、license/provenance；
- release 复制必要的 SKILL.md、policy、script、reference、asset 到 content-addressed blob；
- 相同内容跨 Profile 去重；
- Profile 只能引用 release 内存在的 content 或显式 external immutable ref；
- local absolute path 和 repo-relative source path 不进入安装制品。

### 8.7 Agent Profile 目录终态

```text
agent-profile/
├── README.md
├── api.py
├── model.py
├── refs.py
├── schema/
│   ├── agent-profile.schema.json
│   └── catalog.schema.json
├── system/
│   ├── projector.py
│   ├── policies/
│   └── skills/
├── business/
│   └── team_projector.py
├── compile/
│   ├── content_store.py
│   ├── catalog.py
│   └── release.py
├── ops/
│   ├── compile.py
│   ├── validate.py
│   └── check_drift.py
├── tests/
└── .gen/release/
    ├── manifest.json
    ├── catalog.json
    ├── schemas/
    └── content/sha256/
```

### 8.8 Agent Profile 编译门

- System Profile 与 Domain OperatorSpec 一一对应，无 Team 中间注册；
- Business Profile source 只来自 Team public business view；
- ProfileRef 全局唯一，source_ref 存在；
- required operation/resource ref 语法合法且无重复；
- System Profile 引用的 Domain ref 在 DomainSurfaceCatalog 中存在；
- content digest/size/media type 正确，release 自足；
- Profile identity 无 `engine/endpoint/wire_name/native_path/token`；Business Profile 允许且必须保留
  `applicability.hands`；
- policy 不含未声明的 raw MCP tool name；
- Team 生产代码不 import Agent Profile；
- Agent Profile 生产代码不 import Brain 或 Distribution。

Business Profile 的 application/connector ref 是否真实存在，不在本模块偷偷读取 Brain 验证；最终 join 由
Distribution fail closed，另由仓库级 compatibility test 提前报错。

## 9. Distribution 详细设计

### 9.1 定位

Distribution 是 OC 面向 Agent 生态的**编译、包装、发布和本地收敛边界**。从用户视角，OC 最终就是一个
可安装 plugin 产品：身份/技能来自 Agent Profile，可调用后端来自 Brain MCP，目标 Runtime 的包装与安装
由 Distribution 完成。

### 9.2 自有源与输入

业务输入闭集：

```text
McpClientManifest + AgentProfileRelease
```

Distribution 自己拥有四类编译政策：

```text
targets/          Agent 产品特性、native slot、版本兼容矩阵
entrypoints/      用户可感知 OC 意图，如 do/next/project/team/learn
lifecycle/        session-start、pre-tool、post-turn 等 vendor-neutral 生命周期策略
adapters/         各目标的 renderer、validator、applier
```

Entrypoint 只做路由与交互包装，不复制 Domain 业务规则。例如 `/project` 引用
`profile://system/project-manager` 或 project operation refs；完整治理方法仍在 System Profile policy/skill。

这里的“两份输入”限定的是 **OC 基础 Agent/plugin 安装图**。Runner 这类有独立生命周期的二级组件不
混进 Profile join：

```text
oc join / oc sync
  └── base package = McpClientManifest + AgentProfileRelease

oc runner install（迁移期兼容 oc run install）
  └── component package = Runner 模块发布的 opaque、签名、自足 release
```

Distribution 可以运输 component release，但只验证其通用 manifest/digest、调用它公开的 installer，
不读取 Runner 源码，也不把 Runner API/Profile 拼进基础 bundle。Brain server、Storage、gateway 等常驻
服务仍由 Infra 部署，不属于 component install。

### 9.3 Distribution IR

编译使用两个 resolve IR、一个语义 plan 和一个物理 render 输出：

```text
ResolvedProfile
  Profile identity/content
  + OperationRef → server/primitive/wire mapping
  + ResourceRef → server/URI mapping

ResolvedEntrypoint
  short discovery + body
  + Profile/Operation/Resource refs → manifest binding

InstallationPlan
  target + scope + selected profiles/entrypoints
  + content placement intent（不含文件 bytes）
  + advertised/disclosed logical views
  + MCP registrations + per-view operation filters
  + lifecycle bindings
  + native/emulated/unsupported conformance
  + health/rollback intent

RenderedTree
  target-native paths + bytes + mode + owner
  + plan digest + rendered-tree digest
```

示例：

```yaml
schema: oc.installation-plan/1
target: claude-code
scope: user
release_digest: sha256:...
profiles:
- profile://system/project-manager
entrypoints:
- entrypoint://oc/project
content_placements:
- ref: content://agent-profile/policy/project-manager
  kind: instructions
  consumer: profile://system/project-manager
mcp_registrations:
- server: mcp-server://brain
  endpoint_template: "${OC_BRAIN}/mcp"
operation_filters:
- view: entrypoint://oc/project
  server: mcp-server://brain
  mode: include
  operations: [domain://project/operation/upsert]
lifecycle_bindings:
- intent: session-start
  strategy: native-hook
health: {intent: verify-owned-files-native-discovery-and-logical-view-load}
rollback: {intent: restore-previous-owned-tree-and-adapter-state}
```

披露采用同一组跨 Hand 逻辑集合：

```text
Installed   = target-applicable package capabilities
ProjectSet  = Installed ∩ current project squad
Advertised  = short(base entrypoints + ProjectSet profiles)
Disclosed   = base + selected Profile + selected Entrypoint + explicit expansion
Executable  = Disclosed ∩ Brain auth/scope/approval
```

`Advertised` 只允许短导航；Profile、Skill、Entrypoint 正文与 tool schema 进入选中后的 view。未披露不是
禁止，已披露也不是授权。服务端 auth/scope/approval 不得被客户端 filter 取代。

### 9.4 目标 capability matrix

每个 target 对 vendor-neutral feature 显式声明：

```text
native       原生无损实现
emulated     明确降级，产物中记录怎样降级
unsupported  required 时编译失败；optional 时显式省略并写 warning
```

不再允许 adapter 在脚本中静默判断“没有 hook 就把几句话随便塞进 AGENTS.md”。降级是 plan 的一等事实，
可测试、可在 `oc doctor` 展示。

### 9.5 各生态目标形态

| Target | 首选安装形态 | Profile/Skill | MCP | Lifecycle |
|---|---|---|---|---|
| Claude Code | `.claude-plugin/plugin.json` plugin | `agents/`、`skills/` | root `.mcp.json` | `hooks/hooks.json` |
| Codex | `.codex-plugin/plugin.json` plugin | `skills/`；按支持面投 agent | `.mcp.json` / `.app.json` | `hooks/` |
| Cursor | 优先 Agent Plugin；需规则/agent/hook 时 Cursor Plugin | skills/agents/rules | `mcp.json` | Cursor hooks |
| Hermes | native provider profile | SOUL/profile/skills | native config | resident lifecycle |

Claude Code 官方已把 plugin 定义为可分发的 skills、agents、hooks、MCP server 组合；Codex plugin 同样用
`.codex-plugin/plugin.json`，可携带 skills、hooks、`.mcp.json`/`.app.json`；Cursor 同时支持可移植
Agent Plugin（skills + MCP）和带 rules/agents/commands/hooks 的 Cursor Plugin。这个共同形态验证了
“AgentProfileRelease + McpClientManifest → target plugin”是生态原生模型，不是 OC 自造层。

官方参考：

- [OpenAI Plugin architecture](https://developers.openai.com/plugins/concepts/plugins)
- [OpenAI Package your plugin](https://developers.openai.com/plugins/build/plugins)
- [OpenAI/Codex MCP support](https://learn.chatgpt.com/docs/extend/mcp)
- [Claude Code plugins](https://code.claude.com/docs/en/plugins)
- [Claude Code plugin reference](https://code.claude.com/docs/en/plugins-reference)
- [Cursor plugins](https://cursor.com/docs/plugins)
- [MCP server primitives](https://modelcontextprotocol.io/specification/2025-06-18/server/index)

这些格式是 adapter 当前要追踪的外部协议，不进入上游 Profile schema。

### 9.6 动词与阶段

| 阶段 | 精确动词 | 输入 → 输出 | 是否改目标机 |
|---|---|---|---:|
| 逻辑合并 | `resolve` | 两份 release + EntrypointSpec → ResolvedProfile + ResolvedEntrypoint | 否 |
| 计划 | `plan` | resolved IR + target policy → 无 bytes 的 InstallationPlan | 否 |
| 渲染 | `render` | plan + resolved content → RenderedTree | 否 |
| 包装 | `package` | file tree + applier metadata → bundle/plugin | 否 |
| 发布 | `publish` | package → artifact store/HTTP | 否 |
| 初装 | `install/apply` | package + local env → installed state | 是 |
| 收敛 | `reconcile/sync` | desired release ↔ actual state | 是 |
| 诊断 | `doctor` | expected + actual → report | 只读 |

“物化”只作为这条链的口语总称，不再是代码 API 动词。它**不是 Python 编译阶段**，也不在 Agent 每次调用
时发生：

```text
CI/release 显式 compile/render/package → 发布
用户 oc join/sync → 下载预构建包并 apply/reconcile
Agent runtime → 只读已安装 Profile，动态调用 Brain MCP
```

### 9.7 用户契约

用户只感知：

```text
curl <oc-origin>/oc | sh
oc join [project]
oc sync
oc doctor
oc run ...
```

- `curl | sh` 只安装/升级轻量 `oc` CLI，不编译 Team 或安装完整 Runtime；
- `oc join` 选择/检测 Hand、解析项目、取得 release、事务应用、注册 Brain MCP、提交 join 状态；
- `oc sync` 先比较 desired/actual digest，相同必须 no-op；
- `oc doctor` 检查 CLI、release、目标原生 validator、MCP initialize、项目 join、auth 与 owned-file drift；
- `oc run` 只转发给已安装 Runner，不把 Runner 业务逻辑塞进 shell CLI。

远端 join 不再要求 founder 另跑第二条命令。目标协议使用可重试 saga：

```text
Brain join_prepare(idempotency_key) → desired release/project intent
local apply + health
Brain join_commit(receipt, release_digest)
local write .oc/project + installation state
```

中途失败留下明确 pending receipt；重复 `oc join/sync` 继续收敛，不创建第二份 Project/Board。

### 9.8 安装事务与状态账本

```text
preflight
  → verify digest/signature/schema compatibility
  → render/stage outside target root
  → compute owned-file diff
  → backup only overwritten OC-owned files
  → atomic replace / native plugin install
  → register MCP without copying secrets
  → target validate + MCP health
  → commit state ledger
  → failure: rollback files/registration and retain receipt
```

状态放在 `~/.oc/installations/<target>/<scope>.json`：

```yaml
schema: oc.installed-state/1
target: claude-code
scope: user
release_digest: sha256:...
adapter_version: 1
profiles: [...]
owned_files:
- path: ...
  digest: sha256:...
mcp_servers: [...]
applied_at: ...
```

账本不记录 token。只删除/覆盖账本明确拥有的文件；用户文件、第三方 plugin 和未知残留默认不动。

### 9.9 Distribution 目录终态

```text
distribution/
├── README.md
├── cli/oc
├── model/
│   ├── resolved_profile.py
│   ├── installation_plan.py
│   └── installed_state.py
├── schema/
├── targets/
│   ├── claude-code.yaml
│   ├── codex.yaml
│   ├── cursor.yaml
│   └── hermes.yaml
├── entrypoints/
├── lifecycle/
├── resolve/
├── render/
├── package/
├── adapters/
│   ├── claude_code/
│   ├── codex/
│   ├── cursor/
│   └── hermes/
├── apply/
│   ├── transaction.py
│   ├── ownership.py
│   ├── health.py
│   └── rollback.py
├── serve/
├── ops/
├── tests/
└── .gen/releases/<target>/
```

### 9.10 Distribution 编译/安装门

- 只允许读取两份 release 与 Distribution 自有 source；
- 每个 required logical ref 必须在 McpClientManifest 唯一解析；
- target required feature 不得 unsupported；emulation 必须入 plan；
- bundle 无上游编译器源码、repo path、secret、本机 credential；
- 相同输入和 adapter version 产出相同 digest；
- package apply 与 repo-local render/apply 语义等价；
- apply 幂等，失败可回滚，删除只作用于 owned files；
- `sync` 相同 digest no-op；
- target native validator 与 MCP initialize 通过；
- `oc join` 中央/本地状态可重试收敛。

## 10. 两条端到端例子

### 10.1 System Profile：project-manager

```text
1. Project Domain
   ProjectManager 声明 upsert/archive/context-update；domain.yaml 声明 OperatorSpec(project-manager)。

2. Domain compile
   生成 domain://project/operation/upsert 等 ref、schema、risk、resource。

3a. Brain compile
   绑定 ProjectManager.invoke；映射为 project_upsert；生成 McpClientManifest。

3b. Agent Profile compile
   OperatorSpec + system/policies/project-manager.md + project-governance skill
   → profile://system/project-manager。

4. Distribution resolve
   用 OperationRef join 到 mcp-server://brain/project_upsert。

5. Target render
   CC: agent + skill + .mcp.json；Codex: plugin skill/agent mapping + .mcp.json；Hermes: native profile。

6. Runtime
   Agent 按 Profile 知道何时/怎样管理 Project；真实写入仍经 Brain auth/approval/Manager.invoke。
```

Team 不参与 1-3a，也不登记 `project-manager`。

### 10.2 Business Profile：dev

```text
1. Team Domain
   BusinessRole(dev) 持职责、routing、software-development skill、逻辑 work/repo operation requirements。

2. Agent Profile compile
   Team public view → profile://business/dev；role/skill 内容复制进 release content store。

3. Brain compile（独立）
   application://work/operation/next → work_next；connector repo operation → 对应 MCP binding。

4. Distribution resolve
   Profile requirements 与 Brain manifest join；选择目标 Hand 并按 target feature render。

5. Runtime
   dev Profile 说明怎么开发并保留 Team 的 Hand 适用范围；Brain manifest 从 Team MCP Resource view
   规范化 connector binding，真实调用仍由 Brain/connector 提供。
```

Brain 不读取 `dev` Profile 决定注册什么；Agent Profile 也不读取 Brain endpoint。

## 11. 编译、发布与运行状态机

本节固定协议级状态机；从 source change 到各 Hand 收敛的完整触发矩阵、同源摘要与原子发布边界见
[`agent-interface-release-lifecycle.md`](agent-interface-release-lifecycle.md)。

### 11.1 Build graph

```text
domain compile ───────────────┐
                             ├→ brain compile ──────────┐
                             └→ profile system compile ─┤
team validate/compile → profile business compile ──────┤
                                                       ▼
distribution resolve/plan/render/package → publish → apply/reconcile
```

Brain compile 与 Profile compile 可以并行；Distribution 是唯一必须等待两者的阶段。

### 11.2 Release 状态

```text
source-valid
  → compiled
  → cross-compatible
  → packaged
  → published
  → installed
  → healthy
```

- `compiled` 不代表两份 release 能 join；
- `cross-compatible` 由仓库级 contract test 判定；
- `packaged` 不代表目标机已变；
- `installed` 不代表 MCP 可连；
- 只有 `healthy` 才完成 join/sync。

### 11.3 Drift 分类

| drift | 检测点 | 处理 |
|---|---|---|
| source → Domain catalog | Domain `--check` | CI fail |
| Domain catalog → Brain binding | Brain compile | fail closed |
| Brain registry → live MCP wire | wire contract test/startup check | block publish/startup |
| Profile source → release content | Profile `--check` | CI fail |
| Profile ref → Brain manifest | Distribution resolve | fail closed |
| package → installed files | `oc doctor/sync` | reconcile or report |
| connector declaration → remote MCP | CI/doctor probe | block required connector |
| credential/auth | install/doctor runtime | report action，不重打包 secret |

## 12. 迁移计划

本节固定架构顺序；逐 Wave 的进入门、逐步测试、核心机部署/回滚和最终 CC/Hermes E2E 由
[`agent-interface-compilation-implementation-plan.md`](../briefs/agent-interface-compilation-implementation-plan.md)
统一编排。

### Wave 0：清洁基线

动作：

- 单独修复 Team 当前 2 处 `.gen` 漂移；
- 冻结 CC/Codex repo apply 与 bundle apply golden output；
- 记录当前 Tool/Resource wire snapshot；
- 禁止新增 Domain→Team materialize 与 Distribution→Team source 依赖。

退出条件：所有现有 gate 绿，worktree 无无关生成物漂移。

### Wave 1：稳定引用与 DomainSurface v2（只新增）

动作：

- 在 `domain/` 新增 refs、DomainDefinition、Surface model/schema；
- 适配当前 7 个 Manager 与 3 个显式 Resource provider；
- 生成 `.gen/domain-surfaces.v2.json`；
- v1 capability catalog 继续生成，建立 v1↔v2 等价映射。

退出条件：v2 覆盖当前所有 Domain operations/resources；不改 MCP wire 和安装产物。

### Wave 2：Brain SurfaceRegistry 与 Client Manifest

动作：

- `citizen_reflect.tool_specs()` 先产出 registry entry；
- 给手写 application tools 增加 logical ref/spec；
- 从 registry 同时生成 FastMCP 注册和 Client Manifest；
- 将 `server.py` 分支逐组迁移，保留 wire byte/schema 等价性门；
- Distribution HTTP route 改为 port mount，但 URL 不变。

退出条件：live `tools/list/resources/list` 与 Manifest 同源；`server.py` 不再持工具清单真相。

### Wave 3：新增 Agent Profile 模块（影子编译）

动作：

- 创建 `agent-profile/` model/schema/release；
- System projector 从当前 Domain manager profile 兼容字段读取；
- Business projector 从 Team public API 读取；
- 生成统一 catalog/content store；
- 与现有 44 profile identity/resource view 做语义 diff。

退出条件：System/Business Profile 都能从新 Release 读取；尚不改变目标机文件。

### Wave 4：Distribution v2 双制品消费

动作：

- 新增 resolve/plan IR 与 CC/Codex adapter；
- bundle 只装 release content、rendered files 与 applier metadata；
- 不再打包 Team core/materialize compiler；
- 引入 installed-state、transaction、rollback、no-op sync；
- 用 golden test 证明新旧 CC/Codex 输出等价。

退出条件：repo-less target 无 Team/Domain/Brain 源码也可完整安装；`oc sync` 真正按 digest no-op。

### Wave 5：迁移所有权

动作：

- system manager role/policy/skill 从 Team 迁 `agent-profile/system`；
- command 迁 Distribution entrypoints，hook 迁 lifecycle；
- Team 的 MCP/cc-plugin/Hand descriptor 保留；Brain/Agent Profile 从 Team public view 投影，Distribution
  只迁 adapter 实现与安装代码；
- Brain 的 Team business read 继续走 Team Domain API，Profile read 改走 Agent Profile API。

退出条件：Team Core 的 Role/Skill/Resource/labels/selector/binding/hand 抽象未变；catalog 只移除
command/hook kind；System Role 数据迁出；所有旧名有迁移映射。

### Wave 6：删除兼容层

动作：

- 删除 Manager `profile/manifest` 接口层字段；
- Domain v1 schema/catalog 和 Team materialize 退役；
- 删除 Brain `profile_ask` 对 Team materialize 的依赖；
- 删除 bundle 对 Team source/compiler 的读取；
- 清理旧 shim、路径、文档和 `.gen`。

退出条件：依赖图满足六条硬边界；全仓搜索旧字段/路径为零或仅 migration fixture。

## 13. 现有代码到目标模块的搬迁表

| 当前路径/概念 | 终态 |
|---|---|
| `domain.Manager` typed operation kernel | 保留在 `domain/`，移除 profile/Hand/MCP 字段 |
| `domain.yaml` | 继续由 concrete Domain 的 Definition/Manager/Model 生成；兼容门后原子升级 schema v2 |
| 各 Domain Manager/Definition 的全局汇总 | `.gen/domain-surfaces.v2.json` |
| `.gen/domain-capabilities.v1.json` | 被 DomainSurfaceCatalog + Brain/Profile 各自 release 替代 |
| `citizen_reflect` 的 schema/invoke 能力 | 迁/适配进 Brain `surface.sources.domain` |
| `persona.FULL_SURFACE` 与 server 注册分支 | Brain `SurfaceRegistry + SurfacePolicy` 派生 |
| `team/core/roles` 业务角色 | 留 Team |
| `team/core/roles/*-manager` | `agent-profile/system/policies` + Domain OperatorSpec |
| `team/core/skills` 业务 skill | 留 Team |
| `team/core/skills/*-governance` 等 system skill | `agent-profile/system/skills` |
| Team catalog `mcp` | 留 Team，投影到 Business Profile requirement；Brain 从真实 SurfaceRegistry 独立生成 Client Manifest |
| Team catalog `cc-plugin` | 留 Team；经 Business Profile Release 交给 Distribution adapter |
| Team catalog `command` / `core/commands` | Distribution EntrypointSpec；领域方法引用 Profile/Skill |
| Team catalog `hook` | Distribution LifecyclePolicy |
| `team/core/hands.yaml` | 留 Team，持续定义 Hand 与 BusinessRole/Resource applicability；Distribution 只实现 adapter |
| `team/materialize/model/manifest.py` | 拆成 AgentProfileSpec + Distribution ResolvedProfile/Plan |
| `team/materialize/compile/hermes` | Distribution Hermes adapter |
| `team/materialize/compile/cc,codex` | Distribution adapters |
| `team/materialize/install` | Distribution apply/reconcile |
| `distribution/bundle/build_bundle.py` | package 已渲染 release，不再收 Team compiler |
| Brain `bundle_routes.py` | Distribution serve 实现，Brain 仅 mount |
| Brain `profile_ask` management dispatch | Brain application policy + Domain operator 闭集；不读取 Agent Profile |

## 14. 最终验收清单

架构完成不是“目录搬完”，而是以下问题都只有一个答案：

1. 一个 Domain operation 在哪里定义？—— Domain/Application source 的 stable ref。
2. 它怎样成为 MCP Tool？—— Brain SurfaceRegistry binding。
3. 哪个 Profile 需要它？—— AgentProfile requirements。
4. 它怎样落到 Claude/Codex/Cursor/Hermes？—— Distribution adapter。
5. 什么时候生成？—— release build 的显式 compile/render/package。
6. 什么时候改用户机器？—— `oc join/sync` 的 apply/reconcile。
7. 权限在哪里判？—— Brain request boundary，不在 Profile/Distribution。
8. Team 为什么不再循环？—— Team 只提供 business source；System Profile 直接从 Domain operator 投影。
9. Distribution 为什么不读 Team？—— Profile Release 已自足携带 role/skill content。
10. Brain 与 Agent Profile 怎样同步？—— 不互相写，通过 stable ref 在 Distribution join，并由跨制品 gate 校验。

只要其中任何一题需要回答“还要去另一个目录抄一份/反射注册一次/运行时猜一下”，迁移就还没完成。
