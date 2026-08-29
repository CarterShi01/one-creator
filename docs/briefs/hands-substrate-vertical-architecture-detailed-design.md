---
doc: plan
title: "Brain、Hands、Resident Hermes 与 Substrate 垂直架构详细设计"
status: implemented
owner: architect
summary: "以产品语义和事实 authority 为轴，把 OC App/Brain、Hands Plane、Resident Hermes、Substrate、Operations 与 Ops 切成可独立演进的责任域；OC App 保留人/Agent 稳定抽象，具体执行与共享技术底座移出，External 最终退役。"
last_reconciled: "2026-08-29"
adr_refs: ["0119", "0120", "0123", "0124"]
baseline: "a024cf30"
---

# Brain、Hands、Resident Hermes 与 Substrate 垂直架构详细设计

> **状态：目标设计已实施。** W0—W10 已在 2026-08-29 完成代码、合同、目录与生成式部署迁移；
> 生产环境中的 Omnigent live cutover 仍遵守它自己的 fail-closed evidence matrix，不因本次目录迁移自动授权。
> 当前现状以 [`docs/design/`](../design/README.md) 和代码为准。施工记录、Gate 与回滚见
> [`hands-substrate-vertical-architecture-implementation-plan.md`](hands-substrate-vertical-architecture-implementation-plan.md)。
>
> 基线：`one-creator@a024cf30`。权威裁决：
> [ADR 0125](../adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md)。

---

## 0. 最终裁定

OC 的目标架构由三个产品责任域、一个共享技术底座、一个部署事实投影和一个环境执行面组成：

| 责任域 | 核心问题 | 拥有的 authority |
|---|---|---|
| OC App / Brain | 用户想完成什么、谁能做、何时算完成 | 业务意图、上下文、授权、WorkExecution、验收 |
| Hands Plane | Agent 执行在哪里、用什么 Harness、Session 现在怎样 | Host、Harness、Session、allocation、binding、control receipt |
| Resident Hermes | 谁常驻等待及时与定时信息，并保持唯一连续身份 | Home、SOUL/native memory、cron、IM/webhook、持续会话、Action Chat runtime |
| Substrate | 多个产品域共同依赖哪些技术能力和计算底座 | Machine catalog、共享 inference/tool access/connectivity/observability contracts |
| Operations projection | 某环境实际部署了什么、owner 是谁、观测到什么 | Deployed Unit、Expectation、health evidence 的跨 owner read model |
| `ops/` | 怎样把各 owner 的期望安全应用到某个环境 | environment selection、assembly、prepare/apply/observe/recover receipts |

这里的 Brain、Hands、Resident Hermes 是产品概念；Substrate 是共享技术底座。Operations 和 Ops 都不是
第四、第五个业务产品。

```text
Human / Agent / Runner / Resident Hermes
                  │
                  ▼
        OC App：业务语义与稳定 facade
            │ HandsAPI       │ MachineCatalogPort
            ▼                ▼
        Hands Plane       Substrate
            │                │
            ▼                ├─ inference / tool access / connectivity
         Omnigent            └─ machines / observability

Resident Hermes ── OC App APIs
       │
       └─ Home / cron / IM / continuous timeline

owner-local runtime descriptors ─► Ops assembly ─► deployed environment
                                       │
                                       └─► Operations projection / health evidence
```

## 1. 为什么必须是垂直切分

当前问题不是目录不好看，而是四种耦合叠在一起：

1. **产品面耦合**：`RuntimeRole` 同时暴露 Session 管理与 WorkItem orchestration。
2. **应用耦合**：`oc_app/bootstrap/services.py` 同时组装 WorkItem lookup、Machine callback、AgentSpec 和
   Omnigent adapter，导致 Brain 直接知道 Provider 实现。
3. **数据耦合**：binding、intent、Host link 与 developer/reviewer/fixer orchestration 共用
   `runtime_session` repository 和 OC Object DB ownership。
4. **部署耦合**：`external/` 按第三方来源聚合，`ops/compose/stack.yml` 又内联大量 Provider 的构建、健康、
   schedule 与恢复知识。

仅移动文件不会改变任何一项 authority。垂直切分必须同时回答：

- 产品接口由谁承诺稳定；
- 状态由谁解释；
- Provider 形状在哪里被隔离；
- 谁拥有源码 pin、健康和恢复合同；
- Ops 只装配什么，而不拥有什么。

## 2. 术语闭集

### 2.1 Hands

