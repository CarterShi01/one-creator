# OC Team 外部工具、AgentGateway 与 Channel —— 详细目标设计

> **状态：已实施（2026-09-20），保留为决策与设计推导。** 最终系统事实已校准到
> `docs/design/` 和源码；实施收据与唯一外部阻塞见
> [`oc-team-external-tools-agentgateway-channel-execution-plan.md`](oc-team-external-tools-agentgateway-channel-execution-plan.md)。
>
> **配套执行文档：** [`oc-team-external-tools-agentgateway-channel-execution-plan.md`](oc-team-external-tools-agentgateway-channel-execution-plan.md)

---

## 1. 一句话设计

OC 对外只暴露自己的 Contexture MCP；Team 用原生 Role 组织业务责任，用 typed Tool 表达可执行能力，
用 `McpBinding` 声明 Tool 背后的外部 MCP；所有由 OC 集中托管的外部 MCP 经一个
`AgentGatewayChannel` 进入 agentgateway。进程内 Application Service 直接调用，不经过 Channel，
也不经过 agentgateway。

```text
Hand / OC Client
    │ 只配置一个 OC MCP
    ▼
OC App / Contexture Runtime
    ├─ Team Role → typed Tool → AgentGatewayChannel → agentgateway → external MCP
    └─ OC Tool   → ApplicationServices → Module Application → Repository / Adapter
```

这套设计把五件事分开：

1. Team 回答“系统有什么业务能力、由谁负责”；
2. Tool 回答“Agent 可以执行什么确定性操作”；
3. `McpBinding` 回答“这些 Tool 由哪个外部 MCP 实现”；
4. Channel 回答“OC 如何持有并管理一条外部调用通道”；
5. agentgateway 回答“外部 MCP 流量如何路由、鉴权、治理和观测”。

---

## 2. 背景与当前问题

### 2.1 外部 MCP 的数量会持续增加

OC 已有 Context7、GitHub、Playwright 等远程 MCP，接下来要加入：

- cointent：让人类与 Agent 围绕代码当前行为、目标设计和实施上下文保持对齐；
- a-browser：操作持久登录的远端 Windows 浏览器；
- a-win：通过 Windows UI Automation 和系统能力操作原生应用；
- a-cu：在结构化接口不可用时用视觉 Computer Use 兜底。

如果每个 Hand 都直接维护所有 MCP，连接数量、凭据分发、版本、路由和故障处理会随
`Hand × MCP` 成倍增长。Hand 也会拿到与当前工作无关的完整工具目录，绕开 Team 的职责索引。

### 2.2 当前代码已经有 gateway 方向，但链路尚未闭合

当前实现包含以下半成品或过渡形态：

- `oc_app/platform/connectors/gateway.py` 在配置 URL 后仍返回 `UnreachableGateway`；
- `oc_app/bootstrap/services.py` 把 gateway 和全部内部 Application Service 放在同一个
  `ApplicationServices(Channels)` 对象上；
- Context7、GitHub、Playwright 通过手写 Tool wrapper 调用 `self.channels.gateway`；
- a-browser、a-win、a-cu 被明确排除在 gateway 路由之外，并散落在多个 Codex Profile 的
  `connectors` 元数据中；
- `TeamApplication.list_resources()` 把 connector 投影成 `ResourceDescriptor(kind="mcp")`；
- gateway 配置生成器依赖 Profile wrapper 推导 allow-list，无法表达“一个业务 Role 原生拥有一个
  MCP 的完整工具目录”；
- Cockpit 能看 Machine、程序凭据和基础设施，但没有全局 External Tools 运行台账。

这些形态分别表达了部分正确意图，却把业务能力、部署连接和资源身份混在了一起。

### 2.3 内部 Service 被错误地叫成 Channel

当前 Goal Tool 通过 `tool.channels.goal_api` 访问 `GoalApplication`，共享 Context Role 甚至使用
`channel="goal_api"` 参数。这个调用实际上是同进程 Python 对象调用，没有网络连接、会话、重连或
远端生命周期。`goal_api` 同时被 Human HTTP adapter 使用，它仍然只是应用用例入口，而不是 Channel。

需要修正的是 OC 的组合和命名，不是把内部 API 改成 HTTP loopback，也不是把它们送进 agentgateway。

---

## 3. 目标

### 3.1 产品与使用目标

- Hand 只连接 OC App 的一个 MCP endpoint；新增后台 MCP 不要求修改每个 Hand。
- Agent 先进入 Team Role，理解职责和使用顺序，再发现该 Role 的 typed Tool。
- cointent 和 Windows 远程操作成为 Team 内清晰、可渐进披露的原生 Role。
- MCP 故障只使对应外部能力 unavailable，不阻止 Goal、Project、Team、Memory 等 OC 核心能力启动。
- Cockpit 能看见所有声明的外部能力、实际连接状态、合同漂移和最近错误。

