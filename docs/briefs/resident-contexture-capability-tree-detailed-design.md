---
doc: plan
title: "Resident 常驻 Agent 能力域与 Contexture 树详细设计"
status: implemented
owner: architect
summary: "以稳定的 resident/providers、resident/automations、resident/connections Contexture 树封装常驻 Agent 能力；Hermes 走现有 API 投影，无供应商 API 的宿主走 Agent Reported ledger。"
last_reconciled: "2026-10-27"
baseline: "2c111cd7"
---

# Resident 常驻 Agent 能力域与 Contexture 树详细设计

> **状态：后端设计与 Cockpit 投影已实施。** 本文给出并记录 Contexture 树、节点文案、Skill 程序、Tool
> 合同、Provider Adapter 边界和渐进迁移顺序；真实 Muse/Grok 环境接入仍属后续工作。
>
> 本次范围只包含用户可见的定时自动化与 Information 连接目录，以及支撑二者所必需的最小
> Resident Provider 描述。机器管理、普通 Code Agent、Hands、Omnigent、Prefect、Team external MCP、
> agentgateway、聊天和 Message 均不在本次改造范围内。

## 0. 最终裁定

OC Runtime Contexture Application 新增一个顶层 `resident` Role。它不是一个新的 Agent，也不管理
Session、云电脑或模型循环；它是 OC 面向所有 Agent 暴露的、关于常驻 Provider 能力的稳定业务入口。

```text
resident
├── manifest                                      Tool + Resource publication
├── providers                                     Role
│   ├── diagnose-provider                         Skill
│   ├── list                                      Tool · read
│   ├── get                                       Tool · read
│   └── report-observation                        Tool · write
├── automations                                   Role
│   ├── definitions                               Role
│   │   ├── author-automation                     Skill
│   │   ├── change-automation                     Skill
│   │   ├── list / get / validate                 Tool · read
│   │   └── create / update / pause / resume /
│   │       delete / report                       Tool · write
│   └── runs                                      Role
│       ├── recover-automation-run                 Skill
│       ├── list / get / get-output               Tool · read
│       └── start / report                         Tool · write
└── connections                                   Role
    ├── diagnose-connection                       Skill
    ├── list / get                                Tool · read
    └── report-observation                        Tool · write
```

第一阶段只发布上图中有真实现有实现支撑的节点。未来至少一个真实 Provider 支持连接管理后，稳定扩展
`connections`，而不是另建供应商分支：

```text
connections
├── connect-service                               Skill
├── change-connection                             Skill
├── requirements                                  Tool · read
├── validate                                      Tool · read
├── create / update                               Tool · write
├── begin-authorization                           Tool · write
├── enable / disable                              Tool · write
├── test-passive                                  Tool · read
├── send-test                                     Tool · write
├── disconnect / delete                           Tool · write
```

Provider/Definition/Run/Connection 的宿主上报已随 Agent Reported ledger 加入；主动 `refresh` 仍留到存在
可靠 pull probe 的 Provider 后再发布：

```text
providers
├── refresh                                       Tool · write
└── report-observation                            Tool · write

automations/runs
└── report                                        Tool · write

automations/definitions
└── report                                        Tool · write

connections
└── report-observation                            Tool · write
```

这四个 report Tool 构成宿主回写面：Provider 宿主完成一次任务或探测后，通过同一个 OC MCP 更新自己
负责的运行事实。它们更新的是节点下的动态内容，不是 Contexture 节点本身。

禁止为了“树看起来完整”提前发布永远返回 `unsupported` 的写 Tool。Contexture 图表达 OC 版本实际承诺的
程序能力；某个具体对象是否支持该动作，则由对象的 `supported_actions` 再收窄。

## 1. 为什么必须是树，但不是业务对象树

Contexture 的树表达**稳定责任和可执行能力**，不是数据库目录，也不是运行时实例清单。

因此：

- `resident/providers` 是一个固定 Role，不为 Hermes、Muse、Grok Bot 动态生成三个 Role；
- `resident/automations/definitions` 是固定 Role，不为每个定时任务生成 Role；
- `resident/connections` 是固定 Role，不为飞书、RSSHub、Gmail 或浏览器生成 Role；
- Provider、Automation、Connection、Run 都是 Tool 返回或接收 `ref` 的业务对象；
- 扫描只能更新 `manifest` 和业务对象状态，不能在运行中改变 Contexture `children/skills/tools`；
- Contexture Application 编译后的图保持不可变，才能维持稳定 ref、渐进披露、Surface Selection 和
  Host 缓存语义。

这是本设计最重要的结构约束。运行能力是动态数据，操作能力是静态 Tool。

## 2. 术语与边界

| 概念 | 本文定义 | 不拥有 |
|---|---|---|
| Resident Provider | 能持续等待定时或外部事件并代用户工作的常驻 Agent 产品或本地运行体 | OC Project/Task/Team 真相 |
| Provider Binding | OC 与一个 Resident Provider 实例之间的声明式接线 | Provider 内部 Session、VM、Cookie、原始凭据 |
| Capability Offer | Provider 声明并由运行证据确认的一项能力，如 schedule、event、browser | OC 授权，也不等于当前可用 |
| Automation Definition | 用户希望无人值守执行的意图、触发器、上下文和输出策略 | 具体模型 Session 与物理调度时钟 |
| Automation Run | Provider 对一个 Definition 的一次执行观测 | OC Task Attempt；两者不得混用 |
| Resident Connection | 常驻 Provider 可使用的外部渠道、数据源或应用连接 | Machine、程序凭据、Team Tool 路由 |
| Observation | 某一时刻对 Provider/Connection 的健康和能力证据 | 声明、授权和配置 |

相邻领域的硬边界：

- `infrastructure/machines`：稳定 Machine 身份、平台、信任边界和恢复声明；不进入 `resident`。
- `hands`：普通 Code Agent 的 Host/Harness/Session 与远程控制；不进入 `resident`。
- 顶层 `automation/` Python package：Prefect/Hands/Task Attempt 自动执行；不进入本次迁移。
- `team/**/external_mcp` 与 agentgateway：Team Tool 的统一执行入口；只允许在 manifest 中作为外部依赖
  被引用，不归 `resident/connections` 接管。
- `information`：外部信息 Event 的接收、富化、甄别和投递状态机；继续独立。只有连接目录被投影。
- `message`：需要当前用户注意的持久 Inbox；不等于 Provider 消息或 Automation output。
- `assistant`：当前 Resident Hermes 对话兼容面；本次不移动。

## 3. Authority 模型

