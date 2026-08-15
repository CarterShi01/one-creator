---
doc: design
title: "自动化 Runner 架构 — Resident 产活 · Brain 持真相 · ACP Driver 消费"
status: current
summary: "目标形态是一套顶层、hand-neutral OC Runner Core：Resident Agent、cron 与 webhook 只向 Brain 产生标准 WorkItem/Card；Runner 按容量领取租约并以隔离 Worker 执行；Hermes、Claude Code、Codex 只作为可插拔 ACP Driver。源码从 Team 物化器抽离，但 oc run、bundle 分发与本机登录态复用契约保持不变。"
canon_ref: workitem-execution
adrs: ["0009", "0010", "0048", "0055", "0077", "0081", "0091", "0094", "0110", "0112"]
last_reconciled: "2026-08-13"
---

# 自动化 Runner 架构

> **本文已与 2026-08-13 实现及核心机部署对齐。** `oc run` 安装仍默认关闭；核心机已由机器主人
> 显式启用Hermes、Claude Code、Codex三个独立Node。启用后由一套顶层 Runner Core
> 执行服务端自动化门禁、容量领取、Worker Pool、续租、durable checkpoint/HITL recovery 与
> worktree 隔离。Hermes 可直接使用；Claude Code/Codex lane 已实现为显式配置的
> ACP/Gateway-v1 adapter，未配置时在领卡前 fail-closed。
>
> WorkItem/Card/DAG/lease 的 current Canon 见
> [`workitem-execution.md`](workitem-execution.md)，当前领取与回写机械见
> [`execution-model.md`](execution-model.md)，已有实现计划见
> [`ocgo-runner-spec-and-plan.md`](../briefs/ocgo-runner-spec-and-plan.md)。
> Cron/Profile 迁移、Runner 心跳自动降级与 Role Execution Placement 的当前契约见
> [`cron-runner-placement.md`](cron-runner-placement.md)。

## 0. 决策摘要

OC 只建设**一套 Runner Core**，不分别建设 Hermes Runner、CC Runner、Codex Runner。
不同执行体只实现 Driver；领取、租约、并发、预算、恢复、HITL 投影和可观测性只实现一次。

Hermes Resident Agent、Runner、Hermes Worker 可以共用同一镜像和私网，但生命周期和职责必须
分离。当前 Compose 已用独立容器落地：

```text
Hermes Resident 容器
└─ Resident Agent / Trigger Producer
     感知 cron、webhook、消息与外部变化
     └─ 创建或唤醒 Brain WorkItem + Card DAG
独立 oc-runner-hermes 容器
├─ OC Runner Supervisor
│    领取、限流、续租、恢复、取消、分配 Worker
└─ Ephemeral Worker Sessions
     ├─ Hermes ACP session — Card A
     ├─ Hermes ACP session — Card B
     └─ ...
```

以后执行体可分散到不同机器，协议与 Brain 不变：

```text
任务生产者                         唯一任务真相
Resident / cron / webhook / 人  ───────▶  Brain
                                             │
                         work_next/context/signal/renew
                                             │
                 ┌───────────────────────────┼──────────────────────────┐
                 ▼                           ▼                          ▼
        OC Runner + Hermes Driver   OC Runner + CC Driver    OC Runner + Codex Driver
                 │                           │                          │
                 ▼                           ▼                          ▼
         Hermes ACP session           CC ACP session           Codex ACP session
```

关键结论：

1. Resident Agent 是**生产者**，不是任务 authority，也不在长期对话中直接承担并发调度。
2. Brain 是 WorkItem、Card/DAG、lease、run event、pending human item 的唯一 authority。
3. Runner Core 是确定性 Supervisor；Driver 只把一次 Card 映射成一次执行体 live run。
4. 一张 Card 对应一个隔离 Worker Session；常驻监听会话不复用为业务执行会话。
5. ACP 管 live agent run，Brain 管业务 Task；两者互不取代。
6. “同容器”是部署选择，不得演变为“同进程状态、同对话上下文、同故障边界”。

## 1. 目标与非目标

### 1.1 目标

- 让 Resident Agent 感知到外部变化后，无需人在 Hermes 内连续输入 `next` 即可推进固定流程。
- 同一 Brain 上的标准 Card 可由 Hermes、Claude Code、Codex 等平级 Hand 消费。
- 支持多任务，但并发有界、工作区隔离、租约可续、重启可恢复。
- 所有待审批与澄清都持久进入 `/next` 与 Cockpit 的同一注意力队列。
- Driver 可替换；新增执行体不复制调度与任务状态机。
- 丢 kick、Runner 重启、Gateway 断线、租约过期时都不会静默丢任务或重复提交。

### 1.2 非目标

- 不让 Resident Agent 的对话历史充当任务队列或执行状态库。
- 不新增第二套 Card/DAG、pending 或本地 durable queue。
- 不让 Brain 直接 spawn 用户机器上的 Agent；保持手侧 pull 拓扑。
- 不模拟键盘操纵面向人的 TUI；执行体必须提供明确的程序化接口，优先 ACP。
- 默认使用每 Card 独立 Git worktree；需要更强隔离的生产动作仍可在 Driver 外叠加容器/sandbox。
- 不把 Provider-local、无业务状态的 cron 强制包装成 WorkItem；只有需要业务审计、DAG、交接、
  重试或 HITL 的流程才必须进入 Brain。

### 1.3 源码归属与分发边界

Runner Core 是一等运行时子系统，源码 authority 已在仓库顶层 `runner/`；它不属于 Team 声明、
Team 编译器、Brain 服务端、Hermes Provider 或 Infra。历史
`team/materialize/client/runner/` 实现已移除，materialize 只保留运输与安装职责。

