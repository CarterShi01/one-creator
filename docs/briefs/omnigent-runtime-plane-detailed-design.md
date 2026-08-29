# Omnigent × OC：统一 Agent 运行平面与工作台详细设计

> 状态：已接受架构，M0—M9 默认关闭竖切已落地，核心边界已回写 `docs/design/`；真实生产 Gate 尚未放行。
> 落地顺序见 [`omnigent-runtime-plane-implementation-plan.md`](omnigent-runtime-plane-implementation-plan.md)，
> 逐 Gate 状态见 [`omnigent-runtime-plane-gates.json`](../evidence/omnigent-runtime-plane-gates.json)。
>
> 基线：OC `master@850d9a71`；Omnigent `main@8ad8c7bd7`
>（`0.12.0.dev0`，Alpha，Apache-2.0）。
>
> 决策输入：ADR [0048](../adr/0048-two-usage-modes-strictness-follows-autonomy.md)、
> [0119](../adr/0119-runner-truth-execution-realign-acp-prefect-kanboard.md)、
> [0120](../adr/0120-three-usage-lines-and-resident-hermes-terminal-position.md)，以及 2026-08-28/29
> 关于 OC 外界大脑、Runtime Role、Omnigent 直连控制面和 Resident Hermes 的讨论。

---

## 0. 最终裁定

Omnigent 进入 OC 后的准确位置是：**Agent 集群的运行平面、Session authority 和统一工作台**。
它不成为 OC 的业务大脑，不替换 Prefect，也不吞并 Resident Hermes。

目标架构固定为五个互补层次：

| 层 | 回答的问题 | authority |
|---|---|---|
| OC App | 用户想做什么、属于哪个业务域、谁能做、何时算完成 | Goal / Project / WorkItem / Team / Policy / Acceptance |
| Runtime Role | OC 要创建、编排或回收哪一个 Agent Session | managed session intent 与业务绑定 |
| Omnigent | Session 在哪里、由哪个 Harness 执行、现在怎样、怎样进入现场 | Host / Harness / Session / transcript / terminal / files / usage |
| Prefect | 自动流程走到哪一步、怎样重试、挂起、恢复 | flow attempt / retry / suspend / checkpoint |
| Kanboard | 哪张 Card 可运行、依赖和状态是什么 | Card / DAG |

Resident Hermes 继续凭借常驻事件循环承担 cron、IM/webhook 和实时响应；Hermes、Claude Code、Codex
又都可以作为人工 Hand 或自动执行 Harness。这里没有冲突：前者是常驻职责，后者是执行方式。

最关键的控制边界是：

1. **Workbench 操作直达 Omnigent Server。** 浏览、聊天、terminal、文件、diff、审批、steer、interrupt、
   普通 Session CRUD 不经 OC App；OC App 不参与这条高频线路，也不保存其操作副本。
2. **只有 OC 发起的自动编排才经 Runtime Role。** Prefect Runner、Agent 或未来 Flow 需要代表 OC 创建、
   绑定、fork、归档或回收 Session 时，调用 OC App 的一级 Runtime Role；Runtime Role 再经 Provider Port
   操作 Omnigent。
3. **OC 可以读 Omnigent，但不复制它。** Activity、Hand、Machine 中与 Agent 执行现场有关的事实改为
   Provider-backed read；OC 只保留自己的声明、业务绑定和控制收据。
4. **Agent 在 Session 内做业务动作仍调用 OC MCP。** Workbench 绕过的是运行控制中转，不是 OC 的业务
   授权和业务真相。

Host pair 是上述第二条管理线的低频 identity 动作：官方 Host lifecycle 仍直连 Omnigent；用户显式指定
已声明的 `machine://` 后，OC Client 只把官方 status 返回的唯一 Host id 登记为 `RuntimeHostLink`。除此以外
OC App 不代理 Host 日志、状态、Session、terminal、文件或认证。

---

## 1. 设计目标与反目标

### 1.1 目标

- 一个面板查看并操作所有受管机器上的 Hermes、Claude Code、Codex Session；PC 和手机可继续同一现场。
- 人工 Session 与自动 Session 使用同一个 Host / Harness / Session 模型，不再维护两套执行基础设施。
- OC 可以按 Project、WorkItem、Card、Role 编排 Session，并最终统一多 Session 工作流。
- Omnigent 成为 Agent 运行现场的物理真相源，替换 Activity 探针和静态 HandSeat 对同一事实的重复描述。
- 当前 Runner 瘦成业务协调器，保留 OC 独有语义，把 session/process/terminal/worktree 机制交给 Omnigent。
- 优先使用上游 Server、Host、API 和官方前端嵌入面；不复制源码，不读私库，尽量不 fork。

### 1.2 反目标