一个 Provider 相关事实必须明确属于下列四层之一：

```text
Declaration     OC 管理员声明接了谁、允许哪些范围
Offer           Adapter 声明这个 Provider 类型理论上能做什么
Observation     Pull probe 或受信宿主报告此刻实际可用什么
Business object Automation / Connection 的用户定义与运行投影
```

规则如下：

1. 宿主 Agent 可以经 MCP 上报自己的 Observation，但不能借此改写 Declaration、权限或凭据。
2. `supported_actions` 是 Provider 能力，不是授权。Application Service 仍按 Principal 做权限判断。
3. `ready` 必须同时有声明、Offer 和未过期的 Observation；只有声明时状态是 `declared`。
4. Provider 不可达不代表对象不存在。列表必须返回最后已知对象并标记 freshness，不得返回空列表冒充事实。
5. 任何原始 token、cookie、OAuth code、VM credential、浏览器 profile 均不得进入 Tool 输出、Automation
   instruction 或 Connection config。只接受 OC Secret Store 中的 opaque `secret_ref`。
6. 写入返回 receipt；Agent 收到 receipt 后重新读取对象，不能把“Tool 调用成功”推断成 Provider 已收敛。

### 3.1 同一个 MCP 上的两类写入

常驻宿主完成工作后有两类完全不同的写入，二者都走现有 OC MCP，但必须进入各自 owner Module：

```text
业务结果写入
  Project / Work / Team / Document / Information / Message 的既有 Tool
  例：更新 Task、追加项目文档、写入 Information Event 处理结果

Resident 运行事实写入
  resident/providers/report-observation
  resident/automations/definitions/report
  resident/automations/runs/report
  resident/connections/report-observation
  例：Provider 当前可用、一次 Run 已完成、一个 Connector 授权已失效
```

`resident` 不能提供一个万能 `update-tree(path, value)`。每种写入必须是 typed Tool，并由对应 Module
执行授权、状态转换、幂等和审计。这样宿主可以持续刷新 OC 看到的信息，同时不会把 Resident 变成第二套
Project/Task/Information API。

宿主回写的闭环是：

```text
Provider-native trigger / external event
  → 宿主读取 Automation 与 context_refs
  → 宿主通过既有 OC MCP 读取当前业务事实
  → 宿主执行工作
  → 宿主通过 owner Tool 写业务结果
  → 宿主通过 resident/*/report 写运行证据
  → 其他 Agent 从同一棵树读取最新 manifest、Run 和 Connection 状态
```

Report 只传输有业务意义的有界事实和引用，不传 token stream、浏览器帧、完整 transcript 或任意文件。
这些高频/大体积事实继续留在 Provider；OC 只保存摘要、状态、时间、evidence digest、result refs 和
必要的 output descriptors。

“任何 Agent 都能查询或改写”在产品上的准确含义是：所有 Agent 使用同一棵 Contexture 树和同一套业务
Tool，而不是所有身份天然有写权限。建议权限闭集：

| 权限 | 能力 |
|---|---|
| `resident.read` | manifest、Provider、Automation、Run、Connection 查询 |
| `resident.automation.manage` | Automation Definition 与 Run 写动作 |
| `resident.connection.manage` | Connection 配置、授权和生命周期动作 |
| `resident.provider.observe` | 只向绑定到当前机器身份的 Provider 写 Observation |
| `resident.provider.manage` | 创建或变更 Provider Binding；不在第一阶段暴露 |

第一阶段可继续映射现有 `schedule.manage` 和 Information read 权限，避免一次性权限迁移；新权限在真实
Muse/Grok Bot 接入时再切换，兼容期不得双重放宽。

## 4. Ref、Schema 与状态闭集

### 4.1 Ref

第一阶段不新增本地 Automation Definition 存储，故使用 Provider-scoped ref：

```text
resident-provider://hermes
resident-automation://hermes/<encoded-job-id>
resident-run://hermes/<encoded-job-id>/<encoded-run-id>
resident-connection://hermes/<encoded-connection-id>
```

所有 ref 对调用方都是 opaque string。调用方不得拆解 ref、提取外部 ID 或自行替换 Provider。

该方案明确不承诺跨 Provider rebind 后 ref 不变。真实 Muse 接入若需要“同一个 Automation 换执行者但
链接不变”，必须先增加 OC-owned Definition ID 和 Runtime Binding 表，再引入：

```text
automation://<oc-id> -> binding(provider_ref, external_ref)
```

这项迁移不能在没有真实第二 Provider 时用双写提前模拟。

### 4.2 Provider 状态

```text
declared | probing | ready | degraded | unavailable | stale
```

- `declared`：有 Binding，无有效运行证据；
- `probing`：正在刷新，仅用于短期操作回执；
- `ready`：关键 probe 成功且证据未过期；
- `degraded`：Provider 可达，但部分 Offer/Connection 不可用；
- `unavailable`：明确探测失败；
- `stale`：曾有成功证据但超过 freshness TTL，不能继续声称 ready。

### 4.3 Automation 状态

Definition：`enabled | paused | degraded | unavailable`。

Run：`queued | running | succeeded | failed | cancelled | unknown`。

Trigger 第一版只支持：

```json
{"type":"schedule","expression":"0 9 * * 1-5","timezone":"Asia/Shanghai"}
```

未来扩展 `event` 和 `manual` 时只扩展 Trigger tagged union，不增加 `event-automations` 顶层 Role。

### 4.4 Connection 状态

```text
declared | authorization-required | connected | degraded | unavailable | disabled | stale
```

`connected` 必须有运行证据；静态 YAML 文件存在只能得到 `declared`。

### 4.5 Provider Offer

Offer 使用稳定、供应商无关的 capability key：

```text
automation.schedule
automation.event
automation.background
connection.inbound
connection.outbound
connection.application
computer.browser
computer.desktop
software.control
interaction.chat
```

浏览器、桌面和软件控制第一阶段只作为 Offer 出现在 manifest。它们不因此成为 OC Tool，也不绕过
agentgateway；只有未来 OC 确实承担相应业务定义时，才讨论新增 Role。

## 5. 根节点与 Manifest

### 5.1 `resident` Role

推荐代码中的精确文案：