源码移动**不得改变用户与分发契约**：

```text
repo source:       runner/                         # 新的实现 authority
distribution:      team/materialize + bundle       # 继续负责跨 Hand 运输
CLI:               oc run <verb>                  # 名字和入口不变
installed runtime: ~/.oc/runner/oc_runner.py       # 兼容launcher不变
                   ~/.oc/runner/oc_runner/         # 新的内部package可并存
config:            ~/.oc/runner.yaml              # 配置位置与旧格式兼容
service:           oc-run.service / OC-Run         # systemd / Windows 入口不变
```

目标源码布局：

```text
runner/
├─ README.md
├─ oc_runner/
│  ├─ __init__.py
│  ├─ __main__.py
│  ├─ cli.py                 # `oc run` 动词实现
│  ├─ models.py
│  ├─ driver.py
│  ├─ registry.py
│  ├─ supervisor.py
│  ├─ workspace.py
│  ├─ mcp_client.py
│  ├─ hitl.py
│  ├─ runlog.py
│  └─ drivers/
│     ├─ hermes_acp.py
│     └─ gateway_acp.py      # CC/Codex 共用的显式 Gateway-v1 adapter
├─ service/
└─ config/
```

`distribution/cli/oc` 继续只做薄转发；`team/materialize/compile/_shared/runner_bootstrap.py`
继续把顶层 Runner 制品装进 `~/.oc/runner/`。materialize 可以**打包** Runner，但不能 import Runner
内部业务模块或重新拥有一份副本。Brain 只依赖公开 MCP 契约，Runner 也不 import Brain 私有代码。
现有`oc`执行的`~/.oc/runner/oc_runner.py`保留为兼容launcher，只负责进入新的Python package，避免源码
重排迫使已安装客户端、systemd unit或用户脚本同步改路径。

这条分离保留一个重要终态：用户在任意已经登录 Claude Code 或 Codex、拥有正确项目 workdir 的机器上
执行 `oc join/sync` 与 `oc run install`，即可让该机作为对应 Driver 的 Runner Node，复用**该机器自己的**
登录态和本地仓库；凭证不上传 Brain、不复制到别的 Runner，也不由核心 Hermes 容器冒充。

## 2. 概念与身份

| 概念 | 稳定身份 | 职责 | 不拥有 |
|---|---|---|---|
| Trigger Producer | `producer_id` | 感知事件并幂等地产生业务意图 | Card 状态、lease、执行重试 |
| Resident Agent | Provider 内长期 session/profile | 语义感知、外部交互、选择 Workflow | 自动化队列、并发状态 |
| Brain | principal + project/work unit | WorkItem、Backlog DAG、lease、run event、pending | Agent live session |
| Runner Node | `runner_id` | 声明本机可消费的项目、Driver、容量并监督 Worker | 业务 Task authority |
| Driver Instance | `driver_id` | 把统一执行请求适配到一个 Agent runtime | 领取策略、Card 终态 |
| Worker Session | `execution_id` | 执行一张 Card 的一次 live run | 其他 Card 上下文 |
| Lease Claim | `run_id` | 对一次 Card 写入资格做 fencing | Agent session continuity |

`execution_id` 与 `run_id` 必须区分：

- `run_id` 是 Brain lease 的 fencing token。释放或重新领取后会变化，用来拒绝迟到写入。
- `execution_id` 是执行体 live run 的稳定关联标识，可在等待人工时跨越 lease 释放，用于热恢复。
- 一个 `execution_id` 可以在恢复时绑定新的 `run_id`；任何终态回写仍必须携带**当前** `run_id`。

这个区分解决“ACP session 仍活着，但人回答前 Card lease 不应被无限占用”的矛盾。

## 3. 权威与状态边界

### 3.1 Brain 持有的 durable truth

- WorkItem 与 `autonomy`；
- Work Unit 内 Backlog Card/DAG；
- Card lease 与当前 `run_id`；
- append-only run events 与可恢复 execution checkpoint；
- pending permission/input 及人的答复；
- Card result、summary、handoff 与整体 acceptance。

### 3.2 Runner 本地只允许持有的状态

- 可丢弃的 Driver 连接与进程句柄；
- 当前内存中的 Worker task；
- 本地 runlog 与最近状态缓存；
- 用来唤醒 poll loop 的非持久 kick 信号；
- 项目到本机 workdir 的映射和本机资源限制。

`~/.oc/runner/state.json` 与本地 runlog 都不是恢复 authority。删除它们后，Runner 必须能依据
Brain 的 lease/run checkpoint/pending 重新对账。Driver handle、事件 cursor、HITL request id 若恢复所需，
必须以安全摘要或不透明句柄进入 Brain 的 execution record，而不能只藏在本地文件。

### 3.3 不得出现的第二套真相

- Resident Agent 内存中的“待办列表”；
- Runner 自己的 SQLite Task 表；
- Driver 自己判断的 Card `done/blocked` 状态；
- event bus 中只有消息、没有 WorkItem durable effect 的业务任务；
- 同时把“正在执行”写进 Card status 和 lease。

## 4. 从感知到 WorkItem

### 4.1 Trigger Envelope

Resident、cron、webhook 等生产者先把外部事件归一为一个幂等信封：

```yaml
producer_id: hermes-resident/core
event_id: rss:item:2026-08-12:abc123
idempotency_key: sha256:...
project_ref: project://one-creator
workflow_ref: workflow://daily-intel
occurred_at: 2026-08-12T09:00:00+08:00
payload_ref: inbox://rss/abc123
requested_autonomy: mode-a
```

约束：

