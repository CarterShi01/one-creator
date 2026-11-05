---
doc: research
title: "OC 商业化核心能力、Agent 控制外环与旧系统大瘦身调研"
adrs: ["0005", "0008", "0119", "0126", "0129", "0141", "0142", "0143", "0144", "0147", "0148"]
last_reconciled: "2026-11-05"
---

# OC 商业化核心能力、Agent 控制外环与旧系统大瘦身调研

> ⚠️ **历史调研档**：本文是 2026-11-05 面向下一阶段瘦身的产品与架构研究，不是已经生效的设计 canon，
> 也不授权直接删除生产数据、Provider 或迁移资产。稳定结论必须另立 ADR，并在数据迁移、商业 journey 与
> 真实 Agent 闭环通过后写回 `docs/design/`、handbook、runbook 和发行合同。

**调研问题：**在保持 OC 商业化完整能力的前提下，哪些能力必须留在 OC，哪些只是旧实现；Hermes、
AgentGateway、OpenViking、Kanboard、Prefect、Omnigent 及其他开源组件应保留、替换、迁出还是删除？

**调研口径：**以商业化路线实际承诺给用户的能力、v3.0.0 tag 内的实现与验收、当前 master 的产品分离结果
三者交叉判断。不能只看某个 README，也不能把“Personal 镜像能启动”误写成“完整自动化已经不需要运行面”。

**本轮没有做的事：**没有删除代码、迁移数据、改变 Compose、停服务或修改产品合同。许可证判断只用于工程
风险分级，不构成法律意见；商业发行前仍需对固定 commit、镜像及传递依赖做正式合规审查。

## 0. 最终结论

### 0.1 OC 的准确定位

“云大脑”只描述了 OC 的持久上下文层，不能覆盖完整产品。结合商业路线和已经验收的用户闭环，OC 更准确的
定位是：

> **OC 是跨人、跨 Agent、跨机器的业务事实与外环控制大脑。**它拥有 Project、Work、Expert Team、消息、
> 权限、Agent desired/observed state、自动化策略、运行回执和审计；Agent 拥有自己的内环推理、模型、
> MCP、Connector、工作区执行和 Provider-native Session。

这不是被动数据库。OC 必须运行确定性的外环：从当前业务事实推导下一步、开放可领取工作、管理 lease、处理
重试与 HITL、发出控制意图、接收 Agent 状态并幂等推进 DAG。早期 [ADR 0008](../adr/0008-nested-react-loops-inner-outer-boundary-and-control-plane-single-writer.md)
已经给出这个核心：Agent 做单任务内环，OC 是外环单写者；执行方 pull 工作，OC 不必直接 spawn Agent。

同时，OC 不应成为另一个 Agent Runtime 或工具平台：

- OC 不持有模型 API key，不替 Agent 运行 LLM；
- OC 不直接连接 GitHub、Playwright、飞书等外部 MCP；
- OC 不代理 Team Tool 调用，不保存外部 MCP credential/endpoint/session；
- OC 不拥有 Agent transcript、terminal、工作副本或 Provider 私有数据库；
- OC 可以保存“希望 Agent 做什么”的 desired state 和“Agent 实际做到哪里”的 observed state，
  但实际执行由 Agent 发起的连接完成。

因此，目标不是“纯存储”，而是“**有状态、有治理、有自动化外环，但没有模型/工具/执行内环**”。

### 0.2 对 Kanboard、Prefect、Omnigent 的直接回答

| 当前组件 | 它承载的产品能力 | 能力是否必须 | 组件本身是否必须 | 建议终局 |
|---|---|---:|---:|---|
| Kanboard | Task、状态、依赖 DAG、评论 | 是 | 否 | 迁入 OC 原生 Work Store 后删除 |
| Prefect | Attempt、定时/调度、重试、超时、暂停/恢复、HITL 协调 | 是 | 否 | 先保留，待 OC 原生 Automation Controller 达到 parity 后删除 |
| Omnigent | Agent/Host/Harness、Session、usage、HITL、Workbench、真实执行控制 | 其中的注册、状态、运行与控制能力必须；Workbench/terminal 属于可选执行体验 | 否，但替换代价最大 | 从默认 Core 迁成可选 Execution Adapter；通用 Agent Pull Protocol 达标前不得直接删除 |

所以，不是“三个都少不了”，也不是“三个都可以现在删”。**不可少的是它们目前承载的产品语义。**

- Kanboard 最适合先替换：Work 本来就是商业组件，业务真相留在第三方卡片服务只会增加一套 API token、恢复链和
  权威边界；现有 `WorkStore` Port 已提供原生替换缝。
- Prefect 不能在自动化控制合同落地前删除，否则会直接丢掉 retry、pause/resume、HITL 和 crash recovery。
  但 OC 的业务 DAG 已在 Work；Prefect 实际只跑“一次 Task Attempt”，最终可由一套很窄的事务 outbox、lease、
  timer 和 reconciler 取代，不需要再养完整工作流平台与独立数据库。
- Omnigent 的已验收面最宽，应最后处理。它不是 OC Core 的长期必要依赖，但在新 Agent 协议能证明 Agent 注册、
  能力快照、Session/Run、HITL、用量、断线恢复、停止/接管等价之前，直接下掉会让“自动做”退化为只有状态没有执行。

### 0.3 第一轮裁剪裁决