| 术语 | 精确定义 |
|---|---|
| Hand | 可执行一类 Agent 工作的产品概念；Claude Code、Codex、Hermes 是 Hand kind |
| Hands Plane | 所有 Hand 执行资源的产品责任域，代码根为 `hands/` |
| Hands Control | Hands Plane 中管理 inventory、allocation、binding、Session control 的应用 |
| Hand Cluster | 被 Hands Control 纳管的一组 Host 与 Harness |
| Host | 某个 OS account 上与 Hands Provider 建立连接的执行宿主身份 |
| Machine | 稳定计算节点与信任边界；由 Substrate 声明，不等于 Host |
| Harness | 在 Host 上执行某种 Hand kind 的安装、认证与运行适配 |
| Session | 一次可观察、可继续、可控制的 Agent 运行现场 |
| Allocation | 一次执行请求选择 Host/Harness 的决策与约束 |
| Binding | Hands Session 与 OC 业务 ref 的最小关联，不复制业务对象 |

目录使用复数 `hands/`；API namespace 使用 `hands/*`；单个实体继续使用单数 `Hand`、`Host`、`Session`。

### 2.2 Resident Hermes

Resident Hermes 是唯一常驻 Agent 身份及其连续时间线，不是“某个一直没关的 Hermes Session”。它拥有
稳定 Home、SOUL/native memory、cron clock、IM/webhook adapter、Action Chat runtime 和 Provider-native
conversation continuity。

`Hermes Harness Session` 是 Hands 中的一种普通 Session。它可以临时、并行、销毁，不自动获得 Resident
身份、Home、cron 或 IM authority。

### 2.3 Substrate、Infrastructure、Operations 与 Ops

| 术语 | 含义 |
|---|---|
| Substrate | 跨至少两个产品域、无业务 authority、有独立合同与生命周期的技术底座 |
| Infrastructure | 面向人和 Agent 的系统资源聚合概念，不是统一代码 owner |
| Machine catalog | Substrate 拥有的稳定 Machine 身份、平台、trust zone 与恢复声明 |
| Deployed Unit | 一个 owner 的能力在某环境中的物理部署事实 |
| Operations | OC 内部读取 Deployed Unit、Expectation、health evidence 的跨 owner 投影 |
| Ops | 执行 prepare、apply、observe、recover 的环境 conductor |

不创建顶层 `infra/`、`services/`、`common/` 或新的来源型目录。

### 2.4 名称在不同载体中的写法

- Python package/文件目录使用 `snake_case`，例如 `substrate/tool_access/gateway`。
- 逻辑 `owner_ref` 和部署 unit id 使用 `kebab-case`，例如 `substrate/tool-access/gateway`。
- Contexture Tool 使用既有 namespace/verb 风格，例如 `hands/allocate-session`。
- URI scheme 表示实体类型，例如 `machine://`、`deployed-unit://`，不从目录名派生。

文中出现 `owner_ref:` 或 environment `units:` 时使用逻辑 id；出现“路径”“目录”或仓库树时使用真实文件
路径。两者可映射，但不要求字符串完全相同。

## 3. 架构原则

### 3.1 稳定抽象可以在 OC App，implementation ownership 不必在 OC App

OC App 是人和 Agent 的统一产品门面。`HandsRole`、Infrastructure/Machine 查询、未来 Resident 操作抽象
都可以出现在 OC App 的 capability tree 中，但它们只能依赖稳定 API/Port，不能因此把 Provider adapter、
repository 和运行状态纳入 OC App。

### 3.2 每类事实只有一个解释者

- WorkItem outcome 由 WorkItem 解释。
- Card/DAG 由 WorkPlan/Kanboard 解释。
- flow retry/checkpoint 由 Prefect 解释。
- Host/Harness/Session live state 由 Hands Provider 解释。
- Session allocation/binding/control receipt 由 Hands Control 解释。
- WorkExecution ordering、HITL、result 与 acceptance 由 WorkExecution 解释。
- Resident identity/Home/cron/IM continuity 由 Hermes 解释。
- Machine identity/trust/recovery declaration 由 Substrate Machines 解释。
- 某环境当前部署和健康只由 Operations/Ops evidence 投影，不反向变成业务事实。

### 3.3 来源不是 owner，常驻也不是 owner

第三方、开源、容器、sidecar、长期运行都不能决定目录。LangBot/RSSHub 即使常驻，仍是 Content Ingress
Provider；Omnigent 即使独立服务，仍是 Hands Provider；Hermes Studio 即使是 Web 服务，仍是 Hermes
操作面。

### 3.4 跨域只过 API/Port