### 3.2 架构目标

- 内部 Application Service 与外部 Channel 分离。
- Team 业务声明与 substrate 部署事实分离。
- `McpBinding` 与 Team Resource 分离。
- Contexture 静态能力图与外部 MCP 动态可用性分离。
- Tool schema 在编译时固定，运行时只验证和调用，不让一次 `tools/list` 改变正在服务的树。
- 外部 MCP 的连接、session、重连和健康状态集中在一个 `AgentGatewayChannel` 中。
- agentgateway 承担网关职责，不在 OC 内复制一套同义权限网关。

---

## 4. 明确不做

- 不新增 Cointent、WindowsOperation 或 ExternalTool 顶级 OC Domain。
- 不把 MCP server 作为 `Resource(kind="mcp")`。
- 不把 `windows-vps-operation` 绑定到 `machine://windows-vps`。
- 不让 `goal_api`、`project_api`、`team_api`、`memory_api`、Repository 或数据库经过 Channel。
- 不让内部 Tool 为了“统一”而回调 OC 自己的 REST endpoint。
- 不给普通 MCP primitive 手写同义 wrapper，例如 `Click → point-and-click`。
- 本轮不把 a-win 分成普通目录、特权目录，也不增加 PowerShell/Registry/Process/FileSystem 审批。
- 不增加与 agentgateway 重叠的 `ExternalToolAccess` 网关层。
- 不承诺自动重放结果未知的写操作。
- 不为了集中化，把必须贴着本机 checkout 运行的 MCP 强行搬到中心机。此类 Hand-local MCP 是明确例外。

---

## 5. 核心概念与正交关系

| 概念 | 回答的问题 | 拥有什么 | 不拥有什么 |
|---|---|---|---|
| Team Role/Profile | 谁负责、为什么使用、如何选择能力 | description、instructions、Skill、Tool、placement metadata | endpoint、token、连接 session |
| Tool | Agent 能调用什么 | 名称、说明、输入 schema、read-only 分类、调用适配 | MCP 部署生命周期、业务长期状态 |
| `McpBinding` | Tool 背后由谁实现 | 逻辑 target、gateway route、合同快照、暴露模式 | 业务身份、Machine 身份、secret 正文 |
| Team Resource | 可独立治理、复用和版本化的业务资源 | 业务身份和生命周期 | 纯 transport/binding 事实 |
| Machine | 计算或交互基础设施 | 机器身份、部署和恢复事实 | Team 职责、Tool 所有权 |
| Channel | 如何稳定到达远端 | client/session、连接池、open/close、重连、传输状态 | 业务授权结论、Role 路由、Repository |
| agentgateway | MCP 流量如何治理 | 路由、入站/出站认证、细粒度策略、协议代理、可观测性 | Team 业务语义、OC Domain 状态 |
| Application Service | 进程内用例如何执行 | 用例、不变量、授权、事务协调 | 远端连接生命周期 |

三个必须长期成立的正交关系：

```text
windows-vps-operation  ── Team responsibility
machine://windows-vps ── Infrastructure identity
a-win                 ── External MCP implementation
```

它们可以在一次运行中共同出现，但不能因此互相归属或合并成一个对象。

---

## 6. 总体目标架构

### 6.1 外部使用面

```text
┌──────────────────┐
│ Codex / CC / Pi  │
│ Resident Hermes  │
└────────┬─────────┘
         │ Bearer + Streamable HTTP
         │ only OC App /mcp
         ▼
┌────────────────────────────────────────────────────────────┐
│ OC App                                                     │
│                                                            │
│ Contexture static graph                                    │
│  team/HumanAgentCoIntent/...                               │
│  team/windows-vps-operation/browser/...                    │
│  team/windows-vps-operation/windows-ui/...                 │
│  team/windows-vps-operation/computer-use/...               │
│                                                            │
│ Tool proxy ──► AgentGatewayChannel ──► runtime status view │
└──────────────────────────┬─────────────────────────────────┘
                           │ authenticated MCP sessions
                           ▼
                  ┌──────────────────┐
                  │  agentgateway    │
                  │ route/auth/policy│
                  │ telemetry/proxy  │
                  └───┬────┬────┬────┘
                      │    │    │
                cointent  a-browser  a-win  a-cu
```

外部 Hand 不知道 cointent 或 a-win 的 endpoint，不保存它们的 token，也不需要在 MCP 配置中列出它们。