- 信封本身不是持久队列；它的 durable effect 是 Brain 中幂等创建或更新的 WorkItem。
- 大载荷不复制进信封，只放受控 `payload_ref` 和安全摘要。
- `idempotency_key` 在 Producer 重试、容器重启、webhook 重投时必须得到同一个业务结果。
- `requested_autonomy` 只是请求；Brain 仍按 Workflow、角色与策略决定是否允许 `mode-a`。

### 4.2 固定 Workflow 优先

重复自动化流程应把 DAG 固定在 Workflow Definition 中：

```text
采集 → 去重 → 分类 → 起草 → 审核 → 发布
```

Trigger 只绑定本次参数，Brain 负责实例化 WorkItem 与 DAG。不要让 Resident Agent 每次从零规划同一
流程。若输入无法预先分类，第一张 Card 可以是低风险 triage；风险分支必须进入明确的人工门。

当前固定入口是 `work_workflow_start(name, run_id, inputs)`：它只接受仓库中校验通过的 `mode-a`
模板，调用者不能提供文件路径、board 或自由 prompt。Hermes cron/webhook 通过薄
`workflow_trigger.py` 调该入口；真正的 `WorkItemService`/Backlog 写入留在挂有 Storage 的 Brain。
这保持了 Provider Custody 边界：Hermes 只挂自己的 Provider Home，不因承担触发职责而获得业务
Storage authority。

### 4.3 Kick 只是降延迟

WorkItem/DAG 落地成功后，Producer 调用 Brain 的 `work_runner_kick(project)` 推进单调水位；Runner 的
idle heartbeat 读到新水位就提前发起 `work_next`。kick 只负责打断 sleep，不携带唯一业务状态，
也不保证 exactly-once。

```text
commit WorkItem/DAG 成功
  ├─ best-effort kick ──▶ Runner 立刻 poll
  └─ kick 丢失 ────────▶ 正常 poll/backoff 最终仍会发现 Card
```

不为此先建设一套新的 durable message bus。

## 5. 自动化资格与领取协议

自动领取必须是确定性合取，不得询问模型“你觉得这张卡能否自动做”。门禁分两层。

### 5.1 Runner 本地 preflight（调用 `work_next` 之前）

```text
runner.enabled
AND Driver health = ready
AND project 显式配置且 workdir 存在
AND lane 有空闲 slot
AND 本机预算未超
AND workspace/sandbox policy 可满足
```

本地 preflight 失败时不应先领取再 blocked；Runner 根本不请求这条 lane 的新 Card，并通过 runner
health 投影说明原因。

### 5.2 Brain 权威门禁（发 lease 之前）

```text
WorkItem.status = active
AND WorkItem.autonomy = mode-a
AND Card 由 DAG 现算为 ready
AND Card.assignee 对应 hand/executor 与请求 lane 一致
AND owner/visibility 允许当前 principal
AND WorkItem.execution_policy 允许该 Hand/Role
AND 服务端 unattended policy 允许
AND 没有未解决的 pending/acceptance gate
```

当前领取调用为：

```text
work_next(
  project=...,
  executor="hermes",
  automated=true,
  runner_id="runner-core-01",
  limit=<当前空闲 slot 数>,
)
```

其中：

- `automated=true` 只选择更严格的自动化候选集，不能扩大调用者权限。
- `capabilities` 尚未是当前 API 参数；今后若增加也只能收窄路由，不能由 Runner 自报扩权。
- `limit` 必须在 Brain **发 lease 之前**生效，避免 Runner 只有一个 slot 却一次租走整批 Card。
- 自有鲜活 lease 在`limit`截断前排到新 Card 之前，保证重启先接回旧 execution。
- 人工 `/work` 使用 `automated=false`，仍可领取 `mode-b`，两者不能共用含糊默认值。

实现位于 `brain-mcp/domains/work/runner_policy.py` 与 `usecases/pull_next.py`：
`automated=true` 只放行 active + `mode-a`，并校验非空 `allowed_hand_refs`；policy authority
不可读时返回空。`limit` 在 `split_and_acquire_multi` 前截断，Runner 只按当前空闲 slot 请求容量。

## 6. Runner Core

Runner Core 是 hand-neutral 的确定性 Supervisor，包含以下模块：

```text
Runner Core
├─ Config / Node Identity
├─ Brain MCP Client
├─ Poller + Wakeup
├─ Eligibility Preflight
├─ Capacity Scheduler
├─ Lease Manager
├─ Worker Supervisor
├─ Driver Registry
├─ HITL / Resume Reconciler
├─ Workspace Manager
└─ Runlog / Health / Metrics
```

### 6.1 主循环

```python
while running:
    reconcile_existing_executions()
    renew_live_leases()

    for lane in ready_lanes():
        slots = available_slots(lane)
        if slots <= 0:
            continue
        cards = brain.work_next(
            executor=lane.executor,
            automated=True,
            runner_id=runner_id,
            limit=slots,
        )
        for card in cards:
            supervisor.start_worker(lane, card)

    wait(kick_or_next_deadline)
```

三条纪律：

1. 只有 Supervisor 领取和续租，Worker 不各自扫描全局队列。
2. 没有 slot 就不领卡，不做隐藏 prefetch。
3. 监听循环永不等待某个 Card 执行完成；Worker 完成通过内部事件回到 Supervisor。

### 6.2 Driver Registry

当前实现已经注册表化：

```python
DRIVERS = {
    "hermes-acp": ModuleDriver(hermes_acp),
    "claude-code-acp": GatewayAcpDriver("claude-code"),
    "codex-acp": GatewayAcpDriver("codex"),
}
```

当前每个 Runner Node 配置一个选中 Driver；不同机器运行同一份 Runner Core，各自选
本机可用的 Driver。今后若增加同 Node 多 lane，也只能扩展配置/调度层，不能变成三套 Runner 代码。

