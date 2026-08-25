# OC App 多入口、单一业务内核架构设计

> 状态：implemented
> 日期：2026-08-25
> 适用范围：`oc_app`、`cockpit/panel` 与其架构门禁

## 1. 架构决策

OC App 采用“模块化单体 + Ports and Adapters（六边形）+ Contexture Agent
Adapter”的组合架构。它不是 MVC：MVC 主要组织一个 UI 请求的 Controller、Model、View；OC App
同时服务 Agent、人类 Cockpit 和 Runner，且包含持久化、本地工具、外部 Server、后台任务和跨模块用例，
因此边界应围绕业务模块和依赖方向，而不是围绕页面技术拆分。

唯一业务契约是：

```text
modules/<domain>/api
```

三个入站面是并列 Adapter：

- `capabilities/`：Agent 面，负责 Contexture 渐进式披露、Role/Resource/Tool 与 MCP schema；
- `http_api/`：人类/通用 HTTP 面，负责路由、认证翻译、JSON/query、HTTP error；
- `machine_api/`：Runner 等机器协议，负责机器身份、幂等键、lease/claim 协议；
- 三者只调用 Module API，不相互调用，也不直接访问 Application、Domain、Repository 或外部系统。

`hosts/` 是运行容器，`bootstrap/` 是组合根。前者负责“运行”，后者负责“构造”，两者不能重新承载
业务用例。

## 2. 最终目录

```text
oc_app/
├── bootstrap/
│   ├── application.py       # Contexture app/Role/Resource 声明
│   ├── services.py          # Module Application + outbound Adapter 对象图
│   ├── service.py           # service Host 对象图工厂，不监听端口
│   ├── authentication.py    # Auth/verifier 组合
│   ├── operations.py        # CLI/Worker 对象图工厂，不解析 argv、不执行进程
│   └── declarations.py      # 声明源组合
├── capabilities/
│   ├── account/             # 每个细分领域独立，不做 portfolio/work 等大组
│   ├── activity/
│   ├── architecture/
│   ├── audit/
│   ├── conversation/
│   ├── execution/
│   ├── goal/
│   ├── infra/
│   ├── memory/
│   ├── notebook/
│   ├── project/
│   ├── project_intent/
│   ├── schedule/
│   ├── team/
│   ├── work_plan/
│   ├── workitem/
│   └── workspace/
├── http_api/
│   ├── application.py       # 人侧 HTTP 子应用组合及内部 dispatcher
│   ├── routes.py            # 闭集 route -> channel.operation 合同
│   ├── routing.py           # 直接 Module API 调用、请求/响应翻译
│   ├── query.py             # 只读 controller 公共机制
│   ├── project.py           # 各领域显式 HTTP query adapter
│   ├── goal.py
│   ├── workitem.py
│   ├── work_plan.py
│   ├── execution.py
│   ├── team.py
│   ├── account.py           # 特殊 HTTP 合同仍属于 HTTP API
│   ├── agent_run.py
│   └── distribution.py
├── machine_api/
│   ├── runner.py            # Runner route -> Module API
│   └── idempotency.py       # 机器请求幂等 ledger
├── hosts/
│   ├── service/
│   │   ├── main.py          # env/uvicorn/process entrypoint
│   │   ├── application.py   # 生命周期、安全、http/machine/mcp mount
│   │   ├── mcp.py           # compiled Contexture MCP wire surface
│   │   └── health.py
│   ├── cli/                 # argv/stdin/stdout/exit code
│   └── workers/             # cron、OTel、后台触发器入口
├── modules/
│   └── <domain>/
│       ├── api/             # 唯一公开业务 Facade、DTO、Event 合同
│       ├── application/     # 用例、授权、事务、编排、outbound port
│       ├── domain/          # 纯模型、值对象、状态机、业务规则
│       └── adapters/        # Repository、本地工具、外部 Server 实现
├── platform/                # HTTP/identity/persistence/observability 等技术机制
├── kernel/                  # 极少量跨模块稳定值类型
└── tests/                   # domain、application、adapter、contract、journey
```