| 裁决 | 对象 |
|---|---|
| 从 Core 产品方向删除 | Hermes 全系及专用 facade/bundle；AgentGateway/A2A Tool Gateway；GitHub/Playwright/Lark 等外部 MCP runtime；OpenViking；SkillOpt 直连；CLIProxy/model router；原生 Assistant/Chat/Speech |
| 先迁数据/能力再删除 | Kanboard、Prefect、OpenViking 数据与恢复链、Team MCP binding、旧 Resident/Hands provider-specific 控制面 |
| 迁出默认 Core、暂留可选兼容包 | Omnigent；必要时仅作为官方 managed-execution adapter，不进入基础镜像和首次启动 |
| 必须保留并强化 | Account/AuthZ/Plan/Audit、Projects、Work、Expert Teams、Message、Agent Registry/State、Automation outer loop、Schedule/Reconciliation、通用 OC MCP、Cockpit、原生存储、备份恢复、通用 Agent 接入与发行 |

## 1. 证据基线：用户真正购买什么

### 1.1 商业路线不是一个存储 SKU

[商业包装基线](../briefs/contextoctopus-commercial-packaging-and-entitlements.md)把产品收敛为四个持久组件：

1. **Core**：身份、私有存储、Agent 连接、生命周期和产品壳；
2. **Projects**：长期意图、上下文、决定与资源；
3. **Work**：行动、执行、审核与交付；
4. **Expert Teams**：从材料和经验中形成的可复用角色与 Skill。

其中 Free 的完整个人闭环不是“存进去再读出来”，而是：建立 Project → 形成 Work → 使用 Expert Team →
连接一个 Agent → 保留结果上下文。Personal Pro 明确销售更深的自动化、调度、评测和编排；Enterprise 销售多人、
策略、审批、审计与规模。这些承诺决定以下能力不能因瘦身被抹掉：

- Project/Work/Team 的业务对象和治理；
- 一个或多个 Agent 的身份、能力、在线/离线、状态与执行记录；
- manual/automatic 工作、依赖推进、暂停、恢复、重试与人工接管；
- Schedule、Reconciliation、Team 学习/评测等可恢复 loop；
- Message/HITL、结果验收、成果和审计回执；
- 安装、升级、备份、恢复、导出和安全降级。

Automation、Runtime、Knowledge、Connector 不应新增成首发商业组件，但它们中的必要能力是四个组件的内部能力，
不是都能删除。

### 1.2 v3.0.0 的 release note 只写了入口，不代表 tag 只有入口

[v3.0.0 release note](../releases/v3.0.0.md)主要记录 Windows/VS Code/Claude Code 经通用 OC MCP 完成
设备授权和首轮真实使用。这是当次发布文案的重点，不是 tag 内能力的上限。

`v3.0.0` tag 同时包含：

- `automation/task_execution.py`、Prefect flow 与 central dispatcher；
- `check_task_automation.py`、`check_automation_control.py`、`check_task_sessions.py` 等门禁；
- Task revision 与 control revision CAS；
- Agent/Host/Harness readiness、Attempt 快照与 Session binding；
- exactly-once 目标下的幂等 begin、重试复用、HITL block/resume；
- automation control ↔ human control 接管/交还；
- stop、失败修复、completion evidence 和 acceptance 判断。

更关键的真实链证据在 [Omnigent Runtime Plane Gates](../evidence/omnigent-runtime-plane-gates.json)：

- `AUTO-01` 证明一张受依赖控制的 automatic Kanboard Task，经 Prefect、Pi Hand、真实 Host 和模型链只完成一次；
- `HOST-01` 证明 Host 断线/重连和 grant 撤销/重发没有复制 Host 或重复执行；
- `UI-01` 覆盖真实 HITL、terminal、文件/diff 和跨账号 Session 拒绝；
- backup、恢复、Workbench ingress 和 200 Session inventory 也有独立 gate。

因此，下一阶段必须把这些当成**迁移 parity 清单**，不能把“删掉三个框架后能启动”当成成功。

### 1.3 当前 Personal 分离结果证明了什么、没有证明什么

[商业闭环最终本地门禁](../evidence/contextoctopus-commercial-loop-final-gate-2026-10-31.md)证明 Personal OC App
镜像中没有 Hermes、Prefect、Omnigent、SkillOpt package/module，且 Account、Project、Work、Expert Team、Resident、
Information、Schedule 等合同能通过离线门禁。这证明：

- OC 的业务应用可以与 Agent Runtime package 解耦；
- Hermes、Prefect、Omnigent 不需要编进基础 OC App 镜像；
- provider-neutral 的 API、状态和商业门禁有现实基础。

它没有证明：

- automatic Task 已在不使用 Prefect/Omnigent 时完成真实执行；
- Host/Agent control、HITL、retry、takeover、terminal/Workbench 已由原生 Core 替代；
- 当前五容器 Personal runtime 已经瘦成三容器。当前 `deployment/personal/compose.yaml` 仍要求
  Edge、Panel、OC App、Kanboard、OpenViking。

这两组证据并不冲突：一个证明“业务 Core 能独立装配”，另一个证明“完整执行闭环当前由外部运行链承载”。

### 1.4 master 上已经开始的正确分离

当前 [产品/外部 Agent 集成合同](../../cockpit/contract/external-agent-integration.md)已要求：

- 默认 Resident adapter 是 empty/reported，不隐式装配 Hermes；
- `agent-reported` provider 不伪造 start/pause；
- 产品 Panel 不再导入原生 Assistant relay；
- Hermes 从默认 ReleaseCatalog 排除，只能显式作为独立 mock 使用。