```python
class ResidentRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident",
            description=(
                "Manage unattended work and external service connections supplied by "
                "persistent Agent providers; not Code Agent Sessions, Machines, or Team tools."
            ),
            instructions=(
                "Use providers to inspect which persistent Agent runtimes are bound and what "
                "they can currently offer. Use automations for unattended definitions and their "
                "runs. Use connections for external channels, data sources, and applications "
                "reachable through those providers. Treat every returned ref as opaque. Provider "
                "unavailability never proves that its objects do not exist. Read the target and "
                "its supported_actions before a write, never send raw credentials, and re-read "
                "owner truth after every write receipt. Machine identity belongs to infrastructure, "
                "Code Agent Sessions belong to hands, and Team tool routing belongs to agentgateway."
            ),
            children=[ProvidersRole(), AutomationsRole(), ConnectionsRole()],
            tools=[GetResidentManifest()],
        )
```

这段 instructions 只承担路由与跨分支不变量，不重复每个 Tool 的参数，也不写 Hermes/Muse 的细节。

### 5.2 `resident/manifest` Tool

```python
class GetResidentManifest(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="manifest",
            description="Read the sanitized Resident provider, offer, automation, and connection summary.",
            read_only=True,
        )

    async def invoke(self) -> dict:
        return await services(self).resident_api.manifest()
```

返回合同：

```json
{
  "schema": "oc.resident-manifest/1",
  "observed_at": "2026-10-27T10:00:00+08:00",
  "freshness": {"state": "fresh", "ttl_seconds": 60},
  "providers": [
    {
      "ref": "resident-provider://hermes",
      "kind": "hermes",
      "state": "ready",
      "offers": ["automation.schedule", "connection.inbound"],
      "evidence_at": "2026-10-27T09:59:45+08:00"
    }
  ],
  "counts": {"automations": 8, "connections": 5},
  "sources": [
    {"name": "schedule", "ok": true},
    {"name": "information-connections", "ok": true}
  ]
}
```

Manifest 只放摘要，不放 Automation instruction、Connection 配置、外部错误正文或凭据。

同时发布一个 Host-readable Resource：

```python
class ResidentManifestResource(Resource):
    def __init__(self) -> None:
        super().__init__(
            opens="resident/manifest",
            uri="resident://manifest",
            mime_type="application/json",
            description="Current sanitized Resident capability manifest.",
        )
```

Resource 是 `resident/manifest` 的第二地址，不是第二份实现，也不绕过认证。普通 Agent 仍通过 Contexture
渐进披露进入；需要稳定 URI 的宿主可以读取 `resident://manifest`。

## 6. Providers 分支

### 6.1 Role

```python
class ProvidersRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="providers",
            description=(
                "Inspect persistent Agent provider bindings, capability offers, and observed readiness."
            ),
            instructions=(
                "A Provider is the persistent runtime that executes Resident work; it is not an "
                "OC Machine or a Hands Session. List before selecting, then get the chosen Provider "
                "for evidence, freshness, offers, and supported actions. Distinguish declared, ready, "
                "degraded, unavailable, and stale. Never infer readiness from a configured URL or "
                "installed file, and never expose provider credentials or private runtime metadata."
            ),
            skills=[DiagnoseProvider()],
            tools=[ListProviders(), GetProvider()],
        )
```

### 6.2 Skill

```python
class DiagnoseProvider(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="diagnose-provider",
            description="Determine whether a persistent Agent provider can perform a requested job.",
            instructions=(
                "1. List providers and preserve partial-source warnings. "
                "2. Get the exact provider_ref; do not choose by display name alone. "
                "3. Compare the requested capability with offers and required evidence. "
                "4. Treat stale evidence as unknown, not ready, and distinguish provider outage "
                "from an unsupported capability. 5. Report the evidence and the narrowest safe "
                "next action; do not change an Automation or Connection while diagnosing."
            ),
            uses=("resident/providers/list", "resident/providers/get"),
        )
```

### 6.3 Tools

| Ref | 类型 | 输入 | 输出与约束 |
|---|---|---|---|
| `resident/providers/list` | read | `state=""`, `offer=""` | Provider 摘要；一个来源失败时保留其他来源并返回 warnings |
| `resident/providers/get` | read | `provider_ref` | Declaration、offers、observation、freshness、supported_actions；无 secret |

Tool 文案：

```python
class ListProviders(Tool):
    def __init__(self) -> None:
        super().__init__(name="list",
            description="List bound persistent Agent providers without private configuration.",
            read_only=True)

    async def invoke(self, state: str = "", offer: str = "") -> dict:
        return await services(self).resident_api.list_providers(state=state, offer=offer)


class GetProvider(Tool):
    def __init__(self) -> None:
        super().__init__(name="get",
            description="Read one provider's declaration, offers, observation evidence, and freshness.",
            read_only=True)

    async def invoke(self, provider_ref: str) -> dict:
        return await services(self).resident_api.get_provider(provider_ref)
```

能力扫描阶段允许增加但第一阶段不发布：

- `refresh(provider_ref, idempotency_key)`：触发 adapter pull probe 并保存新 Observation，属于写 Tool；
- `report-observation(provider_ref, generation, observed_at, offers, health, evidence_digest)`：受信宿主 push，
  只能写当前 Principal 被绑定的 provider_ref，不能携带 secret，也不能修改 Declaration。

`report-observation` 不是“Agent 随便声称自己会什么”。Application 必须校验 Principal binding、generation
单调递增、时间窗口、Offer allowlist 和 payload 大小，并把状态最多提升到 adapter policy 允许的级别。

精确 Tool 文案：

```python
description = "Report bounded health and capability evidence for the Provider bound to this principal."
```

## 7. Automations 分支

### 7.1 `resident/automations`

```python
class AutomationsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="automations",
            description="Manage unattended work definitions and inspect their provider executions.",
            instructions=(
                "Open definitions to inspect or change what should run, its trigger, context, and "
                "output policy. Open runs to start or diagnose a concrete execution. A Definition "
                "is not a Run, and a Resident Run is not a Work Task Attempt. Provider outage must "
                "not be repaired by silently changing user intent or deleting the Definition."
            ),
            children=[AutomationDefinitionsRole(), AutomationRunsRole()],
        )
```

Definitions 和 Runs 是两个稳定对象，因此值得形成子 Role；这不是为了按读写技术分组。

### 7.2 Definitions Role

```python
class AutomationDefinitionsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="definitions",
            description="Read and change unattended work intent, triggers, context, and output policy.",
            instructions=(
                "List without instruction bodies, then get the exact automation_ref before a change. "
                "Validate the complete proposed Definition against the selected Provider before create "
                "or update. Preserve context_refs as OC refs instead of copying mutable OC data into "
                "the instruction. Check supported_actions and freshness, use the current revision when "
                "provided, obtain clear confirmation for delete or material schedule/output changes, "
                "and re-read after every receipt."
            ),
            skills=[AuthorAutomation(), ChangeAutomation()],
            tools=[
                ListAutomations(), GetAutomation(), ValidateAutomation(),
                CreateAutomation(), UpdateAutomation(), PauseAutomation(),
                ResumeAutomation(), DeleteAutomation(),
            ],
        )
```