## 7. Driver 契约

Driver 只负责执行体适配，不直接决定 Card 的领取、终态、重试或审批策略。

### 7.1 描述符

```python
DriverDescriptor(
    name="hermes-acp",
    executor="hermes",
    protocol="acp",
    capabilities={"observe", "permission", "input", "resume", "cancel"},
)
```

### 7.2 当前最小接口

```python
class RunnerDriver:
    descriptor: DriverDescriptor
    def configured(config) -> bool: ...
    def health(config) -> DriverHealth: ...
    def run(card, context, config, mcp) -> NormalizedOutcome: ...
```

当前`run()`是一次 Card 的组合边界；Hermes adapter 内部再做 start/observe/cancel/recover。
下列值对象已在`models.py`固化为后续拆分接缝；当前adapter仍由组合`run()`内部使用等价字段：

- `ExecutionRequest`：Card identity、当前 `run_id`、编译后的 context、workspace、Role/profile、
  tool/sandbox policy、execution metadata。
- `ExecutionHandle`：Driver 私有但可安全持久化的不透明句柄，如 Gateway run id、ACP session id。
- `EventBatch`：cursor + 归一事件；observe 必须支持重放或幂等去重。
- `RecoverResult`：`attached | gone | terminal | incompatible`，Runner 据此选择热接回或冷启动。

### 7.3 统一事件词汇

Runner Core只理解最小闭集：

| 事件 | Runner 行为 |
|---|---|
| `progress` / `output` / `tool` | 写本机 runlog；不把全量事件复制进 Brain |
| `permission.requested` | 持久投影 pending，释放 Worker slot，进入可恢复等待 |
| `input.requested` | 同上，要求人给文本 |
| `completed` | 当前 lease 验证后 `work_signal(done)` |
| `failed` | 按策略 `work_signal(failed|blocked)` |
| `cancelled` | 记录取消，不提交迟到结果 |

ACP 的 `session/request_permission` 和 options 原样进入 Brain pending shape；Driver 不自行发明另一套
approval 协议。Hermes Gateway `/v1/runs` 是 Hermes Driver 的 transport adapter，不等于所有 ACP
执行体都必须实现 Hermes 私有 HTTP 形状。CC/Codex 若暴露标准 ACP，只增加 transport/Driver。

### 7.4 Brain 回写只属于 Core

Driver只返回归一 outcome/HITL request；`cli._finalize_outcome()`统一调用`work_signal`，
`Supervisor`统一调用`work_alive/work_renew`并通过cancel event通知Driver停止。Hermes与
CC/Codex Gateway adapter不各复制一份Brain mutation协议。

## 8. 多任务与执行隔离

### 8.1 有界 Worker Pool

推荐默认值：

```yaml
workers:
  global: 2
  per_project: 1
  lease_renew_seconds: 300
  cancel_check_seconds: 10
projects:
  one-creator:
    workdir: /workspace/one-creator
    concurrency: 1
```

并发限制按最小可用额度合取：

```text
available = min(
  global free slots,
  driver free slots,
  project free slots,
  workspace/sandbox capacity,
  budget allowance
)
```

默认同一项目并发为 1。只有 Workspace Manager 能为每张 Card 提供独立 worktree/container，并且 DAG
不存在依赖、资源键不冲突时，才允许同项目并行。

### 8.2 一卡一会话

- 每张 Card 独立 prompt/context、Driver handle、runlog、超时和取消通道。
- Resident 的长期 session 不注入 Card 完整上下文，也不作为 Worker Session 使用。
- Worker A 的输出不能进入 Worker B，除非先经 Brain Card mailbox/依赖上下文成为显式交接。
- Worker等待人工时必须释放计算 slot；是否保留外部 live session 由Driver能力决定。

### 8.3 公平与背压

- Runner只在有slot时向Brain领取，Brain按现有ready顺序派发；不在本地复制优先级。
- 多项目采用轮询或有限批次，避免一个高流量项目长期饿死其他项目。
- Driver unhealthy、预算耗尽、sandbox不足时该lane停止领取；其他lane继续工作。
- 达到pending human上限时停止产生更多同类等待，防止无人查看时无限堆积外部session。

## 9. Lease、心跳与 fencing

当前 lease 默认45分钟，而Hermes run默认最长60分钟；`work_alive`/`verify`只读不续租。已新增显式：

```text
work_renew(task_id, board, run_id, runner_id)
```

服务端只在以下条件同时满足时延长：

- 当前认证 principal/runner 仍是holder；
- `run_id` 与lease一致；
- `runner_id` 与领卡时 holder 完全一致。

Runner 按`workers.lease_renew_seconds`(默认300s)续租。权威拒绝立即 cancel；传输异常连续3次
则 cancel，不能赌一个已失去写资格的Agent继续产生可提交结果。

```text
renew ok=false / work_alive=false
  → Driver.cancel(best effort)
  → Worker退出
  → 不调用done
  → Brain现有lease/TTL决定后续能否重新领取
```

`verify`继续保持只读；不能把任何观察调用偷偷变成续租。续租是Supervisor显式表达“我仍在监督这次执行”。

## 10. HITL 与 durable resume

### 10.1 等待人工

```text
Driver permission/input event
  → Runner checkpoint(execution_id, handle, cursor)
  → work_signal(blocked, question/options/resume)
  → Brain持久pending，Card释放lease
  → Worker释放slot；Driver live run可挂起但不再占业务lease
```