`oc_app/read_models` 已删除。当前 Cockpit 没有独立 projection store、事件 checkpoint 或独立一致性模型，
原目录只是实时跨模块页面组装，命名会虚构一个不存在的 CQRS 层。

## 3. 完整调用图

```mermaid
flowchart TB
    AG[Host Agent] -->|MCP| HS[hosts/service]
    HU[人类 Cockpit] -->|HTTP| HS
    RN[Runner] -->|machine HTTP| HS

    HS --> MCP[Contexture MCP runtime]
    HS --> HTTP[http_api]
    HS --> MACH[machine_api]

    MCP --> CAP[capabilities/细分领域]
    CAP --> API[modules/domain/api]
    HTTP --> API
    MACH --> API

    API --> APP[application]
    APP --> DOM[domain]
    APP --> PORT[application outbound ports]
    PORT --> ADP[adapters]
    ADP --> STORE[(Storage/DB)]
    ADP --> LOCAL[本地逻辑/工具/进程]
    ADP --> EXT[外部 Server/API]

    BOOT[bootstrap] -.构造.-> HS
    BOOT -.构造.-> MCP
    BOOT -.构造.-> HTTP
    BOOT -.构造.-> MACH
    BOOT -.构造.-> APP
    BOOT -.注入.-> ADP
```

依赖只能向内：

```text
capabilities ─┐
http_api ─────┼─> modules/*/api -> application -> domain
machine_api ──┘                         |
                                      v
                               outbound ports <- adapters

hosts -> protocol applications（不 import 业务 module）
bootstrap -> concrete types（仅做声明、构造和 wiring）
platform -X-> modules/capabilities/http_api/machine_api/hosts
```

## 4. 两类请求示例

Agent 查询 WorkItem：

```text
Agent
 -> /mcp
 -> Contexture disclosure
 -> capabilities/workitem/ListWorkItems
 -> WorkItemAPI.list_workitems
 -> WorkItemApplication（可见性规则）
 -> WorkItemRepository
```

Cockpit 查询同一 WorkItem：

```text
Browser -> cockpit/panel
 -> GET /v1/workitems
 -> http_api/workitem.py
 -> WorkItemAPI.list_workitems
 -> WorkItemApplication（同一可见性规则）
 -> WorkItemRepository
```

Cockpit 不调用 Capability。Capability 也不调用 HTTP。两面共享的是业务 API、授权、事务和事实，不是协议。

Runner claim：

```text
Runner -> POST /v1/runner/claims + runner credential + idempotency-key
 -> hosts/service mount
 -> machine_api/runner（机器身份、项目范围、重放栅栏）
 -> ExecutionAPI.next_work
 -> ExecutionApplication
```

## 5. 各层职责

### Module API

面向所有入站 Adapter 的稳定业务语言。只暴露 consumer-neutral 的命令、查询、DTO 和事件；不得出现
HTTP Request、MCP Tool、Panel ViewModel、SQL row 或具体 Provider 类型。

### Application

拥有用例流程、调用者授权、事务/幂等语义和跨端口编排。比如 WorkItem 的 `list/get` 在这里执行
`founder OR (allowed project AND same owner)`，所以 MCP 和 HTTP 不可能得到两套授权结果。

### Domain

拥有不依赖框架和 I/O 的实体、值对象、状态机、不变量与策略。Domain 不知道 Contexture、ASGI、Storage、
Kanboard、Hermes 或 Cockpit。

### Adapters

实现 Application 定义的 outbound port：Repository、Storage、本地文件/进程、Kanboard、Hermes、Prefect、
外部 API。Adapter 可以依赖技术 SDK，但不能成为其他入站面的公共业务接口。

### HTTP API

拥有 HTTP contract 和翻译，不拥有业务规则。`routes.py` 的 44 条合同直接声明
`channel.operation`；Desk 的 UTF-8/base64 是 HTTP/传输投影，仍留在这里。