- OC 业务模块只依赖 `HandsAPI`、`MachineCatalogPort` 等窄合同。
- Hands 不 import OC domain、repository 或 Contexture Tool。
- Substrate 不 import WorkItem、Team、Schedule 或 Hands domain。
- Provider-native DTO、环境变量、异常和 SDK 类型只存在于 owner-local adapter。
- bootstrap 是唯一允许装配具体实现的位置；进程内装配不等于同一 owner。

### 3.5 不以微服务化证明边界

第一阶段允许 OC App 在同一进程内实例化 Hands Control。边界由 package dependency、API、状态 authority
和测试保证。只有生命周期、扩缩容、安全或故障域需要时，才把 `HandsAPI` 替换为远程 client。

## 4. 目标仓库结构

```text
one-creator/
├── oc_app/                              # Brain 与稳定产品 facade
│   ├── capabilities/
│   │   ├── hands/                       # hands/* 产品接口
│   │   └── infrastructure/              # Machine/Infrastructure 查询接口
│   └── modules/
│       ├── execution/                   # WorkExecution authority
│       ├── work_plan/providers/kanboard/
│       ├── notebook/providers/silverbullet/
│       └── content_ingress/providers/
│           ├── langbot/
│           ├── rsshub/
│           └── chubbyskills/
│
├── hands/                               # Hands Plane
│   ├── control/
│   │   ├── api/
│   │   ├── application/
│   │   ├── domain/
│   │   └── adapters/
│   ├── providers/omnigent/
│   ├── runner/
│   │   ├── oc_runner/
│   │   ├── package/
│   │   └── providers/prefect/
│   └── remote_access/
│       ├── happy/
│       └── bridges/
│
├── hermes/                              # Resident Hermes
│   ├── runtime/
│   ├── scheduling/system_jobs/
│   ├── ingress/
│   ├── surfaces/
│   │   ├── webui/
│   │   └── studio/
│   ├── build/
│   ├── patches/
│   └── operations/
│
├── substrate/                           # 跨产品技术底座
│   ├── machines/
│   ├── compute/container_runtime/
│   ├── inference/router/
│   ├── tool_access/
│   │   ├── gateway/
│   │   └── providers/{lark,playwright}/
│   ├── connectivity/{ingress,derp}/
│   └── observability/telemetry_ingest/
│
├── storage/
├── cockpit/
├── distribution/
├── ops/                                 # 环境装配与现场动作
│   ├── environments/
│   ├── assembly/
│   ├── apply/
│   ├── observe/
│   ├── recover/
│   └── .gen/
└── tools/
```

目录表达生命周期 owner，不要求每个目录都成为 Contexture Role，也不要求每个 owner 独立进程。

## 5. OC App / Brain 边界

### 5.1 OC App 拥有

- Goal、Project、ProjectIntent。
- WorkItem、WorkPlan、Card 业务语义和 acceptance。
- WorkExecution attempt、lease、HITL、business ordering、result/evidence digest。
- Team 的 Agent、Role、Profile、Hand kind suitability 和能力政策。
- Schedule 的用户业务对象与授权。
- Conversation、Memory、Notebook、Content Ingress 的业务语义。
- 面向人、Agent、Runner 的稳定 facade、认证、授权和审计。

### 5.2 OC App 不拥有

- Omnigent Host/Harness/Session live state。
- Hands allocation/binding/control reconcile。
- Provider transcript、terminal bytes、workspace 文件镜像。
- Resident Hermes Home、native cron store、IM login state。
- Machine YAML 的 canonical repository。
- Provider 源码 pin、Dockerfile、backup script 或 health implementation。
- 整个部署栈的 canonical registry。

### 5.3 HandsRole 是 facade，不是 repository owner

目标 Capability：

```text
hands/capabilities
hands/hosts
hands/host-get
hands/harnesses
hands/sessions
hands/session-get
hands/allocations
hands/allocation-get
hands/bindings
hands/binding-get
hands/allocate-session
hands/adopt-session
hands/release-binding
hands/update-session
hands/interrupt-session
hands/archive-session
hands/delete-session
hands/host-links
hands/link-host
hands/reconcile-intents
hands/reconcile-bindings
```

`HandsRole` 调用 `channels.hands_api`。它负责 Contexture description、输入输出投影和 caller scope，不包含
Omnigent client、SQL 或 placement 算法。

普通 Agent 只能看到 scoped inventory 与低影响控制；跨 owner inventory、adopt、delete、reconcile 和
Host/Machine link 必须 founder 或 machine principal 授权。渐进披露的具体层级由另一项设计实现，本设计只
规定权限和 authority 不随披露层变化。