#### Skills

```python
class AuthorAutomation(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="author-automation",
            description="Turn an unattended-work request into a valid provider-bound Definition.",
            instructions=(
                "1. Inspect candidate Providers and select only one with fresh evidence for every "
                "required capability. 2. Write a self-contained instruction, but keep changing OC "
                "facts as context_refs. 3. Make trigger timezone, output policy, and failure attention "
                "explicit. 4. Validate the complete proposal. 5. Show the material behavior and obtain "
                "confirmation before create. 6. Create once with an idempotency key and re-read the "
                "returned automation_ref. Never test authoring by creating a disposable live schedule."
            ),
            uses=(
                "resident/providers/list", "resident/providers/get",
                "resident/automations/definitions/validate",
                "resident/automations/definitions/create",
                "resident/automations/definitions/get",
            ),
        )


class ChangeAutomation(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="change-automation",
            description="Safely change, pause, resume, or delete an existing Automation Definition.",
            instructions=(
                "1. Get the exact Definition and current revision. 2. Preserve fields the user did not "
                "ask to change and validate the complete resulting Definition. 3. Explain changes to "
                "trigger, instruction, context, output, Provider, or enabled state. 4. Obtain clear "
                "confirmation for delete or material behavioral changes. 5. Send one idempotent write "
                "with the expected revision. 6. Re-read the Definition and report convergence; a receipt "
                "alone is not convergence."
            ),
            uses=(
                "resident/automations/definitions/get",
                "resident/automations/definitions/validate",
                "resident/automations/definitions/update",
                "resident/automations/definitions/pause",
                "resident/automations/definitions/resume",
                "resident/automations/definitions/delete",
            ),
        )
```

#### Tool 合同

| Ref | 类型 | 关键输入 | 核心语义 |
|---|---|---|---|
| `definitions/list` | read | `state`, `provider_ref`, `limit`, `cursor` | 不返回 instruction 正文；返回 partial source warnings |
| `definitions/get` | read | `automation_ref` | 返回完整 Definition、binding、revision、supported_actions |
| `definitions/validate` | read | 完整 proposal，或 `automation_ref + patch` | 纯验证和归一化；不得创建 Provider job |
| `definitions/create` | write | `name`, `instruction`, `trigger`, `context_refs`, `output_policy`, `provider_ref`, `idempotency_key` | 创建并返回 receipt/ref |
| `definitions/update` | write | `automation_ref`, `patch`, `expected_revision`, `idempotency_key` | CAS 更新；不得接受 external job id |
| `definitions/pause` | write | ref、revision、reason、idempotency key | 暂停未来触发，不中止已运行 Run |
| `definitions/resume` | write | ref、revision、idempotency key | 恢复前验证 Provider 和 trigger |
| `definitions/delete` | write | ref、revision、idempotency key | 删除 Definition；历史 Run 保留并明确 retention |
| `definitions/report` | write | provider/ref、generation、完整快照、evidence digest、idempotency key | 仅绑定的 Agent Reported 宿主追加快照；禁止改写 API Managed Definition |

`definitions/report` 的精确文案是
`Report one bounded Automation Definition snapshot owned by this Provider principal.`。它用于没有供应商
API 的宿主“记账”，不是从 OC 反向控制供应商。相同 generation + digest 幂等；相同 generation + 不同
digest 冲突；宿主 Principal 必须预先绑定到 provider_ref。

`trigger`、`output_policy` 和 `patch` 应使用 typed DTO；不要在 Tool 签名中暴露 Hermes 的 `deliver`、
`skills`、`model` 等物理字段。Hermes Adapter 负责翻译。

第一阶段映射：

| Resident Tool | 现有 Schedule API |
|---|---|
| list | `list_schedules()` |
| get | `get_schedule(job_id)` |
| validate | 新增纯转换/校验，不调用 Provider write |
| create | `create_schedule(...)` |
| update | `update_schedule(job_id, updates)` |
| pause/resume/delete | 同名现有用例 |

### 7.3 Runs Role

```python
class AutomationRunsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runs",
            description="Start and diagnose concrete executions of Resident Automation Definitions.",
            instructions=(
                "Start only an existing Definition named by automation_ref. List bounded Run metadata "
                "before reading an output body. Diagnose from the Definition, Provider evidence, and Run "
                "record together; never infer business completion from provider success alone. A retry is "
                "a new Run, not a mutation of history. Re-read after start and preserve unknown when the "
                "Provider cannot prove a terminal state."
            ),
            skills=[RecoverAutomationRun()],
            tools=[ListAutomationRuns(), GetAutomationRun(), GetAutomationRunOutput(), StartAutomationRun()],
        )
```

```python
class RecoverAutomationRun(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="recover-automation-run",
            description="Diagnose a failed, missing, stale, or blocked Automation Run.",
            instructions=(
                "1. Get the Definition and Provider evidence. 2. List Runs and select the exact run_ref. "
                "3. Read bounded output only when metadata is insufficient. 4. Classify definition error, "
                "provider outage, connection failure, authorization need, or unknown; do not rewrite intent "
                "to hide an outage. 5. If the Definition remains valid and the user approves, start one new "
                "Run with an idempotency key. 6. Re-read the new Run and report what remains unproven."
            ),
            uses=(
                "resident/automations/definitions/get", "resident/providers/get",
                "resident/automations/runs/list", "resident/automations/runs/get",
                "resident/automations/runs/get-output", "resident/automations/runs/start",
            ),
        )
```

| Ref | 类型 | 输入 | 语义 |
|---|---|---|---|
| `runs/list` | read | `automation_ref`, `limit`, `cursor`, `state` | 有界运行元数据，不自动读取输出 |
| `runs/get` | read | `run_ref` | 一次运行的时间、状态、usage、error summary、output descriptors |
| `runs/get-output` | read | `run_ref`, `output_ref`, `byte_budget` | 有界读取；禁止任意文件路径 |
| `runs/start` | write | `automation_ref`, `idempotency_key`, `reason` | 等价于现有 run-now；返回新 run/receipt |

宿主回写阶段增加：

| Ref | 类型 | 输入 | 语义 |
|---|---|---|---|
| `runs/report` | write | `automation_ref`, `run_ref`, `sequence`, `state`, `occurred_at`, `summary`, `result_refs`, `evidence_digest`, `usage` | 只允许绑定宿主按单调 sequence 推进 Run；不得修改 Definition |