人的回答永远先经 `work_respond` 持久追加到 Card `NOTES`。请求由持 lease 的 Runner 追加，回答由
认证控制面在 Card 已 blocked 后追加；两条写路径都不恢复通用自由 comment 写面。Hermes Gateway 可由
Brain做best-effort热relay，
但这只是加速路径；CC/Codex Driver可能在用户机器上，Brain未必能直连，所以正确性不能依赖Brain主动
连接执行体。

### 10.2 回答后的统一恢复

```text
pending resolved + Card unblocked
  → best-effort kick
  → Runner重新领取Card，得到新run_id
  → 查execution checkpoint
       ├─ Driver recover=attached
       │    → 如尚未relay则respond(answer)
       │    → 从持久cursor继续observe
       └─ live run gone/incompatible
            → 以包含人类答复的work_context冷启动新execution
  → 终态用新的run_id回写
```

热恢复与冷恢复必须产生同一个业务语义；区别只在是否复用live run。重复answer、重复kick、重复observe
均通过 `request_id + execution_id + event cursor` 幂等。任何一个Driver不支持recover时，冷恢复仍是标准兜底。

### 10.3 防止双跑

- pending answer不会直接创建第二个live run；先由Runner在新lease下执行recover。
- 热run已完成但Runner尚未attach时，recover返回terminal，Runner读取终态事件后正常回写。
- 热run仍在继续时禁止再start；只有明确`gone/incompatible`才冷启动。
- 旧lease上的迟到终态由Brain fencing拒绝。

## 11. 重启、断线与对账

Runner启动时先用`work_executions(runner_id)`读取未终结检查点并记对账结果。恢复不绕过
正常领租约路径：随后`work_next`在容量截断前优先排序本`principal/runner_id`已持有的
鲜活lease，用原`run_id`接回同一Card。Worker查checkpoint后执行：

1. `running/recovering`：Gateway handle存在就attach并从cursor续observe；只有404才冷启动。
2. `waiting_human`：Card未解阻时不会被领取；答复持久化并unblock后才重领。
3. `terminal + terminal_outcome`：只重试`work_signal`，禁止重跑Driver造成外部副作用。
4. lease或alive被取代：Supervisor通知Driver cancel，旧结果仍会被run-id fence拒绝；Runner 启动对账
   会把已无鲜活 lease 的 `starting/running/recovering` execution 精确收敛为 `lost`。

Brain的`oc.db`已把execution checkpoint作为run-plane数据保存，字段包含：

```yaml
execution_id: exec_...
board: one-creator/wi_...
card_id: t_...
executor: hermes
driver: hermes-acp
runner_id: runner-core-01
claim_run_id: 123456
state: starting|running|waiting_human|recovering|terminal
external_handle: {gateway_run_id: run_...}
cursor: "42"
pending_request_id: ap_...
started_at: ...
updated_at: ...
```

它是Run/attempt真相，不是第二套Task状态：Card是否ready/blocked/done仍只由Backlog决定，在飞写资格仍只
由lease决定。execution record只回答“这个外部Agent run如何恢复”。

进程内只保留通知去重；执行恢复不再依赖`seen={(card_id, run_id)}`。

## 12. 取消、超时与重试

| 情况 | 行为 |
|---|---|
| 人取消Card | Brain释放lease；Supervisor发现`alive=false`并调用Driver cancel |
| Worker超时 | cancel Driver；按策略blocked/failed；保留安全摘要 |
| Driver暂时不可达 | 不领新卡；已有run进入reconcile/backoff，不立刻复制执行 |
| Runner进程崩溃 | lease TTL回收；重启后按checkpoint recover |
| Driver明确业务失败 | `work_signal(failed|blocked)`，不由Runner无限重试 |
| 启动前基础设施失败 | preflight时不领卡；执行准备后失败则明确blocked，不隐式无限重试 |
| lease丢失 | 立即停止，绝不提交旧结果 |

重试策略必须按错误类别确定，不让LLM自由判断次数。所有重试带`execution_id/attempt_no`，外部副作用
必须使用业务幂等键；无法幂等的发布、付款、生产部署等操作必须有人审批或由专用确定性执行器完成。

## 13. 配置模型与兼容

当前 v2 配置保持“一个Node选一个Driver”，但所有Node使用同一份Core：

```yaml
version: 2
enabled: false
runner_id: hermes-core-01

projects:
  one-creator:
    workdir: /workspace/one-creator
    concurrency: 1

engine: hermes
driver: hermes-acp
mode: execute
max_cards_per_poll: 2

poll:
  idle_seconds: 30
  max_backoff_seconds: 300

workers:
  global: 2
  per_project: 1
  lease_renew_seconds: 300
  cancel_check_seconds: 10
  shutdown_grace_seconds: 30

workspace:
  isolation: worktree
  root: ~/.oc/workspaces
  allow_dirty_source: false
  allow_shared: false

gateway:
  url: http://127.0.0.1:8643
  toolsets: [safe-default]
  max_run_seconds: 3600

drivers:
  claude-code-acp:
    enabled: false
    transport: gateway-v1
    gateway: {url: ""}
  codex-acp:
    enabled: false
    transport: gateway-v1
    gateway: {url: ""}

limits:
  weekly_session_minutes: 600
  max_pending_human: 10

runlog:
  dir: ~/.oc/runlogs
  keep_days: 30
  push: false
```

兼容策略：

> **2026-08-12 实现订正：**下列前两条是迁移时的过程措辞。当前旧`driver/engine/gateway`
> 形状仍可读；`workers.global/per_project`已是真实并发度，`max_cards_per_poll`只是
> 每轮批量额外上限，不再等待引入 Worker Pool。