## 6. Hands Plane 设计

### 6.1 Hands Control 拥有的状态

| 实体 | 关键内容 | 不包含 |
|---|---|---|
| `HandSessionIntent` | request id、idempotency key、effective grant ref、placement constraints、状态 | WorkItem 正文、Provider transcript |
| `HandSessionBinding` | provider session ref、business refs、allocation ref、relationship、revision | Session live status、文件、terminal |
| `HandAllocation` | candidate set、selected Host/Harness、policy revision、reason digest | Team Role 定义、Machine 密钥 |
| `HandHostLink` | provider Host ref ↔ `machine://`、校验 receipt、revision | Host heartbeat 副本 |
| `HandControlReceipt` | operation、target、provider receipt、outcome、observed_at | Provider 的完整事件流 |

Provider inventory 始终 fresh-read。Provider 不可达时返回 `availability=unavailable|unknown`，不能拿旧
Activity cache 冒充 live truth。

### 6.2 Hands 不拥有业务 orchestration

当前 `RuntimeSessionOrchestration` 包含 developer/reviewer/fixer 顺序和 WorkItem acceptance。目标是将其并入
现有 `oc_app/modules/execution`：

```text
WorkExecutionOrchestration
  workitem_ref
  card_ref / run_ref
  steps[]
    role_ref
    execution_request_ref
    hand_binding_ref
    outcome_digest
    evidence_refs[]
  acceptance_ref
```

WorkExecution 只保存 Hands ref 和 digest；Hands 不解释 reviewer 是否通过，也不关闭 WorkItem。

### 6.3 ExecutionRequest 与 Allocation

Brain 生成 provider-neutral 请求：

```text
ExecutionRequest
  subject refs       WorkItem/Card/Run/Project
  role requirement   developer/reviewer/fixer/...
  hand requirements  allowed/preferred kinds
  capability needs   tools/model/filesystem/network
  policy ceiling     autonomy, approval, data scope, cost/time
  workspace intent   logical workspace/worktree relationship
  idempotency key
```

Hands 将请求解析为 Allocation：

```text
ExecutionRequest
    └─ candidate Hosts/Harnesses
         └─ policy + capacity + trust filtering
              └─ selected allocation
                   └─ provider-specific Session create
                        └─ HandSessionBinding
```

OC 可以规定必须满足什么，不指定 Omnigent 内部字段。Hands 可以基于 Provider capability 和 live capacity
选择如何满足，但不能扩大 OC policy ceiling。

### 6.4 AgentSpec 两段编译

现有 `runtime_session/adapters/agent_spec.py` 必须拆分：

1. `ExecutionGrantCompiler` 位于 Brain/WorkExecution 一侧：读取 WorkItem、Role、Tool policy、principal 与
   data scope，输出 provider-neutral、版本化、可审计的 `ExecutionGrant`。
2. `OmnigentAgentSpecMaterializer` 位于 `hands/providers/omnigent`：结合 Host/Harness capability、Provider
   schema 与 Server ceiling，生成 Agent YAML/Policy。

硬不变量：

- Hands 不回读 WorkItem repository。
- Materializer 不能扩大 grant。
- grant、materialized spec、provider receipt 均有 digest 与 revision。
- secret value 不进入 grant、spec digest、日志或 transcript；只传 credential reference。

### 6.5 Workbench 与控制线

```text
Workbench line:
Browser ───────────────► Omnigent Server
  chat / terminal / files / diff / approval / ad-hoc Session CRUD

Managed control line:
Runner or Agent ─► OC HandsRole ─► HandsAPI ─► Omnigent Server
  allocate / create / bind / interrupt / archive / reconcile

Business line:
Agent inside Session ──► Contexture MCP ──► OC App
```

OC App、Cockpit Panel 和 Gateway 都不得代理 terminal、file、chat stream。Cockpit 只保存导航 deep link。

## 7. Runner 与 Prefect

Runner 的 lifecycle owner 是 Hands，因为它负责把自动执行稳定落到 Hand Session；但 Runner 仍是
WorkExecution consumer，不是 Hands 的业务 authority。

Runner 保留：

- claim/renew Card execution lease。
- 建立受控 workspace。
- 启动和恢复 Prefect durable flow。
- 调用 Hands 分配、创建和控制 Session。
- 处理 durable HITL、重试与 checkpoint。
- 向 WorkExecution 回报 outcome/evidence。

Prefect 继续拥有 flow attempt、retry、pause/resume、checkpoint。Hands 只拥有每一步使用的 Session 和控制
事实。Runner 不得凭 provider process exit code直接宣布 WorkItem 完成。

