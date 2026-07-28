---
doc: design
title: "Task Plane — A2A-native 工作资源 · Brain MCP 运行入口 · 平级 Agent + 可选协调 · 多 backend"
status: current
summary: "WorkItem 是人分辨率的粗粒度工作对象,A2A Task 是其 wire/storage 表示;它接合 Goal/Project 与 Team/Infra:A2A 1.0 核心不改、OC extension 只放引用与管理语义;Brain MCP 承载统一 Task API 与 Store,无主自做/平级委派/Hermes 编排三模式并存"
canon: task-plane
adrs: ["0077", "0072", "0068", "0034", "0010"]
last_reconciled: "2026-07-29"
---

# Task Plane

> **状态:P0-P8 已实施到 direct/peer + Hermes adapter + Cockpit tasks-first + Task receipts,尚未部署到生产实例。**
> backend 写路径仅由显式 opt-in 的 orchestrator/housekeeping 持有;当前生产仍以 Hermes Kanban Task/Card + Brain MCP `work_*` +
> Cockpit `RunProjection` 运行。

## 0. 一页结论

- **WorkItem(工作项)是第五个管理域的人读名**,回答“现在具体要完成什么”;A2A Task 是它的协议表示。
- **A2A 1.0 是规范核心**;OC 不复制或改写 Task schema/state enum。
- **Brain MCP 是唯一运行入口**;Task Plane 不是新服务。
- **系统默认平级、协调按需**;Hermes Agent/Coordinator/Kanban 是三个身份。
- **Task 单向引用 Goal/Project/Team/Infra**,其它域不保存反向 Task 列表。
- **backend port 归 Task、provider 归 Infra、adapter 归 Brain MCP**。
- **Cockpit“运行”展示 WorkItem**,Run 与 HermesCard 退为执行细节。

## 1. 五个管理域

五域不是一张大 `resources` 表,而是五个各自拥有真相的 bounded context:

| 域 | 问句 | 真相性质 | Task 关联 |
|---|---|---|---|
| Goal(含 Area) | 为什么做、成功/健康是什么 | 慢变声明 | `goalRefs[]` |
| Project | 工作归属哪里、上下文边界在哪 | 慢变声明 + 项目运行态 | `projectRef` |
| Task | 当前具体要完成什么 | 快变有状态资源 | A2A Task authority |
| Team | 谁能做、具有什么能力 | AgentCard/资源声明 | `assignedAgentRef/coordinatorRef` |
| Infra | 靠什么运行、从哪里操作 | Machine/Hand/provider/健康/容量 | `backendRef`;Attempt `handRef` |

关系只有一个方向:

```text
Goal → Project → Task → Artifact / Record / Memory candidate
                    ├─ Team:assigned/coordinated by Agent
                    └─ Infra:Attempt runs on Hand;optional backend/native surface
```

### 1.1 为什么没有反向 `tasks[]`

Task 数量与状态高频变化。若 Goal/Project/Team/Infra 各自回写 Task 引用,一次创建会变成五处
事务,失败后只能靠 reconcile 猜。故:

1. Task 保存稳定 URI 外键;
2. Brain MCP 查询时按 scope join;
3. Cockpit 只消费已裁剪投影;
4. 反向计数/列表是派生 read-model,不是源字段。

### 1.2 Memory/Records 为什么不算第六、第七域

Records 是发生过什么的证据索引;Memory 是影响未来编译的精选沉淀。它们横切所有五域,
不是与 Goal/Task 平级的工作分配对象。

## 2. A2A 规范核心

### 2.1 采用版本

协议语义锁在 A2A `1.0`(wire 只协商 major.minor)。实现阶段必须 pin 官方 proto/SDK 的确切
release 并记录 hash;生成类型不得手编。

### 2.2 原样采用的对象

```text
Task       id · contextId · status · artifacts · history · metadata
TaskStatus state · message? · timestamp?
Message    messageId · contextId? · taskId? · role · parts · metadata? · referenceTaskIds?
Artifact   artifactId · name? · description? · parts · metadata?
Part       text | raw | url | data (+ filename/mediaType/metadata)
```