- 旧`driver/engine/gateway`配置编译成一个lane，不要求现有用户立刻迁移。
- `workers.global/per_project`是真实并发度；`max_cards_per_poll`只是每轮批量额外上限。
- `enabled:false`继续默认；安装Runner不等于授权自动执行。
- token/密钥继续进0600 env或secret store，不落普通YAML和runlog。
- 项目没有明确workdir时在领卡前停止该lane，而不是在当前目录猜测执行。

机器选择也是配置的一部分，而不是Brain替用户搬运登录态。用户在哪台已登录机器上启用哪条lane，
哪台机器就只声明并消费相应executor：

```text
Hermes核心机: oc run install + hermes-acp lane
CC开发机:     oc run install + claude-code-acp lane（复用该机Claude登录态）
Codex开发机:  oc run install + codex-acp lane（复用该机Codex登录态）
```

同一个 `oc run` 命令与配置模型覆盖三种机器；差异只在 Driver、能力、workdir 与本机secret。不得为
CC/Codex另造第二套安装命令，也不得把凭证纳入bundle。

## 14. 安全边界

1. **认证与授权：**Runner使用Brain颁发的principal token；`runner_id/capabilities`不构成授权。
2. **自动化门禁：**只有`mode-a`进入无人值守lane；默认缺省与`mode-b`都留给人。
3. **工具最小化：**Brain把WorkItem autonomy、Card风险与意图编译为逐Card tool policy；机器lane
   白名单仍是上限。Runner把收窄结果映射到Claude原生tool参数、Codex sandbox与Hermes Gateway
   toolsets；Driver不能表达的维度必须在execution receipt中明确degradation，不得静默放宽。
4. **工作区隔离：**无人值守代码修改必须使用sandbox、容器或独立worktree；profile不是文件沙箱。
5. **高风险动作：**外部发布、生产部署、消费资金、删除数据、权限/secret变更必须产生明确permission。
6. **数据驻留：**完整ACP事件默认只在本机runlog；Brain只存恢复句柄、安全摘要和业务交接。
7. **失败关闭：**lease、policy、workdir、Driver health、身份任何一项不确定时都不领取或停止写入。

## 15. 部署拓扑

### 15.1 当前落地：同部署镜像/私网、独立 Compose 服务

`docker-compose.yml` 中运行：

- `hermes-agent` Resident Agent/Gateway；
- `oc-runner-hermes` Runner Supervisor；
- 由Driver创建的临时Worker Session。

二者复用同一镜像与 `hermes-net` 私网，但不是同一进程/容器。Runner Home、配置、runlog/worktree
单独挂载，默认配置不存在/`enabled:false`时不领卡。桌面机器仍使用既有 systemd/Windows 服务模板。

### 15.2 分布式Runner Node

```text
核心机：Brain + Hermes Resident/Runner
开发机A：OC Runner + Claude Code ACP Driver
开发机B：OC Runner + Codex ACP Driver
```

所有Node经同一Brain pull；Brain不需要知道它们是容器、桌面机还是远端主机，只看认证principal、
`runner_id`、executor、project scope、health与capacity。

## 16. 可观测性

### 16.1 Brain/Cockpit投影

- Runner node：`work_runner_heartbeat/nodes` 已接 last_seen、Driver health、项目范围、总/活跃slot与renew error；
- Cockpit：系统状态弹层已展示在线节点、slot使用与异常数量；
- Card execution：runner/driver/execution id、阶段、耗时、lease剩余时间；
- 异常：offline、budget exceeded、renew failure、workspace unavailable、recovery failed；
- HITL：pending种类、等待时长、来源Driver、是否可热恢复；
- 汇总：claim latency、执行时长、失败率、重试次数、冷热恢复成功率。

### 16.2 本地诊断

`oc run status/logs`继续存在，展示配置解析、Driver probe、本机slot、最近run与runlog路径。本地状态只能做
诊断缓存；Cockpit不能依赖SSH读取某台机器的`state.json`来判断业务真相。

## 17. 当前基线与差距

| 能力 | 当前事实（2026-08-13） | 剩余动作 |
|---|---|---|
| 源码归属 | 顶层`runner/`是唯一实现；materialize只打包/安装 | 无 |
| `oc run`分发 | CLI、bundle、`~/.oc/runner`、systemd/Windows保持兼容；核心机已原位升级安装 | 其他OS/机器随实际启用验证 |
| Runner Core | Registry + Supervisor + bounded Worker Pool；Core统一Brain终态/HITL回写 | 无；持续积累生产回执 |
| Brain协议 | automated policy/limit/renew/checkpoint/reconcile均已注册到Hand面；真实Card已完成checkpoint/ack | 无；持续积累生产回执 |
| Execution placement | Role 原生 Hand + 显式 `fallback_hands` 与 Runner presence 在服务端合取；preferred/allowed seat、project、health、capacity、owned lease 均已覆盖 | 继续积累跨机故障回执 |
| Workflow producer | `work_workflow_start` 在 Brain 内幂等落 mode-a WorkItem/DAG 并 kick；稳定 run id 在模板漂移后验证 owner/project/workflow 并复用旧 DAG；六条核心机业务 cron（含 reflux）均为固定模板薄触发器 | 无 |
| Hermes Driver | start/observe/cancel/recover并只返回归一outcome；Gateway run 已完成长跑/cursor/终态与 worktree 绑定回执 | 无；持续积累生产回执 |
| HITL | Brain以 Card NOTES 持久 pending+answer；Runner在投影前保存 `pending_outcome`，投影瞬断只重交、不重跑 Driver；可热attach，404时冷启动 | 无；R4 热冷等价路径已在线覆盖 |
| Driver插件 | Hermes/Gateway ACP + CC print/Codex exec程序化JSON Driver；Codex自动Card与CC真实登录态回显均成功；Codex claim 前验证真实 sandbox 可启动 | 继续积累真实负载回执 |
| 多任务 | 默认global=2、per-project=1；无slot不领卡 | 按真实负载调参 |
| Autonomy | Brain租约前只放active `mode-a`并校验allowed hand | 无 |
| Lease | Supervisor显式renew；拒绝即通知Driver取消；alive由Supervisor轮询；生产TTL下已续租10次、跨首次到期点 | 无 |
| 重启恢复 | `runner_execution`持久handle/cursor/attempt/answer；启动对账会关闭无 lease 的 stale execution；Codex在进程重启后按同execution恢复并完成 | 无 |
| 工作区 | 默认每Card detached worktree；脏源/共享目录fail-closed；Gateway拒绝不可见workspace并绑定terminal/file tools | 无；用户明确排除额外容器级隔离 |
| 服务 | Compose `oc-runner-hermes`及systemd `oc-run@claude/codex`均已启用并上报在线Node；Windows模板保留 | 持续观察 |