- 不把 Goal、Project、WorkItem、Team、验收、长期 Memory 搬进 Omnigent。
- 不用 Omnigent Project 代替 OC Project，不用 Omnigent schedule 代替 OC Schedule。
- 不因 Omnigent 有 live run 和 queue 就移除 Prefect。
- 不把 ACP 当新的总编排层；ACP 只是部分 Harness 的 Agent 交互协议。
- 不要求所有人工 Session 都先在 OC 建档；ad-hoc Session 可以只存在于 Omnigent。
- 不让 OC App 代理 terminal bytes、文件内容、chat stream 或所有 Workbench 操作。
- 不把所有 Machine 信息交给 Omnigent；数据库、网络、存储、信任区等非 Agent 基础设施仍属于 OC Infra。
- 第一轮不改变 Resident Hermes 的 Home、cron、IM/webhook 或唯一身份。

---

## 2. 现状与问题

### 2.1 OC 已经有三条主线路

1. **交互式 Hand / Mode B**：人在任意受管机器上手动使用 Hermes、Claude Code 或 Codex，并通过
   Contexture MCP 使用 OC 业务能力。
2. **自动 Runner / Mode A**：Runner claim Card，Prefect 驱动 attempt，在隔离 workspace 中调用 Hand，
   最后经 OC Machine API complete 或 block。
3. **Resident Hermes**：常驻处理 cron、IM/webhook、Cockpit Action Chat 和需要实时响应的工作。

Mode A / Mode B 的区别是“谁闭环”，不是“使用哪一个 Agent”。任何只围绕 Hermes 设计的统一工作台都会
漏掉 Claude Code、Codex 等人工 Hand；任何把 Resident Hermes 合并进普通 Runner 的设计也会丢掉它的
常驻地位。

### 2.2 当前执行真相分散

- `runner/` 管 claim、Prefect、workspace、ACP Driver 和回报。
- AgentRun 只有 Hermes Gateway Adapter，且用进程内 journal 支撑 Cockpit Action Chat。
- Conversation 只适合保存人类输入与 Provider run pointer，不适合复制 Provider transcript。
- Activity 用 heartbeat 和本机扫描推测 AgentNode、Session inventory、freshness 和 capacity。
- Infra 静态声明 `machine://...` 与 `hand://engine-machine`，其中一部分物理能力会随安装和登录态漂移。
- Cockpit 能看业务页面和 Resident Hermes Action Chat，却不能进入所有真实 terminal/files/diff/session。

这些机制各自合理，但合在一起造成三个问题：执行现场需要登录机器切换；人工与自动基础设施重复；
Host/Harness/Session 的实时事实存在多份容易漂移的描述。

---

## 3. Omnigent 能力与适配结论

### 3.1 上游运行拓扑

```text
Omnigent Server
  HTTP / SSE / WebSocket · auth/ACL · session/history/policy/project/usage
          │ WebSocket tunnel
          ▼
Omnigent Host daemon（每个受管 OS account 一份）
  host inventory · harness detection/install/credential · filesystem/worktree
          │
          ▼
Session Runner（每个 Session 的运行控制进程）
  message/turn · steer/interrupt · approval · terminal/resources · harness bridge
          │
          ▼
Claude Code / Codex / Hermes / 其他 native、SDK、headless 或 ACP Harness
```

Server 是集中控制和持久化 authority；Host 是机器侧管家；Session Runner 是一次执行的 live controller。
OC 当前的 `runner` 则是 Card/Prefect/业务回报协调器，两者名字相近但职责不同。

### 3.2 对 OC 有直接价值的能力

- Session 一等对象：host、runner、workspace/worktree、harness、model、parent/root tree、usage、state、
  sharing、native session id。
- 统一 Workbench：session tree、chat、queue/steer/interrupt、approval/clarify、terminal、文件、Monaco、
  diff/comments、host/workspace/model 选择和移动端布局。
- Host 能主动连接 Server，适合 NAT 后的开发机；不要求 OC App 反向连入机器。
- Agent YAML、policy、sandbox、tool/egress/env/cost ceiling 可物化一次 Session 的执行政策。
- Harness 可使用 native、SDK/headless 或 ACP；Claude Code、Codex、Hermes 可以进入同一运行模型。
- 官方 `web/src/embed.tsx` 暴露 `OmnigentApp`、fetcher、WebSocket resolver、basename、theme 等宿主接缝。

### 3.3 不能替代 Prefect 的原因

Omnigent 擅长“一次 Session 怎样运行”，Prefect 擅长“一个自动流程怎样持久推进”。前者的 live turn、
消息 buffer 和部分 approval registry 含进程内状态，重连主要依靠 snapshot + live tail；后者提供 durable
flow state、retry、timeout、deployment、concurrency、suspend/resume 和 checkpoint。

因此目标链路是：

```text
Prefect 决定何时/为何运行、失败后怎么办
  └─ Runtime Role 申请并绑定 Session
       └─ Omnigent 决定在哪台 Host、用哪个 Harness、怎样执行和接管
```

### 3.4 与 ACP 的关系

Omnigent 的加入会**承载 ACP 的使用，但不等于所有 Session 都经过 ACP**。ACP 是 Client 与 Agent 之间的
L1 交互协议，Omnigent 可以把它作为一种 Harness；也可以使用 native TUI、SDK 或 headless Harness。
OC Runner 不再以“ACP-only Driver”作为自己的永久产品接口，而以 Omnigent Session API 为运行接口；
选中 ACP Harness 时，ACP 被包含在 Omnigent 内部实现中。