这是正确方向，但 [README 当前三平面](../../README.md)仍把 AgentGateway 和 Omnigent 写成长期主路径，
且 Work 主链仍固定为 Kanboard → Prefect → Omnigent。下一阶段 ADR 应取代这一实现绑定，不应只继续加“可选”开关。

## 2. 商业化终局能力集合

### 2.1 Core：可信身份、控制与数据底座

Core 必须保留：

- Account、Tenant、Principal、Device/Program credential；
- Authorization、Project scope、Plan/activation、Audit；
- Agent registration、capability snapshot、connection、heartbeat、freshness；
- desired state、observed state、command/ack、lease/fencing；
- Message inbox、approval/HITL、notification receipt；
- 原生 Object DB、File/Blob Store、索引、备份、恢复、导出；
- 通用 OC MCP/HTTP，供任何 Agent 读取和更新同一业务 Application；
- Cockpit 控制室、健康诊断和安全生命周期。

Core 不拥有模型和 Agent 内环，但它必须回答：谁能做、谁正在做、做到哪、是否超时、是否等待人、结果在哪里、
下一步是否可推进。

### 2.2 Projects：长期方向与上下文

必须保留：

- Project、Project Type、Intent/Goal/Focus 和 Project Resource Tree；
- 文档、决策、材料、Task Context、版本/CAS、来源和晋级治理；
- Project Workspace 的逻辑引用与绑定回执；
- Source Reconciliation、Coverage、SyncBinding 和 exact receipt；
- Project 级访问、保留、归档和导出。

OpenViking 不是 Project 能力。Project Resource Tree 应回到 OC 自有 File/Blob Store；首期搜索使用路径、元数据和
全文索引即可。语义索引以后只能作为可重建的可选增强，不得成为启动前提、正文 authority 或强制模型配置。

### 2.3 Work：计划、执行控制与交付

必须保留：

- Task、Root Task、依赖 DAG、状态、优先级、Assignee/Profile；
- plan validate → preview → exact-digest commit；
- manual 与 automatic 两种执行深度；
- Attempt/Run、Task lease、idempotency、revision CAS、retry policy；
- pause/resume/stop、automation ↔ human control、HITL；
- SessionRef、Artifact、usage、findings、acceptance 和 delivery receipt；
- Runtime Center/Today 对状态、阻塞、恢复和下一步的投影。

Work DAG 是唯一业务 DAG。Automation Controller 只能推进 Task/Attempt，不能再造第二套面向用户的 workflow DAG。

### 2.4 Expert Teams：能力治理，不是工具代理

必须保留：

- Team、Role、Skill、Profile、assignment 与 Project Type 约束；
- Team draft、评测、审核、版本、来源、发布与回滚；
- Agent capability 与 Role/Profile 的匹配；
- 从 Session/Work 结果生成改进候选的治理闭环；
- Tool 使用指导，但不是 OC 代 Agent 连接工具。

当前 `McpBindingDescriptor` 应改为不带执行权的 `ToolGuide`/`CapabilityReference`。建议字段：

```text
name / purpose / when_to_use / agent_instruction
required_capabilities / expected_evidence / security_notes
optional discovery_ref
```

禁止字段：credential、token、secret、live endpoint、route、proxy session、OC callback、provider health worker。
Agent 读取指导后，用自己的 MCP/Connector 完成工作，并把证据和结果报回 OC。

### 2.5 跨组件的四类自动化 loop

瘦身后仍应明确保留四类外环，而不是只留下一个 cron 表：

| Loop | 输入 | OC 的确定性动作 | Agent 的动作 |
|---|---|---|---|
| Work loop | Task/DAG/Policy/Agent state | 推导 ready、开放 claim、lease、retry、HITL、完成/阻塞 | pull Task、执行、报告进度/结果 |
| Schedule loop | 时间/事件/Plan gate | 创建受治理 RunIntent 或 Reconciliation trigger | 在获领后执行 |
| Reconciliation loop | Source/Scope/Coverage | 计算差异、冻结计划、收集决定与 receipt | 读取授权源、形成候选/证据 |
| Team evolution loop | Work/Session evidence/eval policy | 建 draft、安排评测、应用已批准版本 | 生成/评测候选，不直接改 live Team |

这些 loop 是 Personal Pro/Enterprise 杠杆的基础，应属于 OC 产品能力；模型推理步骤仍由获领工作的 Agent 完成。

## 3. 目标架构：OC 拥有外环，Agent 主动连接

```text
┌──────────────────────────── External Agents ────────────────────────────┐
│ model / inner loop / workspace / MCP / connectors / terminal / secrets │
└───────────────┬───────────────────────────────────────▲─────────────────┘
                │ Agent 发起 OC MCP/HTTP/stream           │ desired state / work
                │ heartbeat / claim / event / artifact   │（由 Agent pull）
                ▼                                       │
┌────────────────────────────── OC Core ──────────────────────────────────┐
│ Identity/AuthZ/Plan/Audit                                               │
│ Projects/Resources/Reconciliation                                       │
│ Work/Task/DAG/Attempt/Acceptance                                        │
│ Expert Teams/Role/Skill/ToolGuide                                       │
│ Agent Registry + desired/observed state + Message/HITL                  │
│ Automation Controller: outbox + timer + lease + reconciler              │
│ SQLite/Object DB + File/Blob Store + derived full-text index             │
└─────────────────────────────────────────────────────────────────────────┘
```