物理迁移分两步：先改变 lifecycle owner 与依赖方向，后将顶层 `runner/` 移到 `hands/runner/`。发布 artifact
名称、安装服务名和外部配置可以在兼容期保持不变。

## 8. Resident Hermes 设计

### 8.1 Hermes 拥有

- Resident Agent runtime 和唯一 identity。
- Provider Home、SOUL、native memory、conversation continuity。
- cron clock 与 system job canonical declarations。
- IM/webhook ingress 与平台登录态。
- Action Chat execution runtime。
- Hermes WebUI、Studio、build、patch。
- Hermes 专属 health、backup、restore、upgrade 合同。

### 8.2 OC App 拥有 Hermes 的哪些抽象

OC App 已有 AgentRun、Schedule、Conversation、Team 等稳定产品接口。未来如果增加 Resident 聚合 facade，
它只能组合这些公开 API，不创建第二份 Hermes 领域模型。推荐名称是 `resident/*` 或现有能力组合，不把
Provider 名散布到通用 `oc_app/platform`。

Provider adapter 按消费者归位：

| 当前接缝 | 目标 owner |
|---|---|
| `platform/connectors/hermes_schedule.py` | Schedule consumer adapter |
| `platform/connectors/hermes_cron.py` | AgentRun/maintenance adapter |
| `platform/connectors/hermes_provider.py` | Team usage/provider metadata adapter |
| `platform/notifications/lark.py` | 实际使用它的 Team/learning adapter |

若多处消费者需要同一 Hermes wire DTO，可在 `hermes/api` 提供窄 typed client；不能重建通用 connectors 桶。

### 8.3 System jobs 的 owner

目标位置：

```text
hermes/scheduling/system_jobs/jobs.json
hermes/scheduling/system_jobs/reconcile.py
```

Hermes 拥有“这些任务属于 Resident Hermes 且如何表达”；Ops 环境声明决定“core 环境启用哪些 job”，并在
apply 时调用 reconciler。Provider Home 继续是物理 cron authority。

## 9. Substrate 设计

### 9.1 准入条件

组件进入 `substrate/` 必须同时满足：

1. 当前至少被两个产品域实际消费，而不是“未来也许复用”。
2. 有独立稳定合同、生命周期、健康与安全边界。
3. 不拥有 Goal、WorkItem、Session、Resident identity 等业务事实。
4. 替换一个消费者后仍有独立存在价值。
5. 消费者经 network Port、CLI contract 或 typed client 使用，不 import 内部实现。

若不满足，组件归实际 consumer/provider；暂未形成 owner 的实验项进入 `experimental/` 或 roadmap，不因
方便而塞入 Substrate。

### 9.2 Machine catalog

当前 `oc_app/modules/infra` 只剩 Machine 声明。目标将 domain、YAML、schema、repository 与静态 validation
迁到 `substrate/machines`。

Machine 保留稳定 URI：

```text
machine://core-host
machine://windows-dev
machine://windows-vps
machine://l3-host
machine://beijing-public-host
```

Machine 声明拥有稳定 identity、platform、machine type、trust zone、presence、criticality、健康与恢复
合同。secret、真实登录态、私有地址和 Hands live capacity 不得进入声明。

OC App 保留 `InfrastructureRole` 或 `Machines` facade，依赖 `MachineCatalogPort`。Hands 通过同一 Port
验证 Host/Machine link。Ops 使用 Machine descriptor 做环境约束与 health probe。三者都不解析 YAML。

### 9.3 Substrate domains

- `compute/container_runtime`：共享宿主容器能力与合同；具体环境安装由 Ops apply。
- `inference/router`：跨产品模型请求路由。
- `tool_access/gateway`：共享工具入口与 route policy；Lark/Playwright provider 位于其下或独立 domain，
  取决于实际消费者是否超过一个。
- `connectivity/ingress`：跨产品 ingress contract；只服务一个产品的 nginx 配置归该产品。
- `connectivity/derp`：共享连接中继。
- `observability/telemetry_ingest`：跨产品 telemetry ingestion，不拥有业务状态。

Substrate 不提供统一 `SubstrateService`、`common client` 或 Contexture Role。每个 domain 有自己的合同。

## 10. External 退役与归属矩阵