精确 Tool 文案：

```python
description = "Report one bounded state transition for an Automation Run owned by this Provider principal."
```

Run 状态转换由 Resident domain 校验：同一 `(provider_ref, run_ref, sequence)` 幂等；旧 sequence 拒绝；
terminal state 不可倒退；`result_refs` 必须是调用者已获授权、且由既有 owner Module 认可的 OC ref。

第一阶段不发布 `cancel`：当前 Hermes Schedule 合同没有按 Run 中止的可靠能力。真实 Provider 至少有一个
可验证实现后再加入固定 `runs/cancel` Tool。

## 8. Connections 分支

### 8.1 第一阶段 Role

```python
class ConnectionsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="connections",
            description=(
                "Inspect external channels, data sources, and applications reachable through Resident providers."
            ),
            instructions=(
                "A Resident Connection is a provider-facing external integration, not an OC Machine, "
                "program credential, or Team tool route. List first, then get the exact connection_ref. "
                "Distinguish declaration from live evidence and preserve stale or unavailable state. "
                "Never expose raw credentials, never treat a configured file as proof of connectivity, "
                "and never infer that an Information event was processed merely because its ingress is connected."
            ),
            skills=[DiagnoseConnection()],
            tools=[ListConnections(), GetConnection()],
        )
```

```python
class DiagnoseConnection(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="diagnose-connection",
            description="Determine whether a Resident external connection is usable and why it is not.",
            instructions=(
                "1. List Connections while preserving source warnings. 2. Get the exact connection_ref "
                "and its Provider. 3. Compare declaration, authorization state, last passive evidence, "
                "freshness, and supported_actions. 4. Separate provider outage, expired authorization, "
                "connector failure, and downstream Information processing failure. 5. Report evidence "
                "and the narrowest next action; do not send a test message or change configuration while diagnosing."
            ),
            uses=(
                "resident/connections/list", "resident/connections/get",
                "resident/providers/get",
            ),
        )
```

| Ref | 类型 | 输入 | 输出 |
|---|---|---|---|
| `resident/connections/list` | read | `provider_ref`, `kind`, `direction`, `state`, `limit`, `cursor` | 摘要、freshness、warnings；无 config/secret |
| `resident/connections/get` | read | `connection_ref` | 声明、Provider、能力、evidence、supported_actions；敏感字段只返回 `configured: true` |

第一阶段 Hermes 映射只读取现有
`InformationApplication.connections()` 与 `InformationConnectionCatalog`。现有 `capabilities` 行转换为
Provider Offer；现有 `connections` 行转换为 Resident Connection。Information Event、Outbox 和 Officer
状态机均不经过 Resident API。

宿主回写阶段增加 `connections/report-observation`：

```python
description = "Report bounded health and authorization evidence for a Connection owned by this Provider principal."
```

它接收 `connection_ref`、`generation`、`observed_at`、`state`、`evidence_digest` 和有界 detail code。
它不能修改 Connection 配置，也不能把外部消息正文伪装成健康证据；消息正文仍进入 Information ingestion。

### 8.2 未来 Connection 生命周期扩展

至少一个真实 Muse/Grok Bot adapter 能完成相应动作后，再加入下列节点和文案：

| Tool | read_only | 语义 |
|---|---:|---|
| `requirements` | true | 返回某 Provider/connection kind 所需非敏感字段、OAuth/用户交互要求和支持动作 |
| `validate` | true | 验证 proposal；不保存、不发起 OAuth |
| `create` | false | 创建 OC Connection projection，并请求 Provider provision |
| `update` | false | CAS 更新非敏感配置和 secret refs |
| `begin-authorization` | false | 创建一次短时授权流程；只返回 interaction ref/URL，不接收 OAuth code |
| `enable` / `disable` | false | 改变使用状态；不删除授权材料 |
| `test-passive` | true | 读取 Provider health/evidence，不向外部系统发送内容 |
| `send-test` | false | 明确向测试目标产生外部副作用，必须单独审批 |
| `disconnect` | false | 撤销 Provider 使用权并保留 OC 历史投影 |
| `delete` | false | 删除 OC Definition；是否撤销外部授权必须在 receipt 中明确 |

禁止把 `test` 设计成一个同时可能只读、也可能发送消息的模糊 Tool。Contexture 的 read-only door 必须
在声明时固定，所以 passive check 与 external side effect 必须分成两个 Tool。

未来 Skills：

```python
class ConnectService(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="connect-service",
            description="Create and authorize one external service connection through a Resident provider.",
            instructions=(
                "Inspect Provider and requirements, collect only non-secret configuration and secret_refs, "
                "validate before create, explain every external permission, let the user complete Provider-"
                "controlled authorization, then re-read and use passive evidence. Never ask the user to paste "
                "OAuth codes, cookies, passwords, or browser profiles into OC."
            ),
            uses=(
                "resident/providers/get", "resident/connections/requirements",
                "resident/connections/validate", "resident/connections/create",
                "resident/connections/begin-authorization", "resident/connections/get",
                "resident/connections/test-passive",
            ),
        )


class ChangeConnection(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="change-connection",
            description="Safely update, disable, disconnect, or delete a Resident external connection.",
            instructions=(
                "Get the exact Connection and current revision, inspect supported_actions, preserve fields "
                "outside the request, and validate the resulting configuration. Explain effects on inbound "
                "events, outbound delivery, retained history, and external authorization. Obtain clear "
                "confirmation for disconnect or delete, write with CAS and idempotency, then re-read evidence."
            ),
            uses=(
                "resident/connections/get", "resident/connections/validate",
                "resident/connections/update", "resident/connections/enable",
                "resident/connections/disable", "resident/connections/disconnect",
                "resident/connections/delete",
            ),
        )
```

## 9. 第一阶段节点文案总表

Contexture 不从类名或 docstring 推导公开文案。下表是第一阶段每一个实际发布节点的完整
`description` ledger；实现不得自行缩写。Role/Skill 的 `instructions` 以 §5—§8 的代码块为唯一来源。
Tool 没有 `instructions` 字段，它的行为边界由 `description`、typed `invoke()` 和 Module API 共同确定。