### 3.5 上游功能处置矩阵

| Omnigent 功能 | OC 第一版怎样使用 | authority / 边界 |
|---|---|---|
| Server auth、ACL、sharing | Workbench 的用户与 Session 权限 | 运行资源权限在 Omnigent；业务 scope 仍由 OC 校验 |
| Host inventory、Harness detection | 替代 Agent Host/Hand 安装与在线真相 | Provider-backed read，不复制到 Activity |
| Session CRUD、archive、fork | 人在 Workbench 直用；OC 自动编排经 Runtime Role | Session authority 在 Omnigent，OC 只记 managed binding |
| chat、queue、steer、interrupt | 完整复用官方 Workbench 和 API | 普通现场控制直连；自动 Flow 也可调用 Provider control |
| approval、clarify/elicitation | Workbench 原生处理，并与 Prefect HITL 去重 | Provider 持现场 request，Prefect 持 durable wait |
| terminal、files、Monaco、diff、comments | 直接嵌入 Cockpit，不在 OC 重写 | 内容和协作现场留在 Omnigent |
| workspace/worktree | 人工和自动 Session 的物理工作目录 | Omnigent 管物理路径；OC Workspace 管逻辑 Work Unit |
| Agent YAML / AgentSpec | OC Role/Profile/Policy 的版本化执行物化 | 单向编译，不反写 Team |
| policy `ALLOW/DENY/ASK` | Server ceiling + Mode A Session 收紧 | 执行点在 Omnigent，OC 负责产生业务政策输入 |
| sandbox、filesystem、network、env | Mode A 的主要隔离机制 | Windows 强度单独标注，不虚报与 Linux/macOS 等强 |
| credential proxy / managed secrets | 注入 scoped OC MCP 和第三方凭据 | secret 不进 prompt/transcript；issuer/audience/expiry 明确 |
| model、reasoning、usage/cost | Workbench 原生选择/观察；按 binding 做业务归因 | 原始 usage 在 Omnigent，OC 只接收聚合 receipt |
| sub-agent parent/root tree | 显示一次运行中的委派树 | 不自动成为 OC Role roster、Card DAG 或 WorkItem |
| Omnigent Project | 仅做 Session 组织/筛选，可带 OC ref 标签 | 不替代 OC Project，不作为业务导航 authority |
| Omnigent schedule | 首版不用；未来可作为普通 Session trigger adapter | 不替代 OC Schedule 或 Resident Hermes cron |
| search/history | 找 Session、恢复现场、提供显式 `/learn` 候选 | transcript 不自动成为 OC Memory |
| Electron/iOS/Android shell | 首版不用，先复用响应式 Web | 原生需求成立后再做薄品牌包装，不先 fork 三套壳 |
| Python client、HTTP/SSE/WS | OC Provider Adapter 和 Runner 的唯一集成 seam | 不 import 私有模块、不读 DB |

---

## 4. 目标拓扑：三条控制线，不是一条万能代理

```text
                          ┌──────────── OC 业务平面 ────────────┐
Agent in any Session ─MCP─► OC App                              │
                          │ Goal/Project/WorkItem/Team/Memory   │
Prefect / Agent ─Runtime──► Runtime Role ─ OmnigentProvider ─┐  │
                          └───────────────────────────────────│──┘
                                                              │ API
Browser ─ Cockpit shell/iframe ── direct Omnigent origin ──────┤
OC CLI ─ install/pair/start Host ───────────────────────────────┤
                                                              ▼
                         Omnigent Server（Session authority）
                                  │
                     ┌────────────┼────────────┐
                     ▼            ▼            ▼
                  Host A       Host B       Host C
                 Hermes      Claude Code     Codex
```

这里有三条不同目的的线路：

- **Workbench 数据/控制线**：Cockpit 只给出 iframe/navigation；Browser → Omnigent Server 独立 origin
  直连。Omnigent 的专用 TLS ingress 只终止自己的流量，不经过 Cockpit Gateway、Panel 或 OC App。
- **OC 管理线**：Prefect/Agent → Runtime Role → Provider → Omnigent Server。只处理 OC 主动管理的 Session。
- **业务能力线**：Session 内的 Agent → OC MCP。所有业务写仍由 owner Module 授权。

把这三条线分开有两个直接收益：Workstation 不会被 OC App 的吞吐和发布耦合；OC App 也不会退化成
Omnigent API 的无价值反向代理。与此同时，自动编排仍有统一的业务授权入口。

### 4.1 Omnigent Server 与 OC App 的关系

二者是并列服务，不是父子进程：

| 项 | Omnigent Server | OC App |
|---|---|---|
| 生命周期 | 独立部署、升级、备份 | 独立部署、升级、备份 |
| 主要数据 | Session、items、host、usage、runtime policy | 用户业务上下文和 managed binding |
| 浏览器访问 | Workbench 直接访问 | Cockpit 业务页面访问 |
| 相互调用 | 通常不回调 OC；Agent 经 MCP 调 OC | Provider Adapter 按需读/控 Omnigent |
| 故障结果 | Session 读面 unavailable/unknown | 业务写和自动编排不可用 |