离线守卫覆盖 Runner、checkpoint、派发、node/claim/workspace、Workflow producer/graph 与逐Card
tool policy；2026-08-13 的 Brain selftest、roster校验及10份Workflow校验均通过。Runner全轴最新结果是
17 pass / 1 fail / 0 skip；唯一失败来自Claude官方订阅周额度429，细节按§19披露。

## 18. 实施顺序

以下 M0a-M5 已于 2026-08-12 按顺序落地；保留清单作为代码审计索引，不再表示待办。

### M0a：源码抽离（✅）

- 把`team/materialize/client/runner/`实现移动到顶层`runner/oc_runner/`；
- `distribution/cli/oc` 的 `oc run` 产品入口保持不变（旧 Team 路径保留兼容 shim）；
- bundle与`runner_bootstrap`改从顶层Runner取制品，安装结果仍保留`~/.oc/runner/oc_runner.py`兼容launcher；
- 保持`runner.yaml`、`runner.env`、systemd/Windows服务名和默认`enabled:false`；
- 不改Runner行为、不改Brain协议、不在同一提交引入并发；
- 对旧新bundle做安装产物对比，现有30项测试必须全绿。

### M0b：不改变行为的抽象整理（✅）

- 定义Driver descriptor/interface与registry；
- 以兼容adapter包住现有`hermes_acp.run()`；
- Core不再按Driver名称写`if hermes`；
- 保持单Driver、串行、默认关闭，现有30项测试必须全绿。

### M1：生产门禁（✅）

- `work_next`增加`automated + limit + runner_id`；
- Brain在lease前校验`mode-a`和execution policy；
- 本地preflight失败不领取；
- 修正“领取整批、只执行一张”的容量泄漏。

### M2：租约与Supervisor（✅）

- 增加`work_renew`；
- 把heartbeat/cancel从Driver上提；
- 引入Supervisor事件循环与Worker Pool；
- 默认global=2、per-project=1；同项目仍保持串行。

### M3：durable execution（✅）

- Brain保存execution checkpoint/cursor/handle；
- Runner启动reconcile；
- 完成HITL热attach与冷启动；
- 删除进程生命周期`seen`作为恢复机制。

### M4：工作区与风险扩大（✅ baseline）

- Workspace Manager、独立worktree与per-project调度锁；
- Driver/toolset级策略与pending上限；
- 先开放只读/分类/草稿Workflow，再开放代码修改。

### M5：新增执行体（✅ configurable adapter）

- Claude Code/Codex既可用`gateway-v1` ACP adapter，也可分别用官方稳定的
  `claude -p --output-format stream-json` / `codex exec --json` 本机登录态Driver；
- 未配置或具体ACP adapter不可达时在领卡前fail-closed；
- 新增Driver不得修改Brain Task模型或复制Runner Core。

## 19. 验收与故障演练

最低验收矩阵：

| 场景 | 必须结果 |
|---|---|
| Resident重复投同一event | 只有一个WorkItem/Workflow实例 |
| `mode-b` Hermes Card | 自动Runner永不取得lease |
| 1个slot、10张ready Card | 只领取1张，不预占其余9张 |
| 两个Runner竞争同一卡 | 只有一个有效`run_id` |
| 执行超过45分钟 | 显式renew后可正常提交 |
| lease被取消/取代 | Worker停止，旧结果写入被拒 |
| Runner执行中重启 | 依据Brain checkpoint attach或冷恢复，不静默丢失 |
| approval后live run仍在 | 新lease下attach并继续observe |
| approval后live run已死 | 人的答复仍在context中，冷启动继续 |
| kick丢失 | poll兜底最终执行 |
| 同项目两张代码卡 | 无隔离时串行；有独立worktree才并行 |
| Hermes Driver离线 | 不领取新卡；其他健康Driver lane不受影响 |
| CC/Codex Driver未配置 | 领卡前明确unavailable，不回落模拟TUI |
| 源码迁到顶层Runner | `oc run`命令、bundle内容语义、安装路径、服务名与旧配置仍兼容 |
| 在CC/Codex机器启用lane | 只读取该机自己的登录态与workdir，Brain/bundle均不接触凭证 |

### 2026-08-12 核心机首轮在线回执

- `oc-runner-hermes`、`oc-run@claude`、`oc-run@codex`三个Node启用并经Brain心跳投影在线；kick水位可唤醒，poll仍兜底。
- Codex Node领取受`hand://codex-core`限制的mode-a WorkItem，子卡与root各形成独立execution/session，均到`terminal`；
  root执行中重启Node后按原execution/session恢复，WorkItem最终写入Artifact Index并正式转`accepted`。