| 当前路径/组件 | 目标 owner | 理由 |
|---|---|---|
| `external/execution/omnigent` | `hands/providers/omnigent` | Hands Session Provider |
| `external/execution/prefect` | `hands/runner/providers/prefect` | Runner durable flow Provider |
| `external/execution/kanboard` | `oc_app/modules/work_plan/providers/kanboard` | Card/DAG authority adapter |
| `external/notebook/silverbullet` | `oc_app/modules/notebook/providers/silverbullet` | Notebook Provider |
| `external/connectors/langbot` | `oc_app/modules/content_ingress/providers/langbot` | Content ingress Provider |
| `external/connectors/rsshub` | `oc_app/modules/content_ingress/providers/rsshub` | Content ingress Provider |
| `external/tools/chubbyskills` | `oc_app/modules/content_ingress/providers/chubbyskills` | material extraction/ingress capability |
| `external/gateway/agentgateway` | `substrate/tool_access/gateway` | 跨产品 tool access |
| `external/tools/lark` | `substrate/tool_access/providers/lark`，通过准入复核 | 共享平台工具 Provider |
| `external/tools/playwright` | `substrate/tool_access/providers/playwright`，通过准入复核 | 共享浏览器工具 Provider |
| `external/inference/cli-proxy-api` | `substrate/inference/router` | 跨产品 inference routing |
| `external/gateway/derper` | `substrate/connectivity/derp` | 跨产品 connectivity |
| `external/gateway/happy-server` | `hands/remote_access/happy` | Hands 现场远程访问 |
| socat bridges | `hands/remote_access/bridges` 或实际唯一 consumer | 不能因都走网络而归 Substrate |
| `external/connectors/n8n` | `experimental/automation` 或 roadmap | 尚无稳定 owner/contract，不强行晋级 |
| compose-only `otel-ingest` | `substrate/observability/telemetry_ingest` | 跨产品 telemetry |

每次迁移必须先证明目标 owner，而不是按这张表机械移动。如果实际消费者证据不满足 Substrate 准入，Lark、
Playwright 或 ingress 应回到唯一 consumer。

## 11. Provider 资产与 runtime descriptor

每个 owner 自己保存：

- source/image pin 与 provenance；
- Provider adapter 和版本兼容矩阵；
- configuration template 与 secret reference schema；
- health contract；
- state custody、backup、restore、upgrade procedure；
- deploy fragment；
- tests 和 release gate。

统一 descriptor 最小形状：

```yaml
schema_version: 1
unit: omnigent-server
lifecycle_owner: hands/providers/omnigent
implements: [hands.inventory.v1, hands.control.v1]
serves: [hands, cockpit-workbench]
authority: omnigent-session-live-state
artifacts:
  image: <pinned digest or source lock>
state_custody:
  stores: [omnigent-database, omnigent-artifacts]
secrets:
  refs: [secret://omnigent/server]
health:
  contract: health://hands/omnigent-server
deployment_fragment: deploy/compose.fragment.yml
```

schema 可以统一，内容 ownership 不统一。Ops 只能读取和校验 descriptor，不能复制为第二份手写 catalog。

## 12. Operations 与 Ops

### 12.1 Operations projection

当前 `oc_app/modules/operations` 的 Deployed Unit/Expectation 可以保留为内部 read model，但 canonical input
必须从 owner-local descriptors 和 environment selection 生成，而不是继续手写全局 owner 表。

URI 调整：

```text
infra://<name>  ->  deployed-unit://<name>
```

例如：

```yaml
ref: deployed-unit://agentgateway
owner_ref: substrate/tool-access/gateway
machine_ref: machine://core-host
```

Operations 只解释部署和健康投影，不创建同名 Contexture Role，不反向拥有 service/provider。

### 12.2 Ops assembly

```text
owner-local descriptors
        +
ops/environments/core.yaml
        │
        ▼
validate owner / contract / secret refs / Machine refs
        │
        ▼
generate deterministic stack + expectations
        │
        ▼
prepare → apply → observe → recover
        │
        └─ receipts + health evidence
```

`ops/compose/stack.yml` 可在过渡期继续提交，但最终必须是生成物或薄入口。Provider-specific build、backup、
restore、schedule 和 probe 实现回到 owner；Ops 只编排调用顺序。

## 13. 数据 authority 与迁移目标

### 13.1 Hands store

Hands 使用独立逻辑 store：

```text
storage://hands.control
```

初期可与 OC Object DB 共用 SQLite 物理文件以降低部署风险，但 repository ownership、schema namespace、
backup manifest 和 migration 必须独立。目标表：

```text
hand_session_intent
hand_session_binding
hand_allocation
hand_host_link
hand_control_receipt
```