不得让 OC App 读取 Omnigent 数据库，也不得让 Omnigent 直接读取 OC Object DB。唯一集成边界是公开
HTTP/SSE/WS/MCP 合同。

### 4.2 Omnigent Host 与 OC CLI

Host 的安装和本机生命周期直接集成进现有 OC Client/CLI 是正确做法。CLI 负责：

```text
oc omnigent install | login | pair | start | stop | status | logs | repair | leave
```

这些命令使用 Distribution 的 package/ledger/rollback 机制，安装官方固定版本的 Host，复用该 OS account
已有的 Claude/Codex/Hermes 官方登录态，并让 Host 直连 Omnigent Server。CLI 不承载 Session 流量，OC App
也不负责启动本机 Host。`bootstrap` 可以默认安装但不开启，完成登录/pair 后再启用。

---

## 5. Runtime Role：为何现在需要、到底是什么

### 5.1 必要性

如果目标只是把 Omnigent UI 嵌进 Cockpit，就没有必要声明 Runtime Role；一个反向代理和链接足够。
现在需要它，不是因为讨论中出现过“role”这个词，而是因为 OC 已明确要具备以下产品能力：

- 自动化地创建并回收 Session；
- 按 Project / WorkItem / Card / Role 编排多个 Session；
- 未来可替换或并存其他 runtime provider；
- 把 Provider Session 与 OC 业务对象建立可审计绑定。

这些是稳定的 OC capability，不能散落在 Runner、Cockpit BFF 或 Omnigent 专用脚本中。因此 Runtime 是
Contexture 一级 Role，也是一个新的 owner Module；但**每个 Session 本身不需要被建模成 Contexture Role**。

### 5.2 能力闭集

Runtime Role 的第一版只公开低频、可授权的 inventory 与管理动作：

```text
runtime_capabilities
runtime_hosts / runtime_host_get
runtime_harnesses
runtime_sessions / runtime_session_get
runtime_session_create
runtime_session_update
runtime_session_interrupt
runtime_session_archive
runtime_session_delete
runtime_session_bind / runtime_session_release
```

固定上游虽有 fork，但第一版不暴露：fork 与 create 一样会生成新的 Session，必须先具备同等的 durable
idempotency/result fence。把它写进 Provider capability 不等于允许 OC 自动调用。

读取通过 `RuntimeInventoryProvider`；变更通过 `RuntimeControlProvider`。终端输入、文件读写、chat stream、
approval resolve、普通 steer 等高频原生操作不包装成 Runtime tools，由 Workbench 直达 Omnigent。

`interrupt` 同时出现在管理面和 Workbench 是有意的：自动 Flow 需要机器可调用的停止能力；人也可以在
现场直接停止。两者最终都由同一个 Omnigent Session authority 定序。

### 5.3 授权

- 固定版本尚无可由 OC 证明的 delegated per-principal inventory，因此全局 inventory 先 founder-only；
  `managed-session-get` 和 control 必须从 owner + authorized Project binding 进入，不可把 Server 全量 inventory
  暴露给任意 Agent。
- create/update/archive 需要明确的调用主体和 business binding；自动 Runner 使用 workload
  credential，交互 Agent 使用自己的 principal。
- 已存在 ad-hoc Session 的显式 bind 使用集群级 Provider credential，第一版只能 founder 执行；在上游提供
  delegated ownership proof 前，Project 成员不能仅凭 Session id 收养它。
- delete 是高影响动作，默认只能 founder/operator 或经过明确批准的 Flow 调用。
- Runtime Role 只能收紧 AgentSpec / policy，不能突破 Server 侧 policy ceiling。

---

## 6. 最小领域模型：只存绑定，不存第二份 Session

### 6.1 `ManagedSessionBinding`

OC 不建立一个复制 Omnigent Session 全字段的 `RuntimeInstance`。只新增最小 managed binding：

```yaml
id: runtime-binding://<uuid>
provider: omnigent
provider_session_ref: omnigent://sessions/<id>
origin: oc-automation | oc-agent
owner_principal_ref: principal://...
bindings:
  project_ref: project://...       # optional
  workitem_ref: workitem://...     # optional
  card_ref: card://...             # optional
  role_ref: agent://...            # optional
  conversation_ref: conversation://... # optional
requested:
  executor_kind: codex | claude-code | hermes | ...
  placement: {...}
  autonomy: mode-a | mode-b
  agent_spec_revision: omnigent-agent-spec/1:<sha256>
  agent_bundle_sha256: <bare sha256>
  provider_agent_ref: <session-scoped-agent-id>
  provider_agent_version: 1
  policy_revision: oc-tool-policy/1:<sha256>
idempotency_key: runtime-create:<stable-intent>
relationship: requested | bound | released | gone
created_at: ...
released_at: null
last_control_receipt: {...}
revision: 1
```

`relationship` 只描述 OC 与外部 Session 的关系，不描述 Session 是 running、idle 还是 failed。Session 当前
状态始终从 Omnigent 读取。Provider 不可达时返回 `availability: unavailable`、`status: unknown`；绝不把
旧缓存显示成 offline/failed。