### 6.2 内部调用面

```text
Contexture Goal Tool ─┐
Human HTTP route ─────┼─► services.goal_api ─► GoalApplication ─► Repository
其他内部调用 ─────────┘
```

MCP 与 HTTP 是两个入站 adapter，共用同一个 Application Service。任一内部调用都不经
`AgentGatewayChannel`，也不经 loopback HTTP。

---

## 7. Channel 在 OC 中的定位

### 7.1 brpc 的原始含义

[bRPC 官方文档](https://brpc.apache.org/docs/client/basics/)把 Channel 定义为客户端到一个或多个 server
的通信线；Channel 可被进程中的多个线程共享，连接协议、连接方式、超时等属于 Channel 配置。
这个概念的重点是：**Channel 是可复用的远端调用通道，不是业务 Service 注册表。**

Contexture 采用了相同的方向，但把它泛化成 Python 应用的生命周期 handle。当前
`vendor/contexture/contexture/core/model/channels.py` 只规定：

- `open()` 在开始服务前执行；
- `close()` 在停止服务后执行；
- `enter()` 把异步上下文纳入一个 `AsyncExitStack`；
- 框架不检查 handle 里面装了什么；
- 一个 Contexture Application 只登记一个顶层 `Channels` factory。

因此，Contexture 的复数 `Channels` 更接近“这个应用所有真正外部 handle 的生命周期聚合器”，而
`AgentGatewayChannel` 才是最接近 brpc Channel 的具体通信通道。

### 7.2 OC 的正确组合

目标组合形态：

```text
OcApplicationRuntime(Channels)       # Contexture 唯一生命周期 handle
├── services: ApplicationServices    # 普通对象，不继承 Channels
└── agent_gateway: AgentGatewayChannel
```

- `ApplicationServices` 构造 Goal、Project、Team、Memory 等内部 Application 和它们的 Repository。
- `OcApplicationRuntime.open()` 只打开真正有生命周期的外部 handle。
- `AgentGatewayChannel` 由 Runtime 打开并关闭，管理所有 gateway route/session。
- Tool 仍会被 Contexture 注入其唯一 runtime handle，但 OC Tool 通过明确的应用层 accessor 访问
  `runtime.services` 或 `runtime.agent_gateway`，不再把二者摊平成同名属性。

示意代码：

```python
class ApplicationServices:
    def __init__(self, ...):
        self.goal_api = GoalApplication(...)
        self.project_api = ProjectApplication(...)
        self.team_api = TeamApplication(...)


class OcApplicationRuntime(Channels):
    def __init__(self, ...):
        self.services = ApplicationServices(...)
        self.agent_gateway = AgentGatewayChannel(...)

    async def open(self) -> None:
        await self.enter(self.agent_gateway.lifespan())
```

实现可以使用 `services(tool).goal_api`、OC 自有 Tool mixin，或等价的 typed accessor。硬约束是：

- 不再出现 `channel="goal_api"` 这样的业务声明；
- 不再把 `goal_api` 直接挂成远端 Channel；
- HTTP 构造器接收 `runtime.services`，而不是把整个 Channels 对象当业务 API 列表。

这不要求修改 Contexture：框架仍然只管理一个顶层生命周期 handle；服务与外部通道的语义分离由 OC
组合根完成。

### 7.3 什么时候允许出现 agentgateway 以外的 Channel

只有同时满足以下条件时，才为普通后台 server 建立专用 Channel：

1. 它不是 MCP，因而不属于 agentgateway 的 MCP 路由面；
2. 它是进程外依赖；
3. 它有值得集中管理的连接生命周期，例如连接池、WebSocket/gRPC stream、SSH session、Token 刷新、
   mTLS、健康检查或重连；
4. 多个调用需要复用这条通道，或启动/关闭顺序需要由 Host 保证。

典型链路：

```text
Tool → Profile 内 typed client → ContentServerChannel → REST/gRPC/WebSocket server
```

普通、低频、无独立生命周期的 HTTP 请求只需要 typed client/adapter，不必为了命名统一制造 Channel。
数据库和 Repository 继续由 Storage/应用基础设施管理，不作为 Team Channel。

### 7.4 判断表

| 依赖 | 目标做法 |
|---|---|
| 同进程 `goal_api` 等 | 直接 `runtime.services.*` |
| OC 集中托管的远程 MCP | `AgentGatewayChannel → agentgateway` |
| 必须读取 Hand 本机 checkout 的 MCP | 留在 Hand，本轮不经中心 gateway |
| 普通一次性 REST 调用 | Profile 内 typed client/adapter |
| 有长连接/连接池/重连的非 MCP server | 专用 `XxxChannel` |
| Repository / DB | Storage 与 Application wiring |

### 7.5 新能力接入的完整决策树

以后新增一个 Tool 背后的实现时，按下面顺序判断，而不是先问“要不要建 Channel”：

```text
这个能力是否在 OC 进程内？
├─ 是
│  └─ Application Service / Repository / pure function 直接调用
│     不建 Channel，不走 agentgateway
│
└─ 否：它是进程外依赖
   │
   ├─ 它是否提供 MCP？
   │  ├─ 是，而且是 OC 集中托管、多个 Hand 可消费的能力
   │  │  └─ Team McpBinding
   │  │     → AgentGatewayChannel
   │  │     → agentgateway
   │  │     → MCP server
   │  │
   │  └─ 是，但必须贴着某个 Hand 的本机文件/IDE/session 运行
   │     └─ Hand-local MCP，由该 Hand/Host 管理
   │        不为了集中化绕回中心 agentgateway
   │
   └─ 它不提供 MCP
      │
      ├─ 是否有共享连接生命周期？
      │  ├─ 是：WebSocket、gRPC stream、SSH、连接池、Token refresh 等
      │  │  └─ Profile/Module typed client
      │  │     → 专用 XxxChannel
      │  │     → 普通后台 server
      │  │
      │  └─ 否：少量普通 HTTP/API 调用
      │     └─ Profile/Module typed client/Adapter
      │        → 普通后台 server
      │        不必建 Channel
      │
      └─ 如果它将长期被多个 Agent 作为完整工具集消费
         └─ 可以把该后台能力包装成独立 MCP，再回到上面的 MCP 分支；
            是否 MCP 化取决于能力合同和复用价值，不取决于“能不能发 HTTP”。
```

三个最常见实例：

```text
goal/upsert-goal
→ services.goal_api                         # 进程内，不是 Channel

team/HumanAgentCoIntent/<native-tool>
→ AgentGatewayChannel → agentgateway → Cointent MCP

team/content/publish（假设未来只有普通 REST）
→ ContentServiceClient → ContentServerChannel → REST server
   # 只有该 client 需要连接池/refresh/reconnect 时才建 Channel
```

“Tool 调普通后台 server”只是专用 Channel 的候选场景，不是充分条件。Tool 不应自己保存 URL、Token、
连接池和重试逻辑；业务请求语义放在 typed client/Adapter，远端生命周期才放在 Channel。

---

## 8. Team 目标结构

### 8.1 `HumanAgentCoIntent`

```text
team/HumanAgentCoIntent
└── cointent 的原生 typed tools
```

建议 Profile 元数据：

- `name="HumanAgentCoIntent"`；
- `hand=CLAUDE_CODE`；
- `division="engineering"`；
- `model="tc-code"`。

描述：

> 维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 Responsibilities 和
> Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，并形成带版本与证据的实施上下文。
> 不替人决定产品意图，也不直接承担代码实现。

核心 instructions：

1. Current Observation 只来自固定代码 revision 上经验证的观察；过期或不可用时不得冒充当前事实。
2. Target Design 是人类拥有的不可变设计 revision，不能当作当前代码行为。
3. Implementation Context 是交接合同；代码修改后必须重新观察，才能声称完成对齐。
4. 先选择 Project/coordinate，再检查 observation freshness，再比较 current 与 target。
5. 只有收到明确人类意图才能修改 Target Design；不得从现有代码反推出“人一定想要什么”。
6. 不重复创建 OC Goal、Project 或 ProjectIntent；cointent 只负责代码语义对齐。
7. 不承担代码实现，实施交给开发 Role；完成后重新观察并收口差异。

cointent MCP 是该 Role 的技术绑定，不是一个名为“cointent”的 Team Resource。

### 8.2 `windows-vps-operation`

```text
team/windows-vps-operation
├── browser       → a-browser 的全部原生 tools
├── windows-ui    → a-win 的全部原生 tools
└── computer-use  → a-cu 的全部原生 tools
```

建议 Profile 元数据：

- `name="windows-vps-operation"`；
- `hand=CODEX`；
- `division="operations"`；
- `model="tc-code"`。

描述：

> 通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、Windows
> UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。不负责机器
> 生命周期、基础设施维护、代码开发或业务内容决策。

路由 instructions：

1. 网页和浏览器应用优先进入 `browser`，使用 a-browser 的 DOM/accessibility 能力。
2. 原生 Windows 应用优先进入 `windows-ui`，使用 a-win 的结构化 UI Automation。
3. 只有结构化接口不可用、目标不可识别或需要视觉兜底时，才进入 `computer-use`。
4. 跨执行面切换前重新观察当前状态，不能沿用另一个执行面的旧元素引用。
5. 操作结果用对应 MCP 的 snapshot/screenshot/state 工具验证，不凭调用成功推断 UI 已达到目标。
6. Role 不管理 Windows Machine 的创建、登录、网络、重建或恢复；这些仍属于 Infrastructure/Operations。

本轮三个子 Role 都原生暴露相应 MCP 的全部工具。a-win 的 PowerShell、Registry、Process、FileSystem 与
Snapshot、Click、Type 一样可执行；不建立普通/特权目录。

### 8.3 不再重复归属

a-browser、a-win、a-cu 从以下 Profile 的 connector 声明中移除：

- `dev-codex`；
- `code-reviewer-codex`；
- `office-docs-codex`。

这些 Profile 如果需要远端 Windows 操作，应在任务路由中选择 `windows-vps-operation`，而不是各自成为
三个 MCP 的重复 owner。

---

## 9. `McpBinding` 设计

### 9.1 它是什么

`McpBinding` 是 Team 声明旁的不可变技术元数据，表达一个 Role/Tool cluster 如何到达外部 MCP。
它不是 Contexture 第五种节点，也不进入 OC Domain model。

代码归属是 `oc_app/capabilities/team/external_mcp/`，而不是 `oc_app/modules/team/`。Team Module
管理 Team 如何运转；Team Capability 管理 Agent 能做什么；`external_mcp` 是后者的技术集成子层。
其中 `binding.py` 定义值对象和静态校验，`catalog.py` 只做组合，Role 专属 binding 实例仍就近放在
拥有它的 Profile 中，跨 Profile 的共享窄适配集中在 `curated.py`；`contracts/`、`generated/` 与
`tool.py` 分别保存合同、生成声明和统一执行适配。
实时连接生命周期继续属于 `platform/connectors/agent_gateway`。

目标最小合同：

```python
@dataclass(frozen=True, slots=True)
class McpBinding:
    binding_id: str          # 稳定逻辑身份，如 cointent / a-win
    target: str              # substrate gateway target key
    route: str               # OC 到 agentgateway 的稳定 route key
    contract: str            # 固定 tools/list snapshot 路径
    exposure: str            # native-all | curated
    required: bool = False   # 外部能力默认不能阻塞 OC core 启动
```

约束：

- `binding_id` 在 Team 声明中唯一；
- endpoint、Bearer Token 和证书不进入 Team Python 声明；
- `contract` 必须是版本控制内、可重复编译的快照；
- Role 可以有多个 binding；一个 binding 也可以生成多个 Tool；
- `native-all` 表示快照中全部 Tool 都进入该 Role；
- `curated` 供既有 Context7/GitHub 等窄适配使用，不要求本轮重写它们的业务命名；
- 是否可用是运行状态，不改变静态 Role/Tool 图。

### 9.2 部署目标与业务声明分开

Team 声明只引用逻辑 `target`。实际 endpoint、transport、出站认证和特殊 header 由
`substrate/tool_access/gateway/` 的部署配置拥有。

```text
Team McpBinding(target="a-win")
          │ join by stable key
          ▼
Gateway target declaration
  endpoint / transport / auth secret ref / backend headers
```

因此，更换 Windows IP、调整 socat 端口或轮换 cointent Token 不需要修改 Team Role。

### 9.3 为什么不是 Resource

Team Resource 的判据是：它是否具有独立业务身份、治理、版本和复用生命周期。MCP 只是访问协议和实现绑定。
把每个 connector 自动投影成 `Resource(kind="mcp")` 会造成三类错误：

- transport 被误认为业务对象；
- Cockpit Resource 图出现没有独立生命周期的伪节点；
- endpoint 变化看起来像业务资源变化。

所以应删除 `TeamApplication.list_resources()` 中 connector → MCP Resource 的自动投影。Skills、plugins 和
真正业务 Resource 按各自规则保留。

---

## 10. 原生 MCP Tool 的导入与固定

### 10.1 为什么不能在启动时动态改树

Contexture 在 Host 开始服务前构建并冻结 Index。Role、Tool 地址、schema 和 Binding 都是编译事实；
一次运行中的 `tools/list` 不能新增或删除节点，否则不同 session 会看到不同的能力面，地址和校验也会漂移。

因此采用“接入时同步，启动时校验，调用时执行”：

```text
接入/升级 MCP
  → 对 agentgateway route 执行 initialize + tools/list
  → 规范化并保存 contract snapshot
  → 生成 Contexture proxy Tool 声明
  → 编译期形成固定 Role/Tool 图

OC 启动
  → 重新 tools/list
  → 比较 digest
  → 相同：ready
  → 不同：contract-drift，不悄悄改变能力图
```

### 10.2 Tool 形态

每个导入 Tool 保留上游的：

- 原生 name；
- description；
- input schema；
- read-only/destructive/idempotent 等可获得 annotation；
- binding ID 与 wire tool name。

所有 proxy Tool 共享一个调用实现：

```text
Proxy Tool.invoke(arguments)
→ AgentGatewayChannel.call(binding_id, wire_name, arguments)
```

模型看到的仍是一个个带准确 schema 的 Tool，而不是一个无类型的
`call(tool_name: str, arguments: dict)`。

### 10.3 Contexture schema 适配门

当前 Python Contexture 的 `TypeHintBinding` 从 `invoke` 类型提示生成 schema。实施时先用四个真实
`tools/list` 合同验证代码生成能否无损表达上游 schema：

- 能无损表达：在 OC 构建期生成 typed proxy Tool 源码，并用 normalized schema equality 测试锁定；
- 不能无损表达：停止应用层打补丁，在 Contexture 已存在的 `Binding` seam 上增加通用的 explicit-schema
  Binding/选择机制，使“披露 schema”和“调用校验”仍来自同一个 Binding。

后者属于框架通用能力，不在 OC 内通过 monkey patch、私有 Index 修改或运行时换 schema 规避。
Channel 生命周期本身目前没有发现框架缺陷；这个门只针对外部 schema 的无损绑定。

---

## 11. AgentGateway 与 AgentGatewayChannel 的分工

[agentgateway 官方说明](https://github.com/agentgateway/agentgateway)把它定位为 MCP/A2A/LLM 的代理，提供
路由、认证、细粒度策略、观测和协议治理。OC 不复制这些职责。

### 11.1 agentgateway 负责

- 下游 MCP target 和 route；
- OC → gateway 的入站认证；
- gateway → MCP 的出站认证和凭据托管；
- MCP authorization/RBAC/CEL policy；
- transport 与协议版本代理；
- 下游连接与协议 session；
- rate limit、TLS、日志、metrics、trace；
- 后端替换、故障切换等网关能力。

### 11.2 `AgentGatewayChannel` 负责

- OC 进程中的一个共享 client manager；
- 按 binding/route 保存 MCP client session；
- 启动预热和 `tools/list` 合同校验；
- OC 侧连接状态、最近成功/错误和 backoff；
- 调用前 `ensure_ready`；
- 将 transport/protocol 错误翻译成稳定的 OC external-tool error；
- 在 OC Host 关闭时释放 session。

一个 `AgentGatewayChannel` 对象内部可以维护多条 route session：

```text
AgentGatewayChannel
├── sessions[cointent]
├── sessions[a-browser]
├── sessions[a-win]
└── sessions[a-cu]
```

这是“一个统一 Channel 管理器”，不等于底层永远只有一个 TCP 连接。当前 agentgateway 配置是按 route
暴露目标，未来即使改成一个聚合 `/mcp`，Tool 和 Team 声明也不需要变化。

### 11.3 MCP server 自己负责什么

agentgateway 代理 MCP，但不实现 MCP 背后的业务能力。每个叶子 MCP server 仍然负责：

- 定义并实现自己的 Tool/Resource/Prompt 协议能力；
- 返回权威的 `tools/list` 名称、说明、input schema 和 annotations；
- 校验自身业务参数和前置条件；
- 执行真实业务动作并维护它拥有的上游状态；
- 返回业务结果、业务错误和可对账 identity；
- 遵守自己的并发、幂等和 session 语义；
- 在能力需要时执行其领域内部授权。

例如：

- Cointent MCP 解释 Observation、Target Design、Implementation Context，并执行对应操作；
- a-win MCP 解释 UIA、PowerShell、Registry、Process、FileSystem 参数并操作 Windows；
- a-browser MCP 维护浏览器上下文、元素引用和页面操作语义。

这些语义不能搬到 agentgateway。agentgateway 可以拒绝某个 Tool 调用、注入后端凭据和记录 trace，但不能
替 Cointent 判断一个 design revision 是否有效，也不能替 a-win 实现 Click。

### 11.4 四层责任矩阵

| 责任 | Team Role/Tool | AgentGatewayChannel | agentgateway | 叶子 MCP server |
|---|---:|---:|---:|---:|
| 给 Agent 解释为什么、何时使用 | ✅ | — | — | 仅原生 Tool 说明 |
| 固定 OC 公开的 Tool 地址/schema | ✅ | — | — | 提供上游合同 |
| OC 进程内 session 复用与重连 | — | ✅ | — | — |
| route、target 和协议代理 | — | — | ✅ | — |
| 网关入站/出站认证、RBAC、限流 | — | — | ✅ | 可再做领域授权 |
| Tool 的真实业务实现 | — | — | — | ✅ |
| 外部业务状态与领域错误 | — | — | — | ✅ |
| OC 内部业务批准事实 | owner Module | 只传递结果 | 可执行粗粒度策略 | 按合同消费 |
| 运行状态呈现 | 声明所属关系 | 提供 OC 观测 | 提供网关 telemetry | 提供健康/错误 |

简单记忆：

> MCP server 做事，agentgateway 管路，Channel 管 OC 这一端的连接生命周期，Team 决定这些事以什么业务
> 责任和 Tool 形态被 Agent 看见。

### 11.5 不增加 `ExternalToolAccess`

访问控制已有三个互补位置：

1. Team 决定哪个 Role 披露哪些 Tool；
2. Contexture 决定 read-only 与普通 invoke 的调用门；
3. agentgateway 决定 route/target/tool 级认证和策略。

在 Tool 与 agentgateway 之间再放一个同义“统一访问策略层”会产生第二套授权事实。本轮不做。
将来如出现 OC 特有的业务批准状态，它应由拥有该业务事实的 Module 在调用前判断，而不是扩张 Channel。

---

## 12. 启动、连接和故障模型

### 12.1 启动顺序

```text
1. 构造 ApplicationServices（无外部 I/O）
2. 构造 Contexture 静态 Team 图和 typed Tool
3. Host lifespan 调用 OcApplicationRuntime.open()
4. 打开 AgentGatewayChannel 的共享 client
5. 并发预热所有声明的 McpBinding
6. initialize + tools/list + contract digest 校验
7. 记录每个 binding 状态
8. OC 开始服务；失败 binding 后台重连
```

远端不可达属于可降级运行状态，不应让 `open()` 抛出并终止整个 OC Host。只有本地编程错误、无效静态
声明、重复 binding、无法解析的 contract 等确定性配置错误才 fail fast。

### 12.2 运行状态

| 状态 | 含义 | 是否可调用 |
|---|---|---|
| `declared` | 静态声明存在，尚未探测 | 否 |
| `warming` | 正在 initialize/list | 否 |
| `ready` | route 可达且合同一致 | 是 |
| `degraded` | 曾 ready，最近调用或探测失败，正在重连 | `ensure_ready` 后决定 |
| `unavailable` | 当前无法建立 session | 否，返回可诊断错误 |
| `contract-drift` | 实际 tools/list 与固定合同不同 | 否，先更新合同和重新部署 |

状态只存在内存中，由声明和现场重新构造，不建立新的数据库 authority。

### 12.3 重试纪律

- initialize、tools/list、只读调用和带稳定 idempotency identity 的操作可以按政策重试；
- 普通写 Tool 在发送前失败可以重试；
- 已发送但未确认结果的写 Tool不得自动重放；
- Channel 返回 `outcome_unknown`，由调用者查询/对账或人工决定；
- backoff 带上限和 jitter，不能为一个失效 MCP 制造紧循环；
- 一个 binding 的重连不锁住其他 binding。

---

## 13. 安全模型

本轮“a-win 全部工具可执行”只表示不做工具目录分级，不表示取消基础安全：

- OC → agentgateway 仍需部署级身份认证；
- cointent Bearer Token 只由 gateway secret source 托管；
- Token、Authorization header 和敏感参数不得进入日志、Cockpit 或 contract snapshot；
- agentgateway route 只暴露声明 target，不允许任意 URL 代理；
- 外部错误正文要清洗 secret 和 transport 内部信息；
- schema drift 默认关闭调用，不能在后台静默接受新增高风险 Tool；
- Windows 远端环境的账号、登录态、Tailscale ACL、防火墙和 persona 隔离仍由 Operations 管理；
- Contexture `read_only` 是 Host 调用门提示，不能替代上游真实幂等语义。

未来若要对 PowerShell、Registry、Process、FileSystem 做审批，应在独立设计中同时规定业务批准事实、
agentgateway policy 和 Host UX；本轮不预埋半套状态机。

---

## 14. Cockpit External Tools 视图

### 14.1 位置

在现有 System / Connections 增加稳定子视图：

```text
System
└── Connections
    ├── 机器与 Agent
    ├── 接入新机器
    ├── 程序访问
    ├── External Tools
    └── 成员与权限（有权限时）
```

External Tools 不是 Team Resource 页面，也不是 Machine 页面。Team 页面回答业务结构，System 页面回答
部署连接和当前可用性。

### 14.2 投影来源

```text
Team McpBinding declarations
       + generated agentgateway routes
       + AgentGatewayChannel runtime observations
       + existing Operations deployment catalog
       = read-only External Tools projection
```

建议字段：

- binding ID、target、所属 Role ref；
- gateway route；
- declared/observed tool count；
- contract digest 与 observed digest；
- state；
- last initialized、last success、last failure；
- sanitized error；
- retry/backoff 信息；
- 配置来源与 deployed unit ref（有则展示）。

Projection 可以由现有 Operations/System 查询面组合，不新增 ExternalTool Domain 或持久表。

---

## 15. 端到端调用示例

### 15.1 Human/Agent CoIntent

```text
Hand
→ contexture_open("team/HumanAgentCoIntent")
→ 选择 cointent 原生 Tool
→ contexture_invoke(_read_only)
→ generated proxy Tool
→ AgentGatewayChannel.call("cointent", wire_tool, arguments)
→ agentgateway route
→ Cointent MCP
```

Role instructions 负责 Current/Target/Implementation Context 语义；Channel 不知道这些业务概念。

### 15.2 Windows 原生 UI

```text
Hand
→ contexture_open("team/windows-vps-operation")
→ 进入 windows-ui
→ 调用 a-win 原生 Snapshot / Click / PowerShell / ... Tool
→ AgentGatewayChannel
→ agentgateway
→ a-win MCP
```

链路不查询或绑定 OC Machine。a-win 当前是否恰好运行在某台 Windows VPS，是 Operations 部署事实。

### 15.3 Goal 内部调用

```text
Hand → OC MCP → goal/upsert-goal Tool
                   │
                   └→ runtime.services.goal_api.upsert_goal(...)

Browser → OC HTTP → /v1/goals
                   │
                   └→ runtime.services.goal_api.upsert_goal(...)
```

两条入站面共享同一个内部对象，不经过 Channel、agentgateway 或 OC loopback HTTP。

---

## 16. 关键不变量

1. 外部 Hand 只因使用 OC 而配置 OC App MCP，不配置 cointent/a-browser/a-win/a-cu。
2. OC 集中托管的外部 MCP 调用必须经过 `AgentGatewayChannel → agentgateway`。
3. 同进程 Application Service 不经过 Channel。
4. Channel 只拥有传输和生命周期，不拥有业务职责、权限事实或 Domain 状态。
5. Team Role 是业务责任；Machine 是基础设施；MCP 是实现绑定，三者互不冒充。
6. `McpBinding` 不是 Resource，也不是 Contexture Node。
7. Contexture 图在服务期间固定；外部可用性变化只改变状态，不改变节点集合。
8. Tool schema 来自固定 contract，并在启动时验证；漂移不能静默进入生产。
9. 一个外部 binding 故障不阻止 OC 核心启动，也不污染其他 binding。
10. 写操作结果未知时不自动重放。
11. a-win 本轮全部工具可执行，但所有流量仍经过认证、固定 route 和审计/观测。
12. Cockpit External Tools 是只读运行投影，不成为第二真相源。

---

## 17. 实施完成后的 as-built 校准

实现通过最终验收后，必须以真实代码为准完成以下工作：

1. 更新 `docs/design/10-application/composition.md`：写入 `ApplicationServices` 与
   `OcApplicationRuntime/Channels` 的实际类名和生命周期。
2. 更新 `docs/design/10-application/capabilities.md`：写入 `McpBinding`、native proxy Tool 与 contract
   编译的最终实现。
3. 更新 `docs/design/20-modules/collaboration.md`：写入两个新 Team Role，删除 a-* 属于 substrate、
   connector 是 Resource 等过时描述。
4. 更新 `docs/design/30-interfaces/mcp.md`：写入 Hand 只连接 OC MCP、外部 MCP 经 gateway 的真实路径。
5. 更新 `docs/design/30-interfaces/cockpit.md`：写入 External Tools 页面和 API。
6. 更新 `docs/design/40-runtime/integrations.md`：写入 agentgateway/Channel 分工和故障语义。
7. 更新 `docs/design/70-operations/observability.md`：写入 binding state、contract drift 和诊断路径。
8. 重新生成 MCP Role Map、设计索引和所有受影响的能力 manifest。
9. 将本文中的建议类名、字段和路径替换为真正落地的名字；未实现的部分必须删除，不能继续以目标态
   留在 current design。

只有完成这一步，目标设计才成为 OC 的最终 design doc。