首轮保留既有 `rti_`、`rtb_` 等稳定 ID，避免破坏 Prefect checkpoint、deep link 和审计 receipt。ID prefix
不是 owner，不必与表名同时重写。

### 13.2 WorkExecution store

`runtime_session_orchestration` 迁到 WorkExecution ownership，目标名：

```text
execution_orchestration
execution_orchestration_step
```

初期保留 `rto_` ID。WorkExecution 只保存 `hand_binding_ref`、outcome digest 和 evidence refs。

### 13.3 永不迁移的数据

- Omnigent Session live status。
- transcript/chat content。
- terminal stream。
- provider workspace 文件或绝对路径镜像。
- Hermes Home、native memory、IM login state。
- Prefect checkpoint 和 Kanboard Card/DAG。

## 14. API、ref 与配置兼容

### 14.1 Contexture refs

| 旧 ref | 新 ref |
|---|---|
| `runtime/capabilities` | `hands/capabilities` |
| `runtime/hosts` | `hands/hosts` |
| `runtime/harnesses` | `hands/harnesses` |
| `runtime/sessions` | `hands/sessions` |
| `runtime/session-get` | `hands/session-get` |
| `runtime/bindings` | `hands/bindings` |
| `runtime/managed-session-get` | `hands/binding-get` |
| `runtime/create-managed-session` | `hands/allocate-session` |
| `runtime/bind-session` | `hands/adopt-session` |
| `runtime/release-binding` | `hands/release-binding` |
| `runtime/reconcile-intents` | `hands/reconcile-intents` |
| `runtime/reconcile-bindings` | `hands/reconcile-bindings` |
| `runtime/update-managed-session` | `hands/update-session` |
| `runtime/interrupt-managed-session` | `hands/interrupt-session` |
| `runtime/archive-managed-session` | `hands/archive-session` |
| `runtime/delete-managed-session` | `hands/delete-session` |
| `runtime/host-links` | `hands/host-links` |
| `runtime/link-host` | `hands/link-host` |
| `runtime/create-orchestration` | `work-execution/create-orchestration` |
| `runtime/orchestration-get` | `work-execution/orchestration-get` |
| `runtime/orchestrations` | `work-execution/orchestrations` |
| `runtime/orchestration-usage` | `work-execution/orchestration-usage` |
| `runtime/append-orchestration-step` | `work-execution/append-orchestration-step` |
| `runtime/close-orchestration` | `work-execution/close-orchestration` |

如果 Contexture 不支持隐藏 alias，不保留第二棵可发现 Role；在同一发布更新 Runner、generated manifests 和
clients，并只在 HTTP/Machine API 层维持兼容路由。

### 14.2 HTTP/Machine API

目标 Runner 路由：

```text
/v1/runner/hands/sessions
/v1/runner/hands/session
/v1/runner/hands/interrupt
/v1/runner/hands/archive
/v1/runner/hands/release
/v1/runner/execution/orchestrations
```

旧 `/v1/runner/runtime/*` 保留一个完整发布周期，内部调用同一新 Application，不复制状态机。

### 14.3 配置

```text
OC_HANDS_*          canonical
OC_RUNTIME_*        one-release read fallback

runner.hands        canonical
runner.runtime      one-release read fallback
```

若新旧键同时出现且值不同，启动必须 fail closed 并指出冲突，不能静默选一个。

## 15. 安全边界

- Workbench identity 与 OC business principal 分离；浏览器直连 Omnigent 不赋予 OC 业务权限。
- Hands workload credential 只允许调用 Hands/Execution 所需的 Machine API scope。
- Host/Machine link 是高影响 identity 动作，必须显式 machine ref、provider Host proof、actor 和 receipt。
- Allocation 必须同时满足 OC grant、Machine trust zone、Hands Provider ceiling；任何一层拒绝都不能降级绕过。
- Provider secret 只以 reference 注入，owner descriptor、generated stack、receipt 和日志中都不得出现 value。
- Resident Hermes maintenance credential 与 founder interactive credential 分开；cron 不持 founder token。
- Substrate 服务不得以共享为由获得 OC Object DB、Hermes Home 或 Hands store 的直接读取权。

## 16. 可观测性与失败语义

所有跨进程读取至少携带：

```text
source
observed_at
availability = available | unavailable | unknown | unsupported
```

区分：

- `declared`：owner 声明期望存在。
- `deployed`：Operations 有环境部署事实。
- `healthy`：Ops probe 在有效 freshness 内成功。
- `online`：Provider 当前报告 live availability。
- `schedulable`：业务政策与 live capacity 的交集允许分配。