人工从 Workbench 直接创建的 Session 默认没有 binding，OC 无需感知。需要进入业务编排时，由 founder
显式执行 `runtime_session_bind`；这只添加业务引用，不接管 transcript 和运行状态。未来只有在上游能给出
delegated ownership proof 后，才把该能力下放给普通 Project principal。

### 6.2 Provider 读模型

Runtime Role 查询返回 provider-neutral DTO，并保留来源与新鲜度：

```json
{
  "session_ref": "omnigent://sessions/s_123",
  "provider": "omnigent",
  "host_ref": "omnigent://hosts/h_9",
  "executor_kind": "codex",
  "harness": "codex-acp",
  "status": "running",
  "pending_elicitations": 0,
  "observed_at": "...",
  "availability": "fresh",
  "binding_ref": "runtime-binding://..."
}
```

绝对用户路径、credential、terminal bytes 和 transcript 正文不进入 OC DTO。Provider 原生字段只留在
Adapter 内部；未知能力通过 capability probe 返回，不靠版本字符串猜测。

### 6.3 与 AgentRun、Conversation、WorkItem 的关系

| 对象 | 保留职责 | 与 Session 的关系 |
|---|---|---|
| ManagedSessionBinding | OC 管理意图、业务绑定、控制收据 | 一对一指向 Provider Session，可长期存在 |
| AgentRun | 一次受控 turn/action 的状态与控制 | 可引用 Session；不是所有 Session 都必须有 AgentRun |
| Conversation | OC 入口下的人类问题索引 | 只存人类输入和 Session/run pointer，不复制回答 |
| WorkItem runtime binding | 业务工作与执行图的关联 | 引用 ManagedSessionBinding/Card，不复制 live state |

现有 Hermes AgentRun 继续服务 Resident Action Chat。通用 `AgentRuntime` Port 应把
`dispatch_schedule/schedule_status` 拆回 Schedule 专用 Port；Omnigent Session 管理进入新的 Runtime Module，
不强迫 AgentRun 同时承担长期 Session inventory。

---

## 7. 真相源重排：按字段替换，不按对象名吞并

“用 Omnigent 替代 Activity、Hand、Machine 真相”必须按事实粒度执行：

| 事实 | 目标 owner | 处理方式 |
|---|---|---|
| Session 存在、状态、last activity、usage、subagent tree | Omnigent | Provider 实时读取 |
| Host online、Harness 安装/版本/登录可用性、Session capacity | Omnigent | Provider 实时读取 |
| workspace/worktree、terminal、files、transcript | Omnigent | 仅 Workbench/API 访问 |
| OC 创建 Session 的意图、业务绑定、控制收据 | OC Runtime | Object DB 最小记录 |
| Role/Profile/roster、允许的 executor、自治政策 | OC Team | 唯一业务声明，编译为 AgentSpec |
| Project/WorkItem/Card/验收 | OC / Kanboard | 不迁移 |
| Machine 的 owner、trust zone、平台、业务标签 | OC Infra | 保留声明 |
| 数据库、网络、存储、DMZ 等非 Agent 机器健康 | OC Infra/Operations | 保留原 probe/doctor |
| Agent 执行 Host 的在线与物理能力 | Omnigent | 替代 Infra/Activity 重复字段 |

### 7.1 Activity 的终态

Activity 不再持久化 Omnigent 已经拥有的 AgentNode heartbeat 和 Session inventory。它演进为业务投影：
按需 join `RuntimeInventoryProvider`、OC binding、WorkItem/Card/Role，生成“谁在哪做什么”。

迁移期允许保留 legacy probe 作为未纳管 Host 的 fallback，但每一行必须标 `source=legacy-probe`；同一 Host
一旦由 Omnigent 接管，就停止写对应 AgentNode/Sighting，不能双源择优。存量 Session candidate 改由
Omnigent inventory 产生；无法被 Omnigent 发现的历史本机记录再由 legacy scanner 补充。

### 7.2 Hand 的终态

当前 `hand://codex-windows-dev` 同时编码“执行器种类”和“安装在哪台机器”，容易与现场漂移。目标拆分为：

- OC Team/WorkItem 保留 `executor_kind`、Role 允许/偏好和 placement policy；
- Omnigent 提供某 Host 当前可用的 Harness；
- 可调度性 = OC policy 允许 ∩ Omnigent capability fresh。

静态 HandSeat 最终只保留不能从 Provider 推导的声明，或者迁移为 Role placement；不再声称 CLI 是否安装、
登录是否有效、当前容量是多少。

### 7.3 Machine 的终态

Omnigent Host 不能替代整个 OC Machine。`machine://windows-dev` 的 owner/trust/platform/recovery 仍是 OC
Infra 声明；它与 `omnigent://hosts/...` 建立显式映射。Agent execution health 从 Omnigent 读，机器上的
数据库、网络、Storage、DMZ 组件仍由 Infra/Operations 观察。

---

## 8. 四条核心运行流程

### 8.1 人工工作：完全直连 Workbench