最重要的网络不变式是：

> **Agent 可以调用 OC；OC Core 不需要调用模型、外部 MCP 或 Agent Provider。**

如果需要低延迟，Agent 可以建立由 Agent 发起的 long-poll/SSE/WebSocket 通道；这不改变 credential 和连接发起方。
OC 发布控制意图，Agent pull 并 ack，而不是 OC 保存各供应商 token 后主动调用。

### 3.1 最小 Agent Control Protocol

建议把目前散落在 Resident、Hands、Automation、Omnigent adapter 中的通用语义收敛为：

```text
AgentRegistration
- agent_id / principal_ref / instance_ref
- display_name / agent_kind / protocol_version
- status / last_seen_at / disabled_at

CapabilitySnapshot
- agent_id / revision / observed_at / expires_at
- hands_or_profiles / workspace_capabilities / tool_capability_names
- declaration_source / verification_state

RunIntent
- run_id / task_ref / attempt_no / idempotency_key
- required_profile / required_capabilities / project_scope
- desired_state / policy_revision / created_at

WorkLease
- run_id / agent_id / lease_id / fencing_token
- acquired_at / renew_before / expires_at / revision

RunObservation
- run_id / sequence / observed_state / progress
- session_ref? / usage? / pending_approval_ref? / artifact_refs[]
- observed_at / idempotency_key

ControlCommand
- run_id / desired_state: running|paused|stopped|retry_requested|human_control
- command_revision / reason / issued_by / issued_at

RunReceipt
- command_revision / applied_state / agent_sequence
- outcome / findings_ref / acceptance_ref / completed_at
```

状态必须分成两条线：

- `desired_state` 由 OC 控制面单写；
- `observed_state` 由当前持 lease 的 Agent 自陈；
- reconciler 对比二者并推进业务状态，不能让任一 Agent 直接改 DAG 结构；
- lease 超时只证明状态 stale/lost，不证明 Agent 已停止；重派必须使用 fencing token 和幂等执行 key；
- 所有 report 拒绝 token、cookie、provider secret 和原始 credential。

### 3.2 “控制 Agent”不等于“运行 Agent”

OC 的控制能力包括：

- 启用/禁用 Agent 接新工作；
- 按能力和作用域决定谁可 claim；
- 发布 pause/stop/retry/takeover desired state；
- 判定 heartbeat、lease、Run 和 SessionRef 是否新鲜；
- 持久化 progress、HITL、usage、artifact 和 outcome；
- 在 Agent 失联后阻塞、重派或升级给人。

OC 不保证通过 Provider API 强杀一个进程。Agent 必须 ack 控制命令；未 ack 时显示 `requested/stale/unknown`，
不能伪装“已停止”。这比把某个 Provider 的成功响应误当成通用 Agent 状态更诚实，也更适合分布式 Agent。

## 4. 组件与开源依赖裁决

### 4.1 产品塑形型依赖