| Ref | Kind | 精确 `description` |
|---|---|---|
| `resident` | Role | `Manage unattended work and external service connections supplied by persistent Agent providers; not Code Agent Sessions, Machines, or Team tools.` |
| `resident/manifest` | Tool | `Read the sanitized Resident provider, offer, automation, and connection summary.` |
| `resident/providers` | Role | `Inspect persistent Agent provider bindings, capability offers, and observed readiness.` |
| `resident/providers/diagnose-provider` | Skill | `Determine whether a persistent Agent provider can perform a requested job.` |
| `resident/providers/list` | Tool | `List bound persistent Agent providers without private configuration.` |
| `resident/providers/get` | Tool | `Read one provider's declaration, offers, observation evidence, and freshness.` |
| `resident/automations` | Role | `Manage unattended work definitions and inspect their provider executions.` |
| `resident/automations/definitions` | Role | `Read and change unattended work intent, triggers, context, and output policy.` |
| `resident/automations/definitions/author-automation` | Skill | `Turn an unattended-work request into a valid provider-bound Definition.` |
| `resident/automations/definitions/change-automation` | Skill | `Safely change, pause, resume, or delete an existing Automation Definition.` |
| `resident/automations/definitions/list` | Tool | `List visible Automation Definitions without instruction bodies.` |
| `resident/automations/definitions/get` | Tool | `Read one Automation Definition, provider binding, revision, and supported actions.` |
| `resident/automations/definitions/validate` | Tool | `Validate and normalize a complete Automation Definition proposal without writing.` |
| `resident/automations/definitions/create` | Tool | `Create one validated unattended Automation Definition through a selected Provider.` |
| `resident/automations/definitions/update` | Tool | `Apply a revision-guarded patch to one Automation Definition.` |
| `resident/automations/definitions/pause` | Tool | `Pause future triggers for one Automation Definition without stopping an active Run.` |
| `resident/automations/definitions/resume` | Tool | `Resume future triggers for one paused Automation Definition after validation.` |
| `resident/automations/definitions/delete` | Tool | `Delete one Automation Definition while retaining provider-supported Run history.` |
| `resident/automations/runs` | Role | `Start and diagnose concrete executions of Resident Automation Definitions.` |
| `resident/automations/runs/recover-automation-run` | Skill | `Diagnose a failed, missing, stale, or blocked Automation Run.` |
| `resident/automations/runs/list` | Tool | `List bounded Run metadata for one Automation Definition without output bodies.` |
| `resident/automations/runs/get` | Tool | `Read one Automation Run state, evidence, usage, and output descriptors.` |
| `resident/automations/runs/get-output` | Tool | `Read one bounded Automation Run output selected by opaque output_ref.` |
| `resident/automations/runs/start` | Tool | `Start one new Run of an existing enabled Automation Definition.` |
| `resident/connections` | Role | `Inspect external channels, data sources, and applications reachable through Resident providers.` |
| `resident/connections/diagnose-connection` | Skill | `Determine whether a Resident external connection is usable and why it is not.` |
| `resident/connections/list` | Tool | `List sanitized Resident external connections without private configuration.` |
| `resident/connections/get` | Tool | `Read one Connection's declaration, provider, evidence, freshness, and supported actions.` |

宿主回写阶段追加四个固定 Tool 节点：

| Ref | Kind | 精确 `description` |
|---|---|---|
| `resident/providers/report-observation` | Tool | `Report bounded health and capability evidence for the Provider bound to this principal.` |
| `resident/automations/definitions/report` | Tool | `Report one bounded Automation Definition snapshot owned by this Provider principal.` |
| `resident/automations/runs/report` | Tool | `Report one bounded state transition for an Automation Run owned by this Provider principal.` |
| `resident/connections/report-observation` | Tool | `Report bounded health and authorization evidence for a Connection owned by this Provider principal.` |

第一阶段 Tool 的建议签名是：

```python
# definitions
list(state: str = "", provider_ref: str = "", limit: int = 100,
     cursor: str | None = None) -> dict
get(automation_ref: str) -> dict
validate(proposal: dict | None = None, automation_ref: str = "",
         patch: dict | None = None) -> dict
create(name: str, instruction: str, trigger: dict, context_refs: list[str],
       output_policy: dict, provider_ref: str, idempotency_key: str) -> dict
update(automation_ref: str, patch: dict, expected_revision: str,
       idempotency_key: str) -> dict
pause(automation_ref: str, expected_revision: str, idempotency_key: str,
      reason: str = "") -> dict
resume(automation_ref: str, expected_revision: str,
       idempotency_key: str) -> dict
delete(automation_ref: str, expected_revision: str,
       idempotency_key: str) -> dict

# runs
list(automation_ref: str, state: str = "", limit: int = 50,
     cursor: str | None = None) -> dict
get(run_ref: str) -> dict
get_output(run_ref: str, output_ref: str, byte_budget: int = 262_144) -> dict
start(automation_ref: str, idempotency_key: str, reason: str = "") -> dict

# connections
list(provider_ref: str = "", kind: str = "", direction: str = "",
     state: str = "", limit: int = 100, cursor: str | None = None) -> dict
get(connection_ref: str) -> dict
```

Python 中同一 Role 下可以有名为 `list`、`get` 的 Tool；它们的 canonical ref 由父路径消歧。不要为了
避免 Python 类名重复而把公开 Tool 名改成 `list-automations`、`list-connections`；类名可分别使用
`ListAutomations`、`ListConnections`，公开 `name` 保持简短。

### 9.1 `domain.yaml` 声明草案

```yaml
schema_version: 1
domain: resident
title: Resident
summary: Provider-neutral projection of persistent Agent automations and external connections.
truth:
  kind: aggregate-facade
  owner: resident
  sources:
    - api://schedule
    - api://information.connections
invariants:
  - Contexture nodes are static; runtime discovery changes data, never the graph.
  - Every dynamic object is addressed by an opaque canonical ref.
  - Provider unavailability never proves object absence.
  - Raw credentials and provider-private runtime metadata never cross the facade.
  - Machine, Hands, Team Tool, Information Event, and Message authorities remain separate.
compatibility:
  roots: [schedule, information]
  policy: additive-until-real-second-provider-cutover
validate:
  - uv run contexture check
  - uv run python -m oc_app.tests.check_resident_domain
```

## 10. Module 与 Adapter 结构

目标目录：

```text
oc_app/modules/resident/
├── __init__.py
├── api/
│   ├── __init__.py
│   └── facade.py                 # ResidentAPI Protocol；公开 DTO 由版本化 dict schema 表达
├── application/
│   ├── __init__.py
│   ├── service.py                # 聚合、授权、ref 路由、partial failure
│   └── ports.py                  # ProviderCatalog/AutomationBackend/ConnectionBackend
├── domain/
│   ├── __init__.py
│   ├── model.py                  # state/action/normalization pure rules
│   └── refs.py                   # opaque canonical ref codec
└── adapters/
    ├── __init__.py
    ├── hermes.py                 # 只翻译现有 ScheduleAPI 与 InformationAPI
    ├── reported.py               # 无供应商 API 的 ledger-backed read adapter
    └── reports.py                # bounded append-only report repository

oc_app/capabilities/resident/
├── __init__.py
├── domain.yaml
├── role.py
├── providers.py
├── automations.py
└── connections.py
```