```text
用户打开 Cockpit /workbench
→ iframe 中的浏览器直接连接 Omnigent Server 独立 origin
→ 直接选择 Host/Harness/workspace，创建或恢复 Session
→ terminal/chat/files/diff/approval 全部留在 Omnigent
→ Agent 需要业务上下文或写业务事实时调用 OC Contexture MCP
→ 如需纳入 Project/WorkItem 编排，再显式 bind
```

这条线路允许 Hermes、Claude Code、Codex 平级使用。OC App 不接收每次键盘输入，不知道用户切了哪个 tab，
也不因为用户删除 ad-hoc Session 而产生业务事件。

### 8.2 OC 自动创建一个 Session

```text
Prefect flow / OC Agent
→ runtime_session_create(project, workitem, card, role, executor, autonomy, idempotency_key)
→ RuntimeApplication 授权 business refs，读取 authoritative WorkItem policy 与显式 Host↔Machine link
→ 根据 linked Machine 平台编译确定性、强 sandbox 的 session-scoped Agent bundle
→ RuntimeControlProvider multipart 创建“空 Session + 专属 Agent”；Omnigent 在一个 DB transaction 中原子绑定二者
→ Provider 回读 bound Agent metadata 与原始 bundle，逐字节证明 id/version/digest 后才返回
→ OC 原子保存 ManagedSessionBinding + immutable Agent receipt
→ 返回 provider_session_ref；Runner/Workbench 后续直连 Omnigent 启动 Host、发消息和操作现场
```

固定上游的 multipart bundled create 已提供 Session row 与 session-scoped Agent 的单事务原子性，消除了共享
Agent 在 readiness/create/first-turn 之间升级的竞态；但网络 API 仍没有 client idempotency result。OC durable
send fence 保证一个 Intent 最多
发出一次 create；Provider 创建成功而 OC 提交前崩溃时，重试按 intent label 收养既有 Session，Binding 与
Intent 在一个 OC transaction 中提交。若 fence 后仍找不到 Session，结果保持 `unknown` 并等待 reconcile 或
人工裁决，不能再创建一个。这里给出的是可审计 at-most-once + reconcile，不宣称 exactly-once。

### 8.3 自动 Runner 执行 Card

```text
Prefect deployment → claim Card → 读取 OC context/policy
→ Runtime Role 原子创建 empty Session + session-scoped Agent，并完成 pre-start attestation
→ Runner 直连 Omnigent Host launch API，绑定既定 workspace
→ Prefect checkpoint 写入首消息 pre-send fence；Runner 直连 events API 投递任务
→ Omnigent 在 AgentSpec sandbox 内驱动选定 Harness
→ Runner/flow 观察 Session terminal outcome 与 elicitation
→ HITL 时 Prefect suspend；Omnigent 保持原生 pending 状态
→ 回答后 resolve Provider 并 resume Prefect
→ 成功 complete Card，失败/外部等待 block Card
→ WorkItem 仍按 ledger/acceptance 决定是否完成
```

Prefect 是等待/恢复 authority；Omnigent 的 pending request 是现场事实；Cockpit `/next` 只展示一个归一化
待人项。实现必须用稳定 request id 去重，不能让人分别在两个系统批准两次。

HITL 是循环而非一次性分支。每次答案必须与当前 `request_id` 精确匹配；旧答案、另一 Session 的答案和未知
option 均 fail closed。用户若已在 Workbench 直连解决请求，reconciler 只用 synthetic input 恢复 Prefect，
Runner 不重复 resolve。Session snapshot/SSE/items 始终由 Runner 直连 Omnigent，不经 OC App。

固定上游的 event API 没有 client idempotency key。Runner 在发送前持久化 message digest 与
`dispatching` checkpoint；恢复时只接受 transcript 中“唯一一条、正文完全相同”的 user item。响应丢失但 item
已落库可安全收养；checkpoint 已落而 transcript 为空则保持 blocked、禁止自动重投。这牺牲未知窗口内的自动
可用性，换取不重复执行 Card。

用户可以在 Workbench 直接观察、steer 或 interrupt 自动 Session。若动作只改变 Session 现场，OC 不介入；
若要把 Card 从 Mode A 改成人工接手、改变 claim owner 或宣布完成，必须调用 OC Execution/WorkItem 动作。
直接删除了 managed Session 时，Prefect 观察到 gone 后按 policy 重试或 block，reconcile 将 binding 标为 gone。

### 8.4 Resident Hermes

第一轮完全保留现状：

- Provider Home、SOUL、native memory、cron、IM/webhook 和实时事件循环仍归 Resident Hermes；
- Cockpit Action Chat 继续走 AgentRun → Hermes Gateway；
- Hermes 也可以作为普通 Omnigent Harness，但不能因此出现第二个 Resident 身份。

后续若要把 Resident 的单次 run 显示在 Workbench，只能增加 observer/controller adapter；必须先证明 native
session continuation、Home identity、cron 和外部消息无损。Omnigent 不成为新的常驻唤醒 authority。