- 两个Card worktree均保持clean；Brain接受终态后清除了`terminal_outcome`重交缓存，保留session/workspace证据。
- 线上发现并修复Backlog迁移后的上下文适配缺口：`work_context.context`现在由DESCRIPTION、INHERITED、NOTES
  编译；Runner同时保留对旧`body/sections`返回形状的滚动升级回退，FINDING/ACCEPTANCE不进入agent prompt。
- Claude Code `claude-code-print`在宿主现有官方登录态下真实返回精确结果并捕获session；Codex同类直接冒烟与自动卡均成功。
- 本段是首轮历史回执；当时未跑的矩阵已在下一段补齐，不能继续当作当前缺口。

### 2026-08-13 Runner 轴在线回归

- R0-R8、R10、R11 与R12在生产 Brain/Storage全过；R10证明六条cron wrapper（含reflux）与Provider
  运行态一致，同一 ISO week
  重放只返回一个 mode-a Workflow WorkItem；R11 证明 Role 原生层、Hermes fallback、owned lease
  recovery 与 preferred seat 均按服务端 placement 生效；
- 精确板领取已修为“Project owner 过滤后再收窄 exact board”，不再把 `project/unit` 当 Project slug；
- R9 首轮暴露的 HITL 写面漂移已修：pending request/answer 新写只走 lease-fenced/control-fenced NOTES，
  旧 comment 仅作迁移读兼容；Runner 在投影前持久 pending outcome，投影失败只重交，不重跑 Driver；
- 核心机完整 Runner 制品已通过 materialize bootstrap 原位升级，Claude/Codex 项目 workdir 统一指向
  默认 checkout；新版启动对账已把一条无租约但遗留 `running` 的 execution 收敛为 `lost`。
- R9 终验已由在线 `core-codex-login-01` 自主 claim 并在 checkpoint worktree 写出唯一 marker。Ubuntu
  24.04 的 AppArmor userns 限制以 Codex 原生二进制专用 profile 修复；`codex-exec` 同时新增领卡前
  `codex sandbox` 零模型 preflight，sandbox 不可用时 Node 先报 blocked，不再消费 Card。
- R5A用生产TTL=2700秒持续3083秒、renew 10次并跨过首次到期点；R5B证明lease取代后旧run-id
  被fencing，R5C证明正式Codex Node重启后沿同execution恢复。Hermes Gateway长跑、cursor/终态、
  不可见workspace fail-closed及terminal/file tools工作目录绑定均已通过。
- F3真实并发中，Claude、Codex、Hermes三个正式Node同时达到`active=1`，各有独立execution/worktree。
  精确终止Codex Worker后该lane诚实blocked且无marker；Hermes独立done并写marker；三Node最终均恢复
  `active=0, health=ok, renew_errors=0`。Claude官方订阅返回周额度429（重置2026-08-16 07:00
  Asia/Shanghai），所以该lane诚实blocked且无marker；这是最新完整回执唯一未通过项，额度恢复后只重跑F3。
- 逐Card tool policy已由Brain编译并进入durable execution receipt；R12在线证明Codex read-only Card
  映射为`read-only/false/false`，写入被拒且marker不存在。`oc-reflux-reflect`也已恢复为active no-agent
  Workflow producer，同周期幂等且空队列为受控no-op。

## 20. 被拒绝的替代方案

### Resident Agent在长期对话中直接监听并执行全部任务

单任务演示最短，但多任务后会把并发、租约、重试、恢复和上下文隔离藏进prompt与内存，最终仍长出
一套不可观测Runner。保留Resident作为Producer，执行交给Supervisor与临时Worker。

### 每种Hand各写一套Runner

会复制Brain协议、HITL、预算、租约与恢复，并让行为随Driver漂移。只允许同一Core的不同部署实例，
不允许不同代码体系。

### Brain push并远程spawn执行体

Brain无法天然拥有用户机器的凭证、cwd、repo与沙箱；网络分区下也更难恢复。保持Node主动pull，kick只降延迟。

### 本地持久队列承接Resident事件

它会与Brain WorkItem/DAG形成两套任务真相。Producer必须先幂等落Brain；本地只留可丢kick。

### 自动操作Claude Code/Codex交互式TUI

TUI不是稳定程序化协议，也扩大合规与工程风险。只接官方/明确的程序化接口；本架构首选ACP。

## 21. 维护不变量

1. 只有Brain能决定一张Card是否可自动领取并发lease。
2. Resident只产活；Runner只调度；Driver只适配；Worker只执行当前Card。
3. Card/DAG不进入ACP，Agent session状态不进入Backlog正文。
4. 没有slot不领卡；没有lease不写卡；lease丢失立即停手。
5. 一卡一session；多卡绝不共享长期对话上下文。
6. HITL答复先持久化，热relay只是加速，冷恢复必须恒可用。
7. 本地状态全部可丢；删除Runner机器不能损坏OC业务真相。
8. 新增执行体只新增Driver，不新增Runner协议或Task状态机。
9. 同容器不等于同职责；部署可以合并，控制边界不能合并。
10. 源码归属与分发位置分离；顶层Runner是实现authority，Team materialize只负责运输。
11. `oc run`、`~/.oc/runner`与本机登录态复用是稳定产品契约，不随源码目录重排而改变。
12. 代码事实与本文不一致时，先以代码为准，并在同一变更中刷新本文与`last_reconciled`。
13. 外部终态先持久化再收卡；Brain成功接受终态后必须清除待重交payload，保留其余执行证据。

---
*维护：Runner Core、Driver契约、自动领取门禁、lease续期或durable resume发生变化时，就地更新本章；
离线实现与生产启用分开陈述，在线故障演练未完成时必须继续在§17/§19披露。*