| 组件/固定版本 | 当前职责与许可证证据 | 商业/架构风险 | 裁决 |
|---|---|---|---|
| Contexture MCP `27f20868` | OC Application/Role/Tool 编译与入站 MCP；[Apache-2.0](https://raw.githubusercontent.com/CarterShi01/contexture-mcp/27f20868fe74ed4ebe7807c2f5f65572301c8745/LICENSE) | 是 Core 的关键框架依赖，但与产品边界一致；需固定来源、NOTICE/SBOM 和退出接口 | 保留；只做入站 OC MCP，不承载外部 MCP 路由 |
| Kanboard `1.2.53` | Task/DAG/评论；[MIT](https://raw.githubusercontent.com/kanboard/kanboard/v1.2.53/LICENSE) | 单独容器、token、备份、无原生 CAS；业务权威外置 | 替换为 `SqlWorkStore`，迁移后删除 |
| Prefect `3.8.3` | Attempt、timer、retry、pause/resume；[Apache-2.0](https://raw.githubusercontent.com/PrefectHQ/prefect/3.8.3/LICENSE) | 独立 Server/Postgres、第二套运行状态和控制 API；能力关键、框架偏重 | 过渡保留；原生 Controller parity 后删除 |
| Omnigent `0.14.0/fc89a3ba` | Agent/Host/Harness/Session/Workbench；[Apache-2.0](https://raw.githubusercontent.com/omnigent-ai/omnigent/fc89a3ba3c4698a7d742343b443a7b2bdc01120a/LICENSE) | alpha、13 个本地 patch、独立 Postgres/鉴权/备份；执行体验最完整 | 从默认 Core 迁出；作为可选 adapter 观察，最后退役 |
| OpenViking `0.4.20` | Project Resource/Task Context authority 和语义检索；[AGPLv3](https://raw.githubusercontent.com/volcengine/OpenViking/v0.4.20/LICENSE) | 闭源发行高优先级合规风险；强制模型/embedding 配置；正文、索引、恢复耦合 | 第一优先级迁回 OC 原生存储并删除 |
| AgentGateway | Team 外部 MCP 路由；上游 main [Apache-2.0](https://raw.githubusercontent.com/agentgateway/agentgateway/main/LICENSE) | 与“Agent 自持 MCP”哲学冲突；增加 route/secret/health/runtime | Core 完整删除；不做替代代理 |
| SkillOpt pinned commit | Team Skill 优化；[MIT](https://raw.githubusercontent.com/microsoft/SkillOpt/db46cd9ae7ce12f1dbd73c945185816aa738751d/LICENSE) | 把模型型优化器编进 Core，增加 provider/cron/候选状态 | 删除直接依赖；由普通 Agent 领取 Team-eval Work |

许可证宽松不等于应该保留；许可证严格也不等于一定不能商用。这里的裁决主要由产品边界、运维面和专有发行目标
共同决定。OpenViking 的 AGPLv3 需要单独法律审查，不能把“独立容器/HTTP 调用”自动视为已经合规。

### 4.2 应退出 Core 的运行设施

| 当前设施 | 处置 | 原因 |
|---|---|---|
| Hermes Agent/WebUI/cron/information/notebook/team/n8n/RSSHub/LangBot | 删除产品依赖与默认分发；需要保留的历史数据只做导出/迁移 | 它是独立 Agent 产品，不是 OC Core |
| GitHub MCP、Playwright MCP、Lark MCP、Cointent 与生成 bindings | 删除 | Agent 自己连接；OC 仅保存 ToolGuide 与执行证据 |
| CLIProxy/model router | 删除默认 Core | 模型选择、账号和推理由 Agent 所有 |
| Happy remote access、DERP、Tailscale runtime glue、socat bridges | 从 Core 迁出或删除 | Agent 主动出站连接 OC 后，Core 不需要为执行机器建立专用覆盖网；产品 ingress 另算 |
| SilverBullet | 删除默认服务；Notebook/Markdown 能力合并进 Project Resource 或保留为纯外部编辑器 | 不是四个商业组件的必要 authority，当前 source/license 也未像 Omnigent 一样完整锁定 |
| Omnigent edge/OIDC/Workbench ingress | 仅随可选 Omnigent pack 提供 | 不应让基础 Cockpit 与另一个产品共享登录和运行面 |
| Prefect Postgres、Omnigent Postgres | 随对应框架退出默认 runtime | 基础 Personal 应只恢复 OC-owned data；可选 pack 自负恢复 |

### 4.3 应保留的通用开源库

React、TypeScript、Vite、PatternFly、TanStack Query、Cytoscape、Pydantic、Uvicorn、PyYAML、cryptography、
jsonschema 等是普通实现库，不决定 OC 产品权威，也不引入外部运行服务。它们不应因为“大瘦身”被机械删除；应通过
lock、SBOM、license notice、漏洞升级和 bundle 审计管理。

`pywebpush`、Markdown renderer、Playwright test 等是否保留应按真实调用决定：生产路径未使用则移出 production
dependency，测试工具继续留在 dev dependency。不要把“开源依赖数量少”本身当作目标；目标是减少权威、服务、
credential、恢复链和产品边界。

### 4.4 当前耦合规模快照

2026-11-05 对 `origin/master@1722e214` 的大小写不敏感文件扫描（排除 vendor/node_modules；`prod` 另排除
docs/tests/Markdown）得到：

| 关键词 | 全仓命中文件 | 非文档/非测试命中文件 |
|---|---:|---:|
| Hermes | 792 | 219 |
| Omnigent | 368 | 151 |
| Prefect | 194 | 60 |
| Kanboard | 193 | 73 |
| OpenViking | 154 | 69 |
| AgentGateway | 102 | 35 |
| Tailscale | 84 | 14 |
| Happy | 49 | 13 |
| SkillOpt | 44 | 20 |
| SilverBullet | 44 | 15 |
| CLIProxy | 37 | 13 |
| DERP | 30 | 12 |

这只是 blast-radius 信号，不是待删除文件数。真正工作量集中在 composition root、generated manifest、Cockpit、
Ops/Compose、备份恢复、发行和证据门禁；只删 provider 目录会留下大量假 API、Unavailable placeholder 和陈旧文案。

## 5. 业务能力与现有模块的去留

| 现有面 | 产品判断 | 目标动作 |
|---|---|---|
| `account`、`authorization`、`plan`、`audit` | Core 必须 | 保留，统一 tenant/scope/plan gate |
| `project`、`project_intent` | Projects 必须 | 保留；Resource 正文回迁原生 File/Blob Store |
| `work` | Work 必须 | 保留领域/API；Kanboard adapter 换 `SqlWorkStore` |
| `automation` | 外环必须 | 只保留业务 Controller，逐步删除 Prefect glue |
| `schedule` | Pro 自动化必须 | 保留 trigger/desired state，不直接调 Provider cron |
| `reconciliation` | 跨 Agent 上下文更新必须 | 保留 Scope/Coverage/receipt；读取工作由 Agent claim |
| `team` | Expert Teams 必须 | 保留治理；删除 external MCP binding、SkillOpt runtime、Hands identity 耦合 |
| `message`、`notifications` | HITL/待处理必须 | 保留 principal inbox 和 delivery receipt；不唤醒 Provider Session |
| `resident`、`hands`、Runtime Center | Agent 状态/控制能力必须，现有命名和 provider 绑定不必须 | 合并为 provider-neutral Agent Control owner；Omnigent 变 adapter |
| `information` | 外部信息处理能力有价值，但 Connector 不属 Core | 保留 Event/Source/Delivery 业务事实；采集/处理由 Agent 执行 |
| `notebook` | 独立商业组件不存在 | 能力并入 Project Resource/个人 capture；删除 SilverBullet authority |
| `assistant`、`speech` | 外部 Agent 内环能力 | 从产品 Core 和默认 Cockpit 删除 |
| `distribution` | “连接一个 Agent”首个价值闭环必须 | 保留通用 credential、OC MCP bridge、Claude/Codex 等宿主 adapter；删除 Hermes/Provider runtime payload |
| `operations`、architecture diagnostics | 安全自托管必须 | 保留 OC-owned health/backup/restore；删除已退出 provider 的 owner/probe/recovery |

`Resident` 与 `Hands` 不应简单整目录删除：先提炼通用 Agent 状态与控制合同，再删除 provider-specific application。
否则会误删商业产品需要的 Agent inventory、freshness、capability、run、control 和 Runtime Center。

## 6. 代码与部署瘦身边界

### 6.1 目标默认 runtime

```text
edge
panel
oc-app
```

基础 Personal 安装不再要求：

- `kanboard`、`openviking`、`prefect`、`prefect-postgres`；
- `omnigent-server`、`omnigent-postgres`、Workbench edge；
- AgentGateway 和任何 MCP provider；
- embedding/VLM/model provider key；
- Hermes、CLIProxy、Happy/DERP 执行网。

SQLite/Object DB 与 File/Blob Store 是 OC App 的自有数据面；Edge/Panel/OC App 可继续按安全隔离分三个服务。未来若
确有规模需求再替换物理数据库，不能让首发商业版为未来规模永久背五到十个容器。

### 6.2 预计删除或迁出的目录/表面

在迁移 gate 通过后，目标范围包括：

- `hermes/` 及所有 Hermes 专用 distribution、Cockpit mock、Ops、文案和测试；
- `substrate/tool_access/`、`oc_app/platform/connectors/agent_gateway/`、Team `external_mcp` 生成 bindings；
- `storage/providers/openviking/` 及 OpenViking bootstrap、recovery owner、配置 schema；
- `oc_app/modules/work/adapters/kanboard.py` 与 Kanboard recovery/deployment；
- `automation/prefect_*`、Prefect server/worker compose 和 Prefect control adapter；
- `oc_app/modules/assistant/`、`speech/` 与产品 `/api/assistant/**`；
- `oc_app/modules/notebook/providers/silverbullet/`；
- `substrate/inference/router/`、`hands/remote_access/`、`substrate/connectivity/derp/` 中只服务旧执行面的部分；
- SkillOpt package/provider/cron；
- `.gen`、Ops manifest、probe、secret refs、release catalog 和 Cockpit route 中对应生成项。

Omnigent 不应原地继续冒充 Core：若兼容期保留，建议迁到清晰的可选 execution integration，满足以下硬边界：

- Core package/import graph 不依赖 Omnigent；
- 默认 Compose、installer、backup/restore 和 health 不含 Omnigent；
- adapter 只能用 Agent Control public contract，不读 OC 私表；
- Omnigent 数据和凭据由可选 pack 自己负责；
- 没装 Omnigent 时所有 Project/Work/Team/Agent-reported 能力仍正常。

## 7. 迁移顺序：先归还能力，再删除框架

### Phase 0：产品裁决与冻结

1. 新建正式 ADR，定义“OC 是业务事实 + Agent 外环控制，Agent 拥有内环/MCP”的终局。
2. 明确取代或修订 ADR 0119、0126、0129、0141、0147 中固定 Kanboard/Prefect/Omnigent/OpenViking 的部分。
3. 冻结新增 Provider 绑定、MCP runtime、Hermes 专用功能和 OpenViking 数据写入扩张。
4. 生成完整 runtime SBOM、source/image/license/provenance inventory；每个固定镜像必须能追到 source revision 和许可。
5. 把 v3 的真实门禁转写成 provider-neutral parity test，先有红灯再迁移。

### Phase 1：把正文和 Work 真相迁回 OC

**OpenViking → Native Project Resource Store**

- 导出所有 Project Resource、Task Context、文档 policy、stable ref 与 revision；
- 对每个对象保存 byte digest、长度、scope、来源、mtime 和迁移 receipt；
- 原生 File/Blob Store 写入后做 count/digest/read-back 对账；
- 使用 SQLite FTS5 或等价全文索引作为可重建派生数据；
- 双读只用于有界验证，不形成永久 fallback；切写后冻结旧 provider，保留一次回滚窗口。

**Kanboard → `SqlWorkStore`**

- 迁 Task、status、metadata、assignee/profile、execution mode、dependency、comment、archive state；
- 新增原生 revision/CAS、idempotency key 和 Task lease，不复制 Kanboard 缺失的假 version；
- 保持现有 `WorkStore` public contract 和 Cockpit DTO；
- DAG、计划 digest、Task Context、acceptance 的 owner 仍是 Work/Project，不另建兼容域。

Phase 1 完成后先删除 OpenViking/Kanboard 默认服务和恢复 owner。此时不要同时删除 Prefect/Omnigent，以降低变量数。

### Phase 2：建立 provider-neutral Agent Control

1. 从 Resident reported ledger、Automation Attempt 和 Hands/Runtime Center 提取最小模型。
2. 实现 Agent registration、capability snapshot、heartbeat、claim/renew/release、control command/ack、run event/report。
3. 连接只允许 Agent 发起；先支持 HTTP/MCP pull，低延迟通道后补。
4. fake Agent A/B 完成跨 Agent claim、断线、lease 过期、fencing、重复 report、HITL 和接管测试。
5. Omnigent adapter 与一个普通 Claude/Codex adapter 都只调用同一 public contract，证明协议不等于某 Provider。

### Phase 3：用原生 Automation Controller 取代 Prefect

原生 Controller 只实现 OC 真正需要的窄集合：

- durable RunIntent/Attempt；
- transactional outbox；
- due timer/schedule；
- lease/fencing 与 max concurrency；
- retry/backoff/timeout；
- pause/resume/HITL/takeover/stop desired state；
- reconciler 与 operation receipt。

它不实现通用 workflow designer、任意 Python Flow、第二张 DAG、Worker plugin 市场或模型节点。Work DAG、Schedule、
Reconciliation 和 Team governance 已给出边界；Controller 只推进这些 owner 的命令。

迁移时停止创建新 Prefect run，drain 活跃 run，把历史 Attempt 以不可变审计快照导入 OC；终态对账后再删除 Prefect。

### Phase 4：Omnigent 迁出默认 Core

用 v3 证据逐项裁定：

- Agent/Host 注册 → AgentRegistration/CapabilitySnapshot；
- Session binding → RunObservation.session_ref；
- pending elicitation → Message/Approval；
- usage → bounded usage observation；
- start/pause/stop/takeover → desired/observed state；
- Host reconnect → heartbeat/lease/fencing；
- transcript/terminal/files/diff/Workbench → 保持 Provider-native，只在安装可选 pack 时展示 deep link。

通用 Agent 协议达到商业 journey 后，默认安装删除 Omnigent。可选 pack 是否继续销售或完全退役，由真实客户对
Workbench/managed Host 的使用决定，不能反过来绑架 Core。

### Phase 5：删除旧产品面和更新商业路线

- 删除 Hermes/AgentGateway/MCP providers/SkillOpt/Assistant/Speech/旧 Notebook provider；
- Team MCP Binding 迁成 ToolGuide；
- Information connector 迁成 Agent-owned work；
- Cockpit 删除 Provider 配置和 model setup，Runtime Center 改看 Agent desired/observed state；
- installer、backup、restore、doctor、release、SBOM 只管理 OC-owned runtime；
- 官网、Home、handbook、Plan catalog 和升级文案改用产品能力，不出现框架品牌。

## 8. 发布与验收门

### 8.1 商业完整性门

下列 journey 在新 Core 上必须重新通过：

1. Account/Instance 建立，创建 Project、Expert Team 和 Task；
2. 一个外部 Agent 通过通用 OC MCP 注册、报告能力并进入 ready；
3. manual 工作能读取 Project/Task Context、写消息、进度、结果和 Artifact；
4. automatic Task 在依赖完成后只被一个 Agent claim；
5. Agent 重复 claim/report 不制造第二个 Attempt 或二次完成；
6. Agent 离线、lease 超时、重连、旧 fencing token 回报均得到正确状态；
7. retry/timeout/pause/resume/stop、HITL、human takeover/return 全部可恢复；
8. findings 与 acceptance 不满足时 Task 不能被错误标记 done；
9. Schedule 能产生受 Plan gate 的 RunIntent，取消/过期不删用户数据；
10. Reconciliation 能从未覆盖范围生成 exact plan/receipt，重复运行不重复应用；
11. Team evolution 只形成 draft，经评测/批准后生效；
12. 重启、备份、恢复后 Task、Attempt、Message、Agent state、receipt 和 Artifact ref 一致。

### 8.2 极简边界门

- 默认 runtime 恰好只有 Edge、Panel、OC App 三个服务；
- Core 启动不要求模型、embedding、VLM、外部 MCP、Kanboard、Prefect、Omnigent 或 Hermes credential；
- 阻断 Core 主机出站网络后，除显式 official Home lease handshake 外，私有工作能力仍可用；
- Core import graph、镜像层和 SBOM 不含被删除 provider package；
- 无 Agent 时系统显示“没有可用执行者/等待连接”，不伪造 Provider 故障或自动执行；
- Agent stale 时只标 stale/unknown，OC 不暗中启动 Provider；
- ToolGuide schema 拒绝 secret、endpoint、route 和 executable binding；
- 所有 Agent report 拒绝 credential/cookie/token 字段；
- backup/restore 只需要 OC-owned data；可选 execution pack 有独立、明确的责任边界。

### 8.3 数据与回滚门

- OpenViking/Native、Kanboard/SqlWorkStore 逐对象 count/digest 对账；
- active Prefect/Omnigent Run 全部 drain、显式中止或纳入迁移清单，没有“看起来没在跑”的推断；
- 每次 authority cutover 都有只读旧源、迁移 receipt、回滚窗口和业务 probe；
- 不保留长期双写、fallback 或 alias；
- 删除任何历史 Provider 数据前，用户可导出且恢复演练通过。

## 9. 商业包装需要同步修正的地方

### 9.1 四个组件不变，但价值表达更清楚

建议继续保持 Core / Projects / Work / Expert Teams，不新增“Automation”或“Runtime”SKU：

- **Free**：一个 Instance、一个 Agent 基线、完整 Project → Work → Team → result context 闭环；
- **Personal Pro**：更多 Agent/Instance、持续 Schedule、自动 DAG 推进、重试/评测、历史深度和更高并发；
- **Enterprise**：多人和组织、RBAC/SSO/SCIM、策略、审批、审计、保留、fleet/HA/support。

付费卖的是外环深度、协调规模和治理，不是某个开源框架，也不是让用户为备份恢复付费。

### 9.2 应从商业文案撤销的实现承诺

- “Cockpit 与 Omnigent 一个感知登录”不再是 Core 合同；只有安装可选 pack 时才适用。
- 首次设置不再要求 model/embedding provider；Agent 自己管理模型和 MCP。
- “Machine → Host → Harness → Runner”不是普通用户心智；用户只看 Agent、能力、状态和工作结果。
- “OC 直接运行某 Provider Agent”改成“OC 管理工作与 Agent 状态，Agent 安全连接并执行”。
- Provider、license、control plane、route 继续属于实现/诊断语言，不进入首个价值旅程。

### 9.3 不能因瘦身缩水的承诺

- “Work”仍包含 execution、review、delivery，不是任务备忘录；
- “connect one agent”仍必须在首个闭环里真实可用；
- Pro 的 automation/scheduling/evaluation/orchestration 仍要有产品落点；
- Enterprise 的 approvals/policy/audit/scale 仍要通过同一数据模型实现；
- Project 和 Team 的长期沉淀、跨 Agent 状态与可追溯回执仍是 OC 的核心复利。

## 10. 主要风险与停止线

| 风险 | 控制方式 |
|---|---|
| 把 Prefect 换成另一个自研通用工作流平台 | 原生 Controller 只做 Task Attempt 外环；无第二 DAG、无 arbitrary flow DSL |
| 分布式执行无法真正 exactly-once | 采用 at-least-once delivery + idempotency + lease/fencing；对外只承诺业务结果不重复提交 |
| Agent pull 带来延迟 | baseline polling；由 Agent 发起的 long-poll/SSE/WebSocket 作为优化，不改变 authority |
| Agent 收到 stop 但已失联 | desired/observed 分离，显示 requested/stale；不把发出命令等同已停止 |
| 删除 Omnigent 后丢 Workbench/terminal/files | 先作为可选 pack 保留；只有确认客户不需要或已有替代才完全退役 |
| 删除 OpenViking 后检索退化 | 路径/元数据/全文先成为可靠 baseline；语义索引以后作为可选派生增强 |
| 历史 Provider 数据散落 | authority-by-authority export、digest、receipt、业务 probe；禁止一次性大删除 |
| 商业文案与真实能力再次漂移 | 每个 Plan capability 绑定 executable journey；release note 不再替代 capability manifest |

出现以下任一情况，应停止删除并回到设计：

- 新 Agent 协议无法表达 v3 已通过的 HITL、takeover、retry 或 Host reconnect；
- `SqlWorkStore` 迁移无法逐 Task/edge/comment 对账；
- Native Resource Store 无法从 OpenViking 导出恢复完整字节和权限；
- 原生 Controller 开始增长为通用 workflow framework；
- 可选 Omnigent 仍通过私有 import/DB/credential 反向侵入 Core；
- 三服务 runtime 只能靠禁用商业承诺中的自动化才能成立。

## 11. 推荐开工顺序

最安全、回报最高的顺序是：

1. **先立终局 ADR 和 parity gate**，确认 OC 是“业务事实 + 外环控制”而非纯存储；
2. **先迁 OpenViking 和 Kanboard**，把正文和 Work 权威收回，降低许可证、部署和恢复风险；
3. **抽 Agent Control Protocol**，让 Resident/Hands/Automation 的通用状态先有唯一 owner；
4. **用 provider-neutral fake Agent 复现 v3 自动化闭环**；
5. **再替 Prefect**，保持自动化能力不缩水；
6. **最后迁出 Omnigent**，把 Workbench/managed execution 变成真正可选能力；
7. **清除 Hermes、AgentGateway、MCP providers、SkillOpt、model router 和所有陈旧 UI/文档/发行资产**；
8. **发布三服务 Personal runtime**，以完整商业 journey 而不是“容器能启动”验收。

一句话裁决：

> **删掉的是旧 Agent/工具/Provider 平台，不是 OC 的 Agent 管控与自动化能力；收回的是业务权威，外放的是执行内环。**

## 12. 关键证据索引

- [ContextOctopus commercial packaging and private-instance activation](../briefs/contextoctopus-commercial-packaging-and-entitlements.md)
- [ContextOctopus commercial loop final local gate](../evidence/contextoctopus-commercial-loop-final-gate-2026-10-31.md)
- [One Creator v3.0.0](../releases/v3.0.0.md)
- [Omnigent Runtime Plane Gates](../evidence/omnigent-runtime-plane-gates.json)
- [Product / external Agent integration contract](../../cockpit/contract/external-agent-integration.md)
- [ADR 0008：内外双环与 OC 外环单写者](../adr/0008-nested-react-loops-inner-outer-boundary-and-control-plane-single-writer.md)
- [ADR 0119：ACP/Prefect/Kanboard 的历史选型](../adr/0119-runner-truth-execution-realign-acp-prefect-kanboard.md)
- [ADR 0126：Kanboard Task / Omnigent Hand / Prefect Attempt](../adr/0126-kanboard-task-omnigent-hand-prefect-attempt.md)
- [ADR 0142：principal Message 与 Session pull-only](../adr/0142-principal-message-domain-and-session-pull-only-processing.md)
- [ADR 0148：Source Reconciliation](../adr/0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md)
- [OpenViking Provider 历史调研](cockpit-knowledge-providers-2026-09-17.md)