固定版本源码审计进一步收紧了这条边界：`omnigent hermes` 由 Omnigent daemon runner 启动/重用自己持有的
tmux，`_auto_create_hermes_terminal` 为每个 Session 写独立 `HERMES_HOME` 并启动 `hermes` TUI；cold resume
也会重启进程。其 import API 不支持 Hermes，且 import 的语义是复制 transcript，不是 attach live process。
`external_session_id` 只说明 Omnigent native Harness 如何恢复自己的底层会话，不证明它与 OC Resident 共享
同一个进程、Home 或常驻事件循环。因此当前只允许普通 Hermes Session 进入统一 Workbench；Resident 投影
必须等待公开 observer-only attach seam 和 Resident 侧同一性收据，不能用普通 binding 或字符串关联伪造。

---

## 9. Cockpit PC / 手机前端

### 9.1 产品信息架构

Cockpit 新增一级 `Workbench`，展示官方 Omnigent 完整工作台；Project、WorkItem、Card、Role 页面只增加
“打开相关 Session”的 deep link。Workbench 内部使用 Omnigent 的 session/project 树，不把它伪装成
OC Project 导航；OC 业务页面也不复制 terminal、files 或 transcript UI。

Action Chat 继续是 Resident Hermes 的快速入口。它与 Workbench 并列：一个强调常驻实时响应，一个强调
所有 Host/Session 的完整现场。

### 9.2 技术方案顺序

1. **Pilot 固定为跨 origin iframe**：Cockpit 只注入经过校验的
   `VITE_OMNIGENT_WORKBENCH_URL`，不复制/构建上游 Web，也不代理 API/WS。
2. 提供“独立打开”fallback；第三方 cookie 被浏览器策略限制时，用户仍可在 Omnigent 顶层 origin 登录和
   使用完整工作台。
3. iframe 真实能力不足时，再验证官方 `OmnigentApp` embed；React/runtime 冲突则使用隔离
   micro-frontend，而不是让 OC App 代理流量。
4. 不重写 Omnigent UI；只有公开嵌入 seam 缺少通用能力时才提 upstream PR 或维护极薄 overlay。

当前 iframe 已通过 Cockpit production build、desktop breakpoints 和 390px 宿主导航/直连网络 E2E；
Omnigent 内部 chat/approval/terminal/files/diff 的 390px live gate 仍需真实 Host/Session，不能凭宿主测试宣称完成。

### 9.3 网络与认证

浏览器分别访问 Cockpit origin 与 Omnigent origin；不存在 `/omnigent/api/*` 或 `/omnigent/ws/*` 的
Cockpit 反代。生产推荐 `cockpit.example.com` 与 `runtime.example.com` 这类 same-site 兄弟 HTTPS 子域，
并在 Cockpit CSP `frame-src` 精确允许 runtime origin。生产优先共享 OIDC；如 Omnigent 专用 ingress 使用
trusted header，外缘必须删除浏览器自带同名 header，只允许该 ingress 注入 principal。

OC principal 与 Omnigent user 建立显式映射。Omnigent ACL 控制 Workbench 原生资源；OC Runtime Role
另外校验业务 scope。Host 使用 Omnigent device/OIDC credential，不复用 OC bearer，不把任一系统的 token
注入 prompt 或普通 Session env。

### 9.4 移动端

第一阶段复用响应式 Web Workbench，不立即维护官方 Electron/iOS/Android shell 的品牌 fork。只有推送、
后台保活、系统文件分享等原生能力成为明确需求后，再评估薄品牌包装。

---

## 10. Policy 与安全边界

- Server-wide policy 是不可放宽的底线；OC 自动 Session 编译的 AgentSpec/session policy 只能进一步收紧。
- Mode A 默认强 sandbox、受限 filesystem root、显式 egress、secretless/scoped credential 和 cost ceiling。
- Mode B 可以更宽，但仍受 principal ACL、Host trust zone 和 Server ceiling 约束。
- Windows 当前隔离强度弱于 Linux/macOS；没有额外 sandbox 证据前，Windows 自动任务必须限于低风险范围。
- AgentSpec 是 OC Role/Profile 的一次物化产物，不是 Team authority。用户在 Workbench 修改 runtime 配置不会
  反写 Role/Profile。
- 自动 lane 不再信任共享“部署 Agent”声明。OC 每次从 authoritative WorkItem/Card/Role policy 和 linked
  Machine platform 编译专属 bundle；Provider 用 multipart create 将它与空 Session 原子绑定，并在 Host launch
  和首条消息之前回读原始 bytes、semantic revision、policy revision、harness 与 sandbox。Runner 从 binding
  receipt 再做同样校验。native coding Harness 无法落实 `shell=false` 时必须在编译前拒绝。官方
  `server --agent` 注册路径只保留给人工 Workbench/template 与 registered-agent 兼容 lane，不是自动生产路径。
- Workbench 直接控制并不等于绕过安全：权限和 policy 必须在 Omnigent Server/Runner 执行，而不是依赖
  OC App 处在流量路径上。
- 自动 Runner 的直连凭据属于 Omnigent authority。优先使用可撤销、带 `sessions` scope 的 device grant；
  first-party `omnigent login` grant 只给专用非管理员账号。Runner 可兼容官方 `auth_tokens.json`，但只能按
  精确 Server URL 取值，在官方锁协议下通过公开 `/oauth/token` 续期并 mode-600 原子落盘。OC App 不接收、
  不保存、也不刷新这份凭据。