任何页面或 API 不得把 `unknown` 转成空数组、offline 或 healthy。Activity 是 join/read model，不再保存已被
Hands Provider 覆盖的同源 heartbeat 和 Session inventory。

## 17. 备份、恢复与故障域

| authority | 备份 owner | 恢复重点 |
|---|---|---|
| OC business store | OC/Storage | WorkItem、Execution、授权与审计一致性 |
| Hands control store | Hands/Storage | intent、binding、allocation、receipt，不含 live transcript |
| Omnigent state | Hands Omnigent Provider | Session metadata、Provider artifacts、Workbench continuity |
| Hermes Home | Hermes/Storage | Resident identity、native memory、cron、IM continuity |
| Prefect | Hands Runner Provider | flow/checkpoint durability |
| Kanboard | WorkPlan Provider | Card/DAG authority |
| Machine declarations | Substrate | Git/as-code 与 schema validation |
| generated deployment projection | 不备份或仅存 receipt | 从 owner descriptors + environment selection 重建 |

恢复顺序由 Ops 编排，但每个 owner 提供自己的可测试 restore contract。不能用“全栈恢复脚本”掩盖各 authority
没有独立恢复证明的问题。

## 18. 架构门禁

静态禁止：

- `oc_app/modules/*` 直接 import `hands.*` implementation；bootstrap 装配例外。
- `hands/*` import `oc_app.modules.*`、`oc_app.capabilities.*` 或 Contexture Tool。
- `substrate/*` import 任何业务 module。
- `oc_app/platform` 出现新增的 `omnigent`、`hermes`、`kanboard`、`prefect`、`lark`、`playwright`、
  `silverbullet` provider implementation。
- `ops/` 保存 Provider source pin、业务 adapter、专属 backup/restore 实现。
- 新增 `external/` runtime asset。
- 新增 `common/`、`shared/`、`services/` 抽屉。

正向要求：

- 每个 runtime descriptor 有唯一 `lifecycle_owner`。
- 每个 Deployed Unit 指向有效 owner descriptor 和 Machine ref。
- 每个 cross-domain dependency 指向公开 API/Port。
- 每个 state table 在 facts contract 中只有一个 authority owner。
- 每个兼容 alias 有删除版本和调用计数证据。

## 19. 非目标与明确延期

- 本设计不恢复 Architecture/Brain 查询 Role；它只稳定未来投影所需 owner 边界。
- 不把 OC App 拆成多个业务微服务。
- 不要求 Hands Control 第一阶段成为独立网络服务。
- 不把 Resident Hermes attach 到普通 Omnigent Session；没有身份连续性证据前维持双轨。
- 不用 Omnigent schedule 替换 OC Schedule 或 Hermes resident cron。
- 不用 n8n 重建统一 orchestration。
- 不在本次迁移中重写所有稳定 ID prefix。
- 不因目录改名改变 Kanboard、Prefect、Omnigent、Hermes Home 的现有数据格式。
- 不把 Cockpit Infrastructure 页面变成新的 authority。

## 20. 最终验收

设计全部落地必须同时满足：

1. 顶层存在 `hands/`、`substrate/`，不存在 `external/` 和顶层 `infra/`、`services/`。
2. OC App 暴露稳定 `hands/*` 与 Infrastructure/Machine facade，但业务模块不依赖 Provider implementation。
3. Hands 独立拥有 Session intent/binding/allocation/Host link/control receipt。
4. developer/reviewer/fixer orchestration 由 WorkExecution 解释，Hands 只持 binding ref。
5. Workbench 网络流量不经过 OC App；Session 内业务写仍只经过 OC App。
6. Omnigent live state、terminal、files、transcript 没有进入 OC/Hands control DB。
7. Resident Hermes 的 Action Chat、真实 IM、Schedule CRUD/run-now、Home identity 与持续时间线无回归。
8. Machine authority 位于 `substrate/machines`，`machine://` 不变；旧 `infra://` 已迁为
   `deployed-unit://`。
9. owner-local descriptors 能确定性生成环境 stack 和 Operations projection；Ops 中无 Provider-specific
   implementation。
10. Prefect durable flow、Kanboard Card/DAG 和 WorkItem acceptance authority 不变。
11. 旧 `runtime/*`、`OC_RUNTIME_*` 与部署 alias 经过一个发布周期后有零调用证据并被移除。
12. 三条 golden journey 都保存真实收据：交互 Hand、自动 Runner、Resident Hermes。

这些条件缺一不可。目录已经搬完、单元测试全绿或 Compose 容器都 healthy，均不能单独宣布架构迁移完成。