TaskState 原样使用。ProtoJSON wire 值是官方 proto 定义的完整符号:

```text
TASK_STATE_UNSPECIFIED · TASK_STATE_SUBMITTED · TASK_STATE_WORKING
TASK_STATE_INPUT_REQUIRED · TASK_STATE_AUTH_REQUIRED · TASK_STATE_COMPLETED
TASK_STATE_FAILED · TASK_STATE_CANCELED · TASK_STATE_REJECTED
```

本文后续状态机为可读性省略 `TASK_STATE_` 前缀;这是语义简称,wire/fixture 仍必须用完整符号。

### 2.3 三条 A2A 生命周期铁律

1. 简单、当场、无需跟踪的交互可只返回 Message,不制造 Task 垃圾。
2. Task ID 由服务端生成;client 的 messageId 用于幂等,不能自定新 taskId。
3. 终态 Task 不可重启;重试、修订、改向创建新 Task,复用 `contextId` 并用
   `referenceTaskIds` 指旧 Task。

普通问答保持 A2A hybrid;显式 `/work new/delegate/plan` 在 SendMessage request metadata
激活本 extension 的 `tracking: required`,要求服务端返回 Task 而非直接 Message。这样“建 Task”
命令不会因 Agent 自由判断而退化成一次无状态回答。

### 2.4 OC 采用的状态转移 profile

OC 不扩 A2A enum,但把允许的转移收窄为:

```text
SUBMITTED
  → WORKING | INPUT_REQUIRED | AUTH_REQUIRED
  → COMPLETED | FAILED | CANCELED | REJECTED
WORKING
  → INPUT_REQUIRED | AUTH_REQUIRED
  → COMPLETED | FAILED | CANCELED
INPUT_REQUIRED | AUTH_REQUIRED
  → WORKING | FAILED | CANCELED | REJECTED
terminal(COMPLETED/FAILED/CANCELED/REJECTED)
  → 无
```

依赖尚未完成的 Task 保持 `SUBMITTED + waiting-dependency`;依赖进入失败/取消/拒绝时转
`INPUT_REQUIRED + dependency-failed`,由 coordinator/human 决定新 Task、取消或降级,不自动猜“继续”。

## 3. OC Task Extension v1

### 3.1 标识与规则

```text
URI:https://oc.enjoyapier.cloud/extensions/task/v1
```

扩展遵守 A2A 约束:

- 不给核心对象加字段;
- 不给 TaskState 加枚举;
- 自定义数据放对应 core object 的 `metadata[URI]`;
- breaking change 使用新 URI (`.../v2`),不静默兼容;
- extension 输入一律当不可信数据校验。