- Audit 只记录 OC 管理动作和 binding；Omnigent 原生审计/usage 留在 Omnigent。不得把 terminal/prompt 正文
  为了“统一审计”复制进 OC。

---

## 11. 故障与一致性语义

| 场景 | 正确结果 |
|---|---|
| Omnigent Server 不可达 | inventory=`unavailable`，status=`unknown`；OC 业务仍可读，自动 create fail closed |
| Host 断线 | Omnigent 决定 disconnected；OC 不把旧观测伪装成 offline 原因 |
| create 响应丢失 | 按 intent label 收养；找不到则保持 `unknown`，绝不重发或伪造成功 |
| Provider 成功、binding 提交失败 | reconcile 收养有 OC intent tag 的孤儿 Session |
| 用户直删 managed Session | binding=`gone`，Prefect 按 policy retry/block；业务 ledger 保留 |
| OC App 不可达 | Workbench 仍能做 runtime-local 操作；Agent 业务动作失败关闭 |
| Prefect 不可达 | 人工 Workbench 不受影响；自动 flow 不猜测继续 |
| Session terminal 与 Card complete 冲突 | Provider terminal 只是执行事实，Card/WorkItem 仍由 Execution/WorkItem 裁决 |
| snapshot 与 live stream 间有窗口 | 以 provider snapshot 重建，再按稳定 event/request id 去重；不假设无限 replay |

Reconciler 只修复 binding 关系和 orphan，不把全量 Session 定期镜像进 OC。它输出 `fresh/unavailable/gone`
和可审计收据；没有证据时保持 unknown。

---

## 12. 最少上游改造政策

按顺序使用：

1. 官方固定 release/commit、Docker/Host 部署和 branding 配置；
2. 官方 REST/SSE/WS/Python client 与 capability probe；
3. 官方 Agent YAML、policy、MCP 和 Host/Runner；
4. 官方 `OmnigentApp` embed seam；
5. 独立 build overlay；
6. 只有安全或生命周期能力确实无法通过公开 seam 表达时才 fork，并优先 upstream 通用 PR。

当前自动路径不需要 fork：固定版本公开 multipart create 已原子创建 Session 与 session-scoped Agent，公开
Host launch 与 events API 完成其余运行面。仍值得 upstream 的窄增强只有 create/event client idempotency key
与按 intent label 的服务端查询；它们会把 `unknown` 人工 reconcile 窗口变成可自动恢复的 exactly-once-like
体验，但不是当前 pre-start policy 安全成立的前提。

禁止 import Omnigent 私有 Python 模块、直读 SQLite/Postgres 表、复制 `web/src` 到 Cockpit、修改其内部
Runner queue，或让 OC migration 直接写 Omnigent schema。所有上游升级必须重新跑 API/schema/embed diff 和
三条线路的 golden journeys。

---

## 13. 验收性架构不变量

1. 任意 Workbench terminal/chat/file 操作的网络 trace 中不出现 OC App。
2. 任意 Agent 对 Goal/Project/WorkItem/Team 的写入仍只到 OC App。
3. OC Object DB 中不存在 transcript、terminal bytes、文件镜像和 Session live status 副本。
4. 同一个自动创建 intent 在重复请求、超时和进程崩溃后最多得到一个 Provider Session。
5. Activity Panorama 对 Omnigent Host 的运行事实只来自 RuntimeInventoryProvider，并显示 `source/observed_at`。
6. Role placement 是 OC 声明，Harness availability 是 Omnigent 事实；任一侧不满足都不可自动调度。
7. Prefect 重启后自动 flow 可以恢复；Omnigent 重启后 Session 可由 snapshot 重建；两者不冒充彼此 authority。
8. Resident Hermes 的 cron、IM、Action Chat、Home identity 在首轮接入中零变化。

---

## 14. 上游源码证据

- [Omnigent 官方仓库](https://github.com/omnigent-ai/omnigent)
- [本次固定研究 commit](https://github.com/omnigent-ai/omnigent/tree/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e)
- [Agent YAML 规格](https://github.com/omnigent-ai/omnigent/blob/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/docs/AGENT_YAML_SPEC.md)
- [Policy 设计](https://github.com/omnigent-ai/omnigent/blob/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/docs/POLICIES.md)
- [官方 React embed](https://github.com/omnigent-ai/omnigent/blob/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/web/src/embed.tsx)
- [Host integration seam](https://github.com/omnigent-ai/omnigent/blob/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/web/src/lib/host.ts)
- [Python client SDK](https://github.com/omnigent-ai/omnigent/tree/8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e/sdks/python-client)
- [Prefect flow](https://docs.prefect.io/v3/concepts/flows)、
  [deployment](https://docs.prefect.io/v3/concepts/deployments)、
  [interactive workflow](https://docs.prefect.io/v3/advanced/interactive)
- [ACP architecture](https://agentclientprotocol.com/get-started/architecture)