### Hosts

`service` 只做 ASGI lifespan、DNS rebinding/transport security、health 和三个协议 mount；`cli/workers`
只做进程交互和调度入口。Host 不构造业务对象图，也不查询 Repository。

### Bootstrap

唯一知道具体实现的地方。`build_service_host()` 编译一次 Contexture app，构造 HTTP/Machine/MCP
surface 并注入同一个 Channels；函数返回对象，不调用 uvicorn。operations factories 返回装配好的
Application/callable，不解析 argv、stdin 或控制 exit code。

## 6. Cockpit Snapshot

Cockpit 是页面接收者，因此页面快照位于 `cockpit/panel/src/snapshot`：

```text
assemble.ts  并行调用公开 Module HTTP query，记录 source status/fetched_at，fail-soft
boards.ts    Card columns、events、pending、decision queue 页面投影
team.ts      roster/resources/drafts -> Team portal 页面投影
```

它调用：`/v1/projects`、`areas`、`goals`、`focus`、`workitems`、`work-plan/*`、`execution/*`、
`team/*`。单个 board 源失败只标记 `sources.boards.ok=false`，其余源继续返回。Panel cache 继续按 principal
分桶。

只有未来出现独立 projection store、事件 consumer、checkpoint、重建流程和明确最终一致性 SLA 时，才新增
真正的 read-model 模块；那时它应是有事实所有权的业务模块，而不是顶层万能 join 层。

## 7. Team 与 Infra 的特殊处理

Team 的 Profile/Hand/Skill 来自 Contexture 声明，但“来源特殊”不改变分层：

- `modules/team/domain` 定义 Team 可理解的 roster/resource/squad/draft 业务模型；
- `modules/team/application` 定义治理、授权和查询；
- `modules/team/adapters/ContextureProfileCatalog` 把 Contexture descriptor 翻译成 Team API 类型；
- `capabilities/team` 只负责向 Agent 披露与调用 TeamAPI。

因此 Contexture 是 Team 的一个输入 Adapter/声明源，不进入 Team Domain。

Infra 内部建模很细时，保持一个 Infra 业务边界，在模块内继续按语义子包拆分，而不是把所有模型堆进
`domain.py`，也不把每个小类型升级为 OC App 一级模块：

```text
modules/infra/
├── api/
├── application/
│   ├── queries.py
│   ├── reconciliation.py
│   └── ports.py
├── domain/
│   ├── topology.py
│   ├── runtime.py
│   ├── placement.py
│   ├── health.py
│   └── policies.py
└── adapters/
    ├── declarations/
    ├── local_runtime/
    └── external/
```

只有某个子域拥有独立生命周期、事实权威、事务边界和大量独立消费者时，才从 Infra 拆成一级模块。

## 8. 门禁与完成标准

自动门禁验证：

- Capability 只能 import 同名 Module 的 `api`；
- HTTP/Machine 只能 import Module `api`；
- Host 不得 import 任何业务 Module；
- Module 间只能 import 对方 `api`；Domain 不得 import Contexture/外层；
- Platform 不得反向依赖业务/入站/Host；
- HTTP/Runner route 必须解析到实际 Module API operation；
- `read_models` 是禁止重新出现的 legacy 一级目录；
- Capability Tool ledger 与 Contexture compiled output 保持一致。

本次落地结果：

- 人侧 44 条路由从 `RestSurface -> Tool` 改为 `http_api -> Module API`；
- Runner 从 Contexture runtime ref 改为直接 Module API；
- `hosts/service` 收缩为运行容器；
- service、CLI、Worker 对象图进入 Bootstrap factories；
- Cockpit snapshot 和 fail-soft 投影进入 Panel；
- Python `read_models`、`/v1/snapshot` 与旧 card-detail handler 删除；
- Project portfolio 和 Team usage 不再依赖 Cockpit DTO；
- WorkItem 读取授权由 Application 统一执行并覆盖 founder/member/cross-owner 测试。