规范依据:A2A 1.0 [Extensions](https://a2a-protocol.org/latest/topics/extensions/)——扩展 URI
是版本身份,`schemaVersion` 是该 URI payload 内部版本;breaking change 必须换 URI,不能只加数字。

### 3.2 Task.metadata:稳定管理语义

SendMessage request metadata 有一个极小控制块。**准确位置是
`SendMessageRequest.metadata[URI]`**,不是 Message metadata,也不是尚未创建的 Task metadata:

```json
{
  "https://oc.enjoyapier.cloud/extensions/task/v1": {
    "tracking": "auto|required",
    "executionMode": "self|delegated|orchestrated",
    "targetAgentRef": "agent://dev-codex"
  }
}
```

它只控制 Task 是否被创建与路由,不进入 Task core 顶层;权限仍由 Brain policy 判。

Task 上的准确位置是 `Task.metadata[URI]`;payload 形状:

```json
{
  "schemaVersion": 1,
  "title": "短标题",
  "objective": "期望结果",
  "labels": {
    "kind": "feature",
    "intent": "build",
    "source": "founder",
    "impact": "high",
    "urgency": "soon",
    "risk": "medium",
    "horizon": "this-cycle",
    "tags": ["task-plane"]
  },
  "projectRef": "project://one-creator",
  "goalRefs": ["goal://task-plane"],
  "successCriteria": ["可验证判据"],
  "constraints": ["不可越过的边界"],
  "createdByRef": "principal://founder",
  "assignedAgentRef": "agent://dev-codex",
  "coordinatorRef": null,
  "dependencyTaskRefs": [],
  "execution": {
    "mode": "self|delegated|orchestrated",
    "backendRef": null,
    "nativeRefs": []
  }
}
```

约束:

- `projectRef` 对进入 OC 管理面的 Task 必填且单值;
- `labels` 是 WorkItem 产品分类,闭集维度与开放 `tags` 的唯一真相在
  `task/core/work-item-labels.yaml`;state/层级/cron/Workflow/HermesCard 拆解不进入 labels;
- `goalRefs` 可空可多,但每个必须存在且 caller 可见;
- `assignedAgentRef` 必填;它引用 Team 派生 AgentCard 身份;
- `coordinatorRef` 可空。空就是无主/平级模式,不是 unknown;
- backend 可空。direct Task 只存 central Task Store + assigned Agent,**不得**把具体 Hand surface 写进 Task metadata;
- backend Task 的 `surfaceRef` 由 Infra provider 决定;direct 执行位置由每次 `TaskAttempt.handRef` 决定;
- `nativeRefs` 只保存指针,不复制 backend 对象。

### 3.3 TaskStatus Message metadata:动态人机语义

动态项不放 Task 根 metadata,避免 spec 与状态混写。准确位置是
`Task.status.message.metadata[URI]`:

```json
{
  "holder": {
    "kind": "principal|agent|external|none|unknown",
    "ref": "agent://dev-codex"
  },
  "substate": "queued|waiting-dependency|dependency-failed|stalled|waiting-agent|waiting-backend|waiting-external|unknown",
  "nextAction": {
    "actor": "founder|agent|external",
    "label": "继续实现",
    "guide": "完成后回写测试证据",
    "command": null,
    "surfaceRef": "hand://cc-core/one-creator"
  }
}
```

`holder.ref` 在 principal/agent/external 时必填,在 none/unknown 时必须缺席。它回答“球在谁
手里”,与 A2A `Message.role`(通信方向)完全正交。`unknown` 必须保留:拿不到责任归因不能冒充 none。
`stalled` 只能由 Task runtime 的 attempt lease 或 backend adapter 的声明阈值确定性发出;Panel/LLM
不得按页面看到的时间自行猜。

### 3.4 字段可变性

| 字段 | 规则 |
|---|---|
| id/contextId/createdByRef/projectRef | 创建后不可变 |
| objective/goalRefs/successCriteria/constraints | 仅 SUBMITTED 时可经同 Task 的 Message + revision 更新 |
| assignedAgentRef/coordinatorRef/backendRef/dependencies | 仅 SUBMITTED 且 caller 有 orchestrate 能力时可改 |
| input/auth 补充 | INPUT_REQUIRED/AUTH_REQUIRED 时可发 Message 继续原 Task |
| WORKING 后结构改向 | 取消/终结旧 Task,创建同 context 新 Task并引用旧 Task |
| terminal Task | 全部不可变 |

同一 `contextId` **允许多个并行 Task**;它是上下文分组,不是互斥锁。`referenceTaskIds` 只保存
直接引用,不复制传递闭包。重复的同一创建请求靠 `(principal,messageId)` 幂等,不是靠 context 唯一。

`stalled/waiting-external` 是 `WORKING` 的 OC substate,绝不扩 A2A enum。

## 4. Task/Card/Run/Context 的边界

| 概念 | 含义 | 所有者 |
|---|---|---|
| Context | 一组相关 Task/Message 的连续上下文 | A2A `contextId` |
| Task | 跨会话可跟踪、由一个 Agent 负责的工作单元 | Brain MCP Task Store |
| HermesCard | Hermes Kanban 内部执行节点 | Hermes Kanban |
| TaskAttempt | Brain-owned Task 的一次执行尝试/租约;记录逻辑 `executorRef` + 具体 `handRef`(OC executor extension,非 A2A core) | Brain MCP Task Store |
| HermesRun | HermesCard 的一次原生执行尝试 | Hermes Kanban |
| Artifact | Task 正式产物 | A2A Task,正文优先外部引用 |
| Record | 已发生结果的 metadata-only 审计索引 | Records authority |

### 4.1 映射不是固定一对一

```text
直接手自做        1 Task → 0 HermesCard
Hermes 普通执行    1 Task → 0..1 HermesCard
Hermes 协调        1 Task → N internal HermesCard
跨 Agent 子工作    parent Task → 新 A2A Task(same contextId)
```

是否把内部 Card 升为 Task 的判据:它是否跨 Agent 边界、需要独立权限/Artifact/生命周期或需要
在 Cockpit 单独跟踪。否则 backend 内部细节保持 opaque。

### 4.2 旧 Hermes Task 的命名反腐层

不改 vendor `Task` 类/`tasks` 表。只在 OC adapter 出口改名:

```text
Hermes Task (vendor) → HermesCard (OC adapter vocabulary)
```

legacy 活跃卡以稳定 namespaced ID 投成只读 Task,保留 `kanban://` evidence。不得为历史卡
编造 objective/success/context。

### 4.3 Hermes 状态映射

| Hermes native | A2A Task | OC substate |
|---|---|---|
| todo / ready | SUBMITTED | queued |
| running | WORKING | 无或 backend-reported |
| blocked + structured auth request | AUTH_REQUIRED | 无 |
| blocked(其余) | INPUT_REQUIRED | 无/unknown |
| done | COMPLETED | — |
| archived | CANCELED | — |
| 无法判定 | UNSPECIFIED | unknown |

一次 run crash/timeout **不自动等于 Task FAILED**:backend 若可重试,Task 仍可 WORKING/INPUT_REQUIRED;
只有 adapter 的重试策略确认耗尽或 Agent 明确拒绝继续时才进入 FAILED/REJECTED。Panel 不计算此映射。

## 5. Brain MCP 运行模型

### 5.1 不新增服务

Task runtime 作为现有 Brain MCP 进程内领域模块运行:

```text
clients → /mcp(task_*) → Task runtime → Store / backend ports
```

以后需要标准 A2A binding 时,在同一 ASGI app 挂 route;MCP 与 HTTP binding 共享 model/policy/store。

### 5.2 A2A server ownership

- **OC-local Task**:Brain MCP 内的 Task runtime 是 A2A server 与唯一 Task authority。CC/Codex/
  Hermes Agent 是平级执行者身份,通过 OC executor extension 接活;“平级”不意味着各自复制 Task 状态。
- **远端 A2A Task**:Brain MCP 作为 A2A client,远端 Agent server 生成并拥有 remote Task ID/状态。
  Brain 只在本地 OC Task 的 binding 中保存 remote TaskRef/interface/cursor;远端 Task 缓存不是 authority。
- 本地 OC Task 与 remote Task 是两个不同工作单元:前者表达“把工作委派出去并收回结果”,后者表达
  远端 Agent 的执行。adapter 以 remote status/artifact 为证据推进本地 Task。

因此不存在“把所有外部 A2A Task 镜像进中央 tasks 表再最后写赢”。

### 5.3 MCP binding

核心操作镜像 A2A:

| MCP tool | A2A operation |
|---|---|
| `task_send` | SendMessage |
| `task_get` | GetTask |
| `task_list` | ListTasks |
| `task_cancel` | CancelTask |

执行者 extension tools:

```text
task_claim · task_report · task_complete · task_artifact
```

这些不是 A2A core operation,必须标 OC executor extension,且服从同一鉴权。

`task_claim(taskId, handRef, expectedRevision)` 原子创建 `TaskAttempt`,返回
`attemptId + handRef + leaseToken/revision`;之后的 report/complete/
artifact 必须带 expected attempt。cancel、reassign 或 lease reclaim 会关闭 attempt,迟到完成原子拒绝。
一个 Task 可以有多次 attempt,但只有 Task 的 A2A terminal state 不可回生。attempt 失败若仍可重试,
Task 可保持 WORKING/INPUT_REQUIRED;重试耗尽后才 FAILED。

`executorRef` 来自已鉴权的有效 Agent,`handRef` 必须引用 `infra/core/hands.yaml` 的具体 Hand,且 Hand 的
Engine 必须匹配该 Agent 可用的执行 engine。Attempt 不存 `machineRef`;Machine 永远经 Hand 解析。
direct surface 由 runtime 计算为 `hand://<hand-instance>/<project-slug>`,不能使用
`hand://<engine-type>/<project-slug>` 这类只有 Engine、没有实例身份的 URI。

### 5.4 权限能力

| 能力 | 允许 |
|---|---|
| create-self | 建单 Task,assignedAgent 必须等于 effective Agent |
| delegate | 给授权 Agent 发单 Task |
| orchestrate | 建依赖/改派/选择 coordinator/backend |

能力声明来自 Team AgentCard extension/Brain surface manifest,执行由 Brain policy 强制。Task 域不维护
第二份 per-agent 权限表。

### 5.5 Authority 与 Store

| 事实 | authority |
|---|---|
| OC Task core/status/events | Brain MCP Task Store |
| Hermes Card/Run/DAG | Hermes Kanban |
| remote A2A Task/status/artifact | remote A2A server |
| Task↔backend/remote 关联与同步游标 | Brain MCP `task_bindings` |

adapter 是唯一翻译者:它读取 native authority 的事件/状态,以 Task revision 写入 A2A Task;任何
调用方不得同时直写 Task status 与 backend status。

Task Store 是 Brain MCP 内部 authority,不是独立服务。建议落点:

```text
${HERMES_HOME}/tasks/tasks.db
```

最小表:

```text
tasks · task_messages · task_artifacts · task_events · task_attempts · task_dependencies · task_bindings
```

`tasks` 只装 Brain-owned A2A Task。Hermes legacy Card 不复制进此表;只读 legacy projection 由
adapter 现算。远端 A2A Task 也不复制进此表;`task_bindings` 只存 remote ref 与非权威缓存游标。

要求:

- SQLite transaction + revision/CAS;
- messageId 幂等;
- append-only event ordering;
- claim/attempt lease 原子且迟到 completion 受 expected-attempt 守卫;
- terminal immutability;
- Artifact 大正文只存 ref/URL,不吞原系统;
- 上线前必须进入 Infra 声明、Doctor 与备份策略。

backend binding 是可恢复 saga,不是跨 SQLite 幻想原子事务:

```text
Task SUBMITTED + binding=pending(同一 Task Store transaction)
  → adapter.submit(idempotency=task.id)
  → native authority 创建/返回 native ref
  → binding=bound + native ref(CAS)
  → adapter 才允许推进 WORKING
```

Hermes adapter 必须把 `created_by=oc-task:<task-id>` 与 Card 创建放在同一 Kanban transaction,
并先补 `find_by_created_by` 反腐层契约。崩溃在 native create 与 binding commit 之间时,重启按该
marker 找回 Card 后 upsert binding,**禁止盲重建重复 Card**。binding 可处
`pending/bound/unknown/failed/detached`;Doctor 报 pending/unknown 超时。

远端 A2A SendMessage 若响应丢失,只有对端明确支持 messageId 幂等/可恢复 correlation 才自动重试;
否则 binding=unknown 并要求查询/人工处理,不得用重发赌不会重复执行。

backendRef 为空的 direct Task 也有完整耐久性:Agent 重启后用 `task_list(assigned-to-me)` 找回;
进程消失不会自动把 Task 变失败。direct attempt 默认每 120 秒 heartbeat,lease TTL=2700 秒(45 分钟,
复用现有 `work_lease` 默认);超过 TTL 未续租时关闭 attempt 并把 Task 标 `WORKING/stalled`。原 Agent 或获准 coordinator 可创建
新 attempt 恢复;Brain 不根据“没心跳”猜产物已经丢失。

backend Task 不套这个固定值:由 provider/adapter 报 native lease 或在 Infra provider 声明
`stalled_after_sec`;两者都没有时保持 unknown,不由 Panel 造阈值。

## 6. Backend 与 Infra

### 6.1 三分归属

`TaskBackendPort` 属于 Task 的需求接口,例如:

```text
submit · get · cancel · list-native-refs · poll-events
```

具体 provider 在 Infra 声明:

```yaml
provides: [task-backend]
task_backend:
  driver: hermes-kanban
  protocol: oc-task-backend/v1
  capabilities: [submit, cancel, dependencies, attempts, events]
  surface_ref: hermes-webui://kanban
```

adapter 运行码留在 `brain-mcp/native/task/backends/<driver>.py`。Task core 不认识容器名、端口或
Hermes SQLite schema。

### 6.2 Agent、Engine、Hand 不混

Team 派生 AgentCard 已拥有 supportedInterfaces 和逻辑 `agent://` 身份;Engine 是
`claude-code/codex/hermes` 这类执行平台类型。Infra 的 `hand://` 是某 Engine 在某 Machine 上的
具体执行席位,只登记存在性、健康、容量与机器引用,不复制整张 AgentCard。Task 分派给 Agent,
Attempt 选择 Hand;二者的 engine 兼容性由 Brain authority 校验。

## 7. 目录与所有权

目标目录:

```text
task/
├── README.md
├── core/
│   ├── task-plane.yaml
│   ├── task-plane.schema.json
│   └── oc-task-extension.schema.json
├── materialize/
│   ├── api.py
│   ├── model/
│   │   ├── a2a_contract.py
│   │   ├── extension.py
│   │   ├── backend_port.py
│   │   └── validate_task_plane.py
│   ├── compile/
│   │   └── gen-contracts.py
│   └── tests/
└── .gen/
```

明确不建:

- `task/core/<task>.yaml`;
- `task/service/`;
- `task/store/`;
- `task/backends.yaml`;
- 独立 Task container/port。

运行代码按以下模块职责规划(具体文件到实施阶段创建,本 P0 不伪造代码锚点):

```text
Brain MCP intent/control:Task MCP binding
Brain MCP native/task:runtime · store · policy · backend adapters
Brain MCP projection:Task metadata adapter
Brain MCP serve:A2A HTTP routes(延后)
```

Brain MCP 只经 `from task.materialize import api` 消费协议声明。

## 8. Cockpit 人分辨率

### 8.1 页面

“运行”仍回答“系统正在替我做什么、球在谁手里”,产品对象叫 WorkItem;底层仍是 A2A Task:

```text
WorkItem title/labels · A2A state/substate · holder · assigned agent · next action · artifact/evidence
```

活动/最近 Attempt 可披露 `executorRef + handRef + state/timestamps/outcome`;lease token/hash 永不进 snapshot。
Machine 详情由 Cockpit 按 `handRef → machineRef` 解析。Hermes card/run/dependency 只在 backend detail 下展示。

### 8.2 契约迁移

```text
BrainSnapshot.tasks
CockpitSnapshot.tasks
TaskProjection / TaskDetail / TaskReceipt
```

兼容期:

1. 私域同时出 `tasks` 与 `runs`;
2. Panel 优先 tasks、缺失才读 runs;
3. Web 新深链用 Task ID,继续解析 `<board>:<card_id>`;
4. Records 新增 `task://`,保留 `kanban://` evidence;
5. 有真实消费观测后才删旧字段。

### 8.3 Partner

Task 在查询/store 层先按 projectRef 与 principal scope 裁剪;未知与无权访问统一 not-found。
Partner 默认只读,且不得看到 backend internal refs、Team/Infra 私域细节或 Artifact 正文。

### 8.4 创建入口与唯一提交路径

Cockpit 右上角 founder-only“新建”提供两个对象、两种交互方式:

| 对象 | 直接表单 | AI 引导 | 最终 authority |
|---|---|---|---|
| WorkItem | typed form | `WORK_ITEM_CREATION_PROMPT` 逐轮补 typed draft | `task_send` |
| Project | typed form | `PROJECT_CREATION_PROMPT` 逐轮补 typed draft | `project_upsert` |

AI 只返回白名单 `patch`;Panel 每轮按当前 snapshot 的 Project/Goal/Agent/label 闭集重验并决定下一问。
模型不能自称“完成”绕过 validator。ready 后仍展示结构化草案,由人确认才写。选择题直接由确定性代码
合并,不浪费 LLM 调用;自由文本才进 prompt。

WorkItem 创建固定为 `execution.mode=delegated`、`backendRef=null`、无 dependencies/coordinator/native refs;
创建它不等于创建 HermesCard 或 Workflow DAG。现有“派执行卡”仍是显式 Hermes `team_commit` 兼容入口。

Agent 侧不增加同义别名工具:创建 WorkItem 直接调用 `task_send(tracking=required)`,创建项目声明直接调用
`project_upsert`。`oc join <slug>` 是后续在具体 Hand/cwd 上建立 `.oc/project`、registry、board 与装备的
**物化接入**,不是项目声明创建;Cockpit 没有 cwd,不得假装替用户执行 `oc join`。

## 9. Records 与 Memory

- Task 达终态 → 产生一条 metadata-only Task receipt;
- Artifact 是结果,Record 是结果发生过的索引,两者不合并;
- terminal Task 可成为 project memory 候选,正文仍由人策展;
- Run attempt receipt 保留为底层证据,通过 `task://` 回链所属 Task;
- 不把 Task history 自动上浮进 MEMORY/USER。

## 10. 实施阶段与门

| Phase | 目标 | 关键门 |
|---|---|---|
| P0 | 本 ADR + canonical + 跨仓产品契约冻结 | 文档校验、零运行代码 |
| P1 | task/core + materialize + 官方类型 pin | schema 正负例、A2A conformance |
| P2 | Infra provider schema/registry | doctor + provider resolve |
| P3 | Store + policy + core MCP API | 幂等/CAS/终态不变/权限负例 |
| P4 | self/delegate 两条无 Hermes 路径 | Hermes offline 仍可完成 Task |
| P5 | Hermes adapter + legacy projection | 无双写、run-id 晚到拒绝 |
| P6 | Cockpit tasks-first 迁移 | founder/partner/E2E/旧深链 |
| P7 | Records/Artifact/Memory closure | metadata-only、不吞正文 |
| P8 | 首个真实 peer 后加 A2A HTTP | 官方 conformance + auth scope |
| P9 | 观测后退役 runs/team_commit 旧语义 | 无旧消费者证据 |

## 11. 架构不变量

1. 中央控制不等于中央智能;Brain MCP 不做规划。
2. Hermes coordination 是 per Task/Context 选择,不是系统常量。
3. A2A core 不改;OC 语义只进版本化 extension。
4. Task authority 不落 Cockpit,也不落 Goal/Project/Team/Infra。
5. 五域只传稳定引用,不复制对象。
6. 无 backend 是合法直接执行态,不是错误。
7. backend 不可达 = unknown/unavailable,绝不伪装为空或失败。
8. Task terminal 后不可回生;follow-up 必须新建。
9. 普通 worker 的 create-self 不能升级成任意 delegate/orchestrate。
10. 任何新 backend 只加 Infra provider + Brain adapter,不得在 Task core 写 `if backend`。