Hermes 兼容投影本身没有第二份 repository；Agent Reported 阶段新增的表只保存 Provider/Definition/Run/
Connection 的有界宿主事实和幂等回执。`ResidentApplication` 仍不成为第二个 Schedule/Information authority：
API Managed 写入继续落到原 owner，业务结果也继续由 Project/Work/Information 等原 owner Tool 写入。

### 10.1 窄 Port，而不是一个巨型 Adapter

```python
class ResidentProviderCatalog(Protocol):
    async def list_providers(self) -> list[dict]: ...
    async def get_provider(self, provider_ref: str) -> dict: ...


class ResidentAutomationBackend(Protocol):
    provider_ref: str
    async def list_definitions(self, query: dict) -> dict: ...
    async def get_definition(self, external_ref: str) -> dict: ...
    async def validate_definition(self, proposal: dict) -> dict: ...
    async def create_definition(self, command: dict) -> dict: ...
    async def update_definition(self, external_ref: str, command: dict) -> dict: ...
    async def pause_definition(self, external_ref: str, command: dict) -> dict: ...
    async def resume_definition(self, external_ref: str, command: dict) -> dict: ...
    async def delete_definition(self, external_ref: str, command: dict) -> dict: ...
    async def list_runs(self, external_ref: str, query: dict) -> dict: ...
    async def get_run(self, run_external_ref: str) -> dict: ...
    async def get_output(self, run_external_ref: str, output_ref: str, byte_budget: int) -> dict: ...
    async def start_run(self, external_ref: str, command: dict) -> dict: ...


class ResidentConnectionBackend(Protocol):
    provider_ref: str
    async def list_connections(self, query: dict) -> dict: ...
    async def get_connection(self, external_ref: str) -> dict: ...
```

未来 Connection lifecycle 方法只加到 `ResidentConnectionBackend`；不会迫使只提供 Automation 的
Provider 实现空方法。Provider Registry 以 optional narrow ports 注册：

```python
registry.register(
    descriptor=HermesDescriptor(...),
    automations=HermesScheduleProjection(schedule_api),
    connections=HermesInformationConnectionProjection(information_api),
)
```

Adapter 只负责：

1. canonical ref 与 external ref 转换；
2. Provider 字段与 Resident DTO 转换；
3. 调用现有 Module API；
4. 把不支持、不可达和 partial failure 归一为稳定错误码。

Adapter 不负责授权、审计、跨 Provider 选择、业务补偿、凭据存储或 Contexture 声明。

## 11. Contexture 与 HTTP 的关系

`oc_app/capabilities/resident/**` 是 Agent 入站 Adapter，只调用 `ResidentAPI`。Cockpit 不能调用这些 Tool；
它经显式 HTTP allowlist 调用同一个 `ResidentAPI`。两者也不能互相代理。

第一阶段保留：

- 现有顶层 `schedule` Contexture root；
- 现有 Cron HTTP/Panel 接口；
- `/v1/information/connections`；
- 现有 Cockpit query keys 与 URL。

新 `resident` Contexture Tool 与旧入口并行调用同一个 Schedule/Information Application。Cockpit 改读
Resident HTTP projection 后，再按实际消费者逐步退休旧入口。不能在同一批中删除兼容入口。

### 11.1 Surface Selection

需要只向常驻 Agent 暴露这一域时，可由可信 Host 配置选择完整子树：

```text
Contexture-Select: resident
```

只允许查看连接的集成也可以收窄为：

```text
Contexture-Select: resident/connections
```

Surface Selection 只是能力面衰减，不是授权。即使选择了 `resident`，写 Tool 仍必须在 Module Application
按当前 Principal 校验权限。

## 12. 典型 Agent 路径

### 12.1 查询系统具备什么常驻能力

```text
contexture_discover
→ open resident
→ invoke_read_only resident/manifest
→ 如需证据：open resident/providers
→ invoke_read_only resident/providers/get(provider_ref)
```

Agent 不读取版本说明书、不扫描仓库，也不根据品牌名称猜能力。

### 12.2 创建定时自动化

```text
open resident
→ open resident/automations
→ open resident/automations/definitions
→ open resident/automations/definitions/author-automation
→ providers/list + providers/get
→ definitions/validate
→ 向用户展示物质行为并确认
→ definitions/create
→ definitions/get
```

### 12.3 诊断一次失败运行

```text
open resident/automations/runs
→ open recover-automation-run
→ definitions/get
→ providers/get
→ runs/list + runs/get
→ 必要时 get-output(byte_budget)
→ 分类并说明证据
→ 用户批准后 runs/start
→ runs/get
```

### 12.4 宿主上报能力观测（未来）

```text
受信 Program Principal
→ Contexture-Select: resident/providers
→ providers/report-observation
→ Application 校验 principal↔provider binding 与 generation
→ 写 Observation snapshot
→ 其他 Agent 从 manifest/get 读取
```

宿主只能上报“我此刻观察到什么”，不能上报“请授予我什么权限”或“把这个 Provider 设为默认”。

### 12.5 宿主执行后更新 OC

```text
宿主收到 Provider-native Automation
→ definitions/get(automation_ref)
→ 按 context_refs 打开 Project/Work/Document 等既有 Role
→ 使用既有业务 Tool 完成明确业务更新
→ runs/report(state=succeeded, result_refs=[...], sequence=N)
→ runs/get(run_ref) 验证回写
```

若工作没有形成合法业务结果，宿主报告 `failed` 或 `unknown`，不能为了把 Run 标绿而直接伪造业务对象。
若业务 Tool 成功而 Run report 暂时失败，重放同一个 sequence 和幂等键；不能重复执行业务动作。

## 13. 错误与回执合同

所有 Resident API 使用稳定错误码，Provider 私有异常不穿透：

```text
resident-not-found
resident-forbidden
resident-invalid-ref
resident-provider-unavailable
resident-provider-stale
resident-action-unsupported
resident-revision-conflict
resident-authorization-required
resident-partial-source
resident-invalid-proposal
resident-secret-ref-required
```

列表的部分来源失败不是整体 503：

```json
{
  "ok": true,
  "items": [],
  "sources": [
    {"provider_ref": "resident-provider://hermes", "ok": false,
     "error": {"code": "resident-provider-unavailable"}}
  ],
  "partial": true
}
```

写回执至少包含：

```json
{
  "ok": true,
  "receipt": {
    "id": "receipt_...",
    "action": "automation.create",
    "state": "accepted",
    "idempotency_key": "...",
    "provider_ref": "resident-provider://hermes",
    "external_convergence": "confirmed"
  },
  "automation_ref": "resident-automation://hermes/..."
}
```

`accepted`、`pending`、`confirmed` 必须分开；不能把 Provider 已接收请求写成已收敛。

## 14. 渐进迁移

### M0：结构与合同门禁

- 建本文；不改运行代码。
- 固定 `resident` ref、节点名称、精确 description/instructions、DTO 和错误码。
- 记录现有 Schedule 与 Information Connections 输出基线。

### M1：只读骨架

- 新建 `modules/resident`、`capabilities/resident`。
- 加入 `resident/manifest`、`providers/list|get`、`connections/list|get`。
- Hermes adapter 只组合现有 `ScheduleAPI` 与 `InformationAPI`。
- Contexture app roots 增加 `ResidentRole`；旧 `ScheduleRole`、`InformationRole` 不动。

### M2：Automation 兼容写面

- 加入 definitions/runs Role、Skills 和 Tools。
- 所有写动作继续进入现有 `ScheduleApplication`，保留 ownership、authorization、audit 和物理 Provider。
- Resident adapter 不直接 import `hermes.api.schedule_client`。
- 用当前详情 digest 提供 best-effort revision；无法安全 CAS 时明确返回能力限制，不伪造保证。

### M3：Cockpit 微调

- “自动化”位置不变，改读 Resident projection；把硬编码 `Cron Hermes` 改为 Provider badge。
- System 下 Information Connections 位置不变，改读 Resident Connection projection。
- 机器与 Agent、程序访问、外部工具页面完全不动。

### M4：真实第二 Provider

- 先写 Muse 或 Grok Bot adapter contract test，再接真实 API/Connector。
- 只有真实能力存在时才加入 Connection lifecycle Tool。
- 如果出现跨 Provider rebind 需求，再引入 OC-owned Definition 与 Runtime Binding；不得在 adapter 内双写。

### M5：能力扫描与 Agent Reported ledger

- 增加 Provider Observation store、pull refresh、受信 push report、TTL 与 generation。
- 增加 Definition snapshot、Run transition 与 Connection observation 的受信宿主 report Tool。
- 宿主继续通过既有领域 Tool 写业务结果；Resident report 只保存运行证据与 result refs。
- manifest 读取缓存快照；扫描在启动、配置变化、周期任务和人工刷新时发生。
- 扫描永远不解析设计说明书，也不动态修改 Contexture 图。

## 15. 验收与防回归

### 15.1 Contexture 图

必须保存并评审：

```bash
.venv/bin/python ops/source_manager.py prepare --id contexture
CONTEXTURE_SRC="$(.venv/bin/python ops/source_manager.py path --id contexture)"
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture check
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture list
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident --json
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident/providers --json
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident/automations --json
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident/automations/definitions --json
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident/automations/runs --json
PYTHONPATH="$CONTEXTURE_SRC:$PWD" .venv/bin/contexture inspect resident/connections --json
```

断言：

- discover 只增加一个顶层 `resident` card；
- 根节点不会提前泄露所有 Skill instructions 或 Tool schema；
- Tool ref 唯一，Skill `uses` 全部可解析；
- 只读 Tool 只能经 `contexture_invoke_read_only`；写 Tool 只能经 `contexture_invoke`；
- `resident://manifest` 与 `resident/manifest` 返回同一业务内容；
- `Contexture-Select: resident/connections` 看不到 automations/providers 的执行能力；
- 选择器不替代权限。

### 15.2 兼容性

- 旧 `schedule` MCP list/get/create/update/delete/pause/resume/run-now 行为不变；
- 旧 Cron HTTP、Cockpit Automation、Information Events 和 delivery 测试继续通过；
- 同一个 Hermes Job 经旧 Schedule 与新 Resident projection 读到同一业务事实；
- 新路径写入后，旧路径立即可见；不存在第二存储或异步复制。

### 15.3 第二 Provider 证明

在接真实 Muse 前，用测试 adapter 同时注册 Hermes 与 Fake Provider，验证：

- list 聚合且 refs 不冲突；
- 一个 Provider 故障不会抹掉另一个 Provider；
- ref 路由不会把写请求发错 adapter；
- unsupported action 在 Application 边界拒绝；
- stale observation 不会被投影为 ready；
- Provider 返回的 raw secret/private metadata 被 adapter 丢弃；
- 并发 Tool 调用不在 Tool instance 上保存 per-call state。

### 15.4 安全写入

- 无 `resident.*.manage` 权限的 Agent 可以查询但不能写；
- 宿主 Program Principal 只能 report 自己绑定的 Observation；
- Run/Connection report 只接受绑定 Provider 的对象、单调 generation/sequence 和有界证据；
- Resident report 不能代替 Project/Work/Information 等 owner Tool 写业务结果；
- delete/disconnect/material schedule changes 有明确确认路径；
- update 使用 expected revision，冲突时不覆盖；
- idempotency key 重放返回同一 receipt；
- external ref、文件名和 output ref 都不能变成任意路径读取；
- 日志、审计和 Tool 返回中没有 token、cookie、OAuth code 或浏览器 profile。

## 16. 明确不做

- 不把 Hermes/Muse/Grok Bot 建成动态 Contexture Role。
- 不把每个 Automation、Run、Connection 建成节点。
- 不让扫描结果修改 Contexture graph。
- 不把 `resident` 变成聊天入口或 Agent loop。
- 不把 Code Agent Session、Machine、Omnigent Host/Harness 放入本树。
- 不把 agentgateway 的 Team Tool catalog 复制成 Resident Connection。
- 不把 Information Event pipeline 搬入 Resident。
- 不把 Provider 成功等同于 OC Task 或业务目标完成。
- 不在第一阶段增加本地 Definition 数据库、Connection secret store 或跨 Provider reconciliation。
- 不发布没有真实实现支撑的 CRUD Tool。

## 17. 一句话实现准则

> Contexture 树声明 OC 稳定承诺的责任与操作；Provider Adapter 把 Hermes、Muse、Grok Bot 的现实能力
> 翻译成这棵树；运行时扫描只更新树下的事实，不改变树本身。
