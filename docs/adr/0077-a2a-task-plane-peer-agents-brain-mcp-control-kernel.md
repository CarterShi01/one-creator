---
id: "0077"
title: "Task Plane:A2A Task 为标准工作对象 · Brain MCP 承载控制入口 · Hermes 从永久主脑拆成平级 Agent/可选协调者/Kanban backend"
status: superseded
date: 2026-07-28
deciders: [founder, architect]
tags: [task, a2a, brain-mcp, control-plane, peer-agents, hermes, kanban, cockpit, infra]
decision: "新增 `task/` 一级协议域,以 A2A 1.0 的 Task/Message/Artifact/TaskState 为规范核心,OC 只通过版本化 extension metadata 补 project/goal/agent/coordinator/backend/surface/dependency 语义;Task 运行时仍由现有 Brain MCP 进程承载,不新增 service/container/port。系统默认是经 Brain MCP 共享协议与状态的平级 Agent 网络:可信手可创建分配给自己的 Task,获授权者可 peer-delegate,只有 orchestrate 能力可建立依赖图;Hermes Agent 与 CC/Codex 平级,仅在某个 Task/Context 显式选中时担任协调者。Hermes Kanban 降为可选 Task execution backend,其内部 `tasks` 在适配边界统一称 Hermes Card,不再冒充全系统 Task。五个管理域收口为 Goal(为什么)→Project(归属)→Task(做什么),Task 再引用 Team(谁做)×Infra(靠什么运行);只存稳定 URI 外键,反向关系由 Brain MCP 投影,绝不在 Goal/Project/Team/Infra 回写 `tasks[]`。backend port 归 task/,backend 实例/健康/容量归 infra/,adapter 运行码归 brain-mcp/。Cockpit 的『运行』页保留人读名称,但迁到 A2A-native TaskProjection;旧 runs/card_id/run_id 只作分期兼容。"
why: "现行模型把五个本质不同的东西压在『Hermes 是脑』一句话里:Hermes Agent、Hermes orchestrator、Hermes Kanban、Hermes WebUI 与资源管理脑。结果是任何图都只能画成永久的一主多从,而真实日常多数工作是无主的:CC/Codex/Hermes Agent 各自做一项工作,或平级委派;只有复杂工作才临时选协调者。更具体地,现有 Hermes SQLite 的实体已经叫 Task,但它只覆盖 Kanban backend;Cockpit 又把 ready/blocked/running 的 Task 误包成 RunProjection;外部 Agent 若不经 Hermes,系统没有稳定的工作对象可跟踪。自造第二套 Task schema 会同时制造协议锁定与命名冲突。A2A 1.0 已标准化有状态 Task、Message/Artifact、input-required/auth-required、终态不可重启、Get/List/Cancel/Subscribe 以及正式 extension 机制;glue-only 要求优先采用它。Brain MCP 已是所有手共同连接的中央协议入口,也已在同一进程挂 `/mcp`、`/cockpit/*`、`/admission` 等 route,故 Task 应作为其领域模块而非新服务。最后,Goal/Project/Team/Infra 已各有真相源;让它们互存反向 Task 列表会形成五边循环和同步问题。Task 单向持引用、Brain MCP 现取 join,才能保持联邦真相与开闭性。"
design_refs: ["task-plane", "concept-hierarchy", "opc-cockpit", "system-model", "control-plane", "command-surface", "system-topology", "execution-model", "card-sources", "resource-model", "team-meta-model", "project-declaration-layer"]
project: "one-creator"
supersedes: "0009"
superseded_by: "0081"
depends_on: ["0034", "0068", "0072", "0076"]
related_to: ["0010", "0029", "0038", "0061", "0065"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0081](0081-workitem-business-context-hermes-single-task-authority.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0077. A2A-native Task Plane

## Context

### 同一个 Hermes 名字承担了五种身份

现行文档常用“一脑 N 手”描述 OC,但 `Hermes` 实际同时指:

1. 可独立完成工作的 **Hermes Agent**;
2. 复杂工作中负责拆解、路由、重规划的 **Hermes Orchestrator**;
3. 管理 Context/Capability/Memory 的 **Resource Manager**;
4. 保存 card/DAG/run/event 的 **Hermes Kanban**;
5. 创始人查看底层图的 **Hermes WebUI**。

这些身份在不同维度成立,却不应成为一个永久主从拓扑。真实使用存在三种同等重要的工作形态:

| 形态 | 例子 | 是否需要 Hermes 协调 |
|---|---|---|
| 自建自做 | Codex 登记一项跨会话工作并自己完成 | 否 |
| 平级委派 | CC 把独立交付委派给 Codex | 否 |
| 编排执行 | 一个目标被拆为有依赖的多项工作 | 可选;Hermes 只是候选协调者 |

协调者是某个 Task/Context 上的角色,不是系统永久的主人。

### 现有 Task 只等于 Hermes Kanban Task

Hermes 原生库已有 `tasks/task_links/task_runs/task_events`,Brain MCP 也以 `task_id`
暴露 `work_*`;但这套 Task 只能表达进了 Hermes Kanban 的工作。它无法承载:

- 不经过 Hermes Agent 的自建自做;
- 两个外部 Agent 的平级委派;
- 外部 A2A Agent 自己维护的执行状态;
- Cockpit 跨 backend 的统一“运行”视图。

另一方面再自造一个同名 Task 会出现两个 `task_id`。因此必须把系统级 Task 与 Hermes
内部节点分层命名,并用 adapter 保留既有投资。

### 标准已经存在

A2A 1.0 已定义:

- `Message → Task | Message` 的混合交互;
- `Task{id,contextId,status,artifacts,history,metadata}`;
- submitted/working/input-required/auth-required/terminal 状态;
- Get/List/Cancel/Subscribe 与异步更新;
- Task 终态不可重启,细化与重试创建同 context 的新 Task;
- 不改变核心 schema/enum、以 URI 版本化 metadata 扩展语义的机制。

OC 不应再发明平行协议。

## Decision

### 1. 新增 `task/` 一级协议域,但不存 Task 实例

`task/` 与 `team/`、`project/` 共用目录语言:

```text
task/
  core/          A2A 版本、OC extension、协议声明
  materialize/   model + validate + compile + api 唯一门
  .gen/          生成契约
```

Task 是快变运行态,故禁止 `task/core/<task>.yaml`。实例由 Brain MCP 运行时 Task Store
持有;`task/` 只拥有协议与确定性编译。

### 2. A2A core 原样采用,OC 字段只进 extension

规范版本为 A2A `1.0`。OC extension 标识冻结为:

```text
https://oc.enjoyapier.cloud/extensions/task/v1
```

它在 `Task.metadata` 放稳定 spec/routing/link 字段,在 TaskStatus Message metadata 放
holder/substate/next-action 等动态语义。不得给 A2A Task 增顶层字段,不得扩 A2A enum。

### 3. Brain MCP 是唯一运行入口,不是新建 Task 服务

第一阶段在现有 `/mcp` 增 A2A 等价 MCP binding:

```text
task_send · task_get · task_list · task_cancel
```

未来出现真实 A2A peer 时,可在同一 ASGI 进程增 `/a2a/*` 与 Agent Card route;不增加
容器、端口或常驻实例。两种 binding 调同一 Task Core runtime。

### 4. 系统默认平级,协调按 Task 选择

可信手的能力分三档:

| capability | 权力 |
|---|---|
| `task:create-self` | 创建 assignedAgent=自己的单 Task |
| `task:delegate` | 向获准的另一 Agent 发 Task |
| `task:orchestrate` | 创建依赖、改派、选择协调者/backend |

普通 worker 不因获得 create-self 就得到 `team_commit`。跨 scope 发现仍先 report;只有获准
delegate/orchestrate 的 caller 才能扩张工作结构。

### 5. Hermes 拆成三种引用

```text
agent://hermes                 平级执行 Agent
agent://hermes#coordinator     某 Context 的可选协调者
infra://hermes-kanban          逻辑 execution backend provider(复用现有 Hermes 栈)
```

Hermes vendor 内部仍可叫 Task;进入 OC adapter 后一律称 `HermesCard`。一个 OC Task 可映射
零或多张内部 Card。只有跨 Agent 边界、需独立跟踪的子工作才升为新的 A2A Task;纯内部步骤保持
backend opaque。

### 6. 五域只通过稳定引用组合

```text
Goal → Project → Task → Artifact/Record/Memory candidate
                    ├─ assigned/coordinated by Team Agent
                    └─ executed through optional Infra backend/surface
```

Task 单向引用其它域。Goal/Project/Team/Infra 不保存反向 `tasks[]`;Brain MCP 在读面 join。

### 7. backend 三分归属

| 关注点 | 所有者 |
|---|---|
| Task 需要的 `TaskBackendPort` | `task/materialize/model` |
| backend provider 实例、能力、健康、容量 | `infra/system.yaml` |
| provider adapter 运行码 | `brain-mcp/native/task/backends` |
| 某 Task 的 backend/native binding | Task runtime metadata/store |

`task/core/backends.yaml` 被明确否决,避免 Task 域复制 Infra 真相。

### 8. Cockpit “运行”页改看 Task

人读页面名保留“运行”,但内部契约迁为 `TaskProjection`;Run 只是一项 Task 的执行尝试。
Hermes Card/DAG 仅在 backend 引用存在时作为二级诊断链接展示。

## Consequences

### Positive

- 无 Hermes 的工作成为一等路径,同时保留 Hermes 编排优势;
- 与 A2A peer 互通时无需再翻译自造状态机;
- Cockpit 不再把 ready Task 冒充 Run;
- Goal/Project/Team/Infra 保持自治,没有五域双写;
- 新 backend 只加 Infra provider + Brain adapter,Task core 不变。

### Cost

- 新增中立 Task Store 与迁移兼容层;
- 现有 `team_commit/work_*/RunProjection/card_id` 需要分阶段改名与兼容;
- A2A Task core 很薄,OC 必须维护一个经过版本化和 conformance 测试的 extension;
- Hermes 旧卡只能先投成 legacy Task,无法凭空补齐 success/artifact/context。

### Explicit non-goals

- 不实现第二个编排器;
- 不把 Brain MCP 变成规划 Agent;
- 不一次性暴露 A2A HTTP 公网面;
- 不把全部 Hermes Card 强行升级成独立 OC Task;
- 不把 Artifact 正文复制进 Task DB;
- 不在 Cockpit 建 Task 真相源。

## Compatibility

迁移期同时发布 `tasks` 与 `runs`;新消费者优先 `tasks`,旧消费者继续读 `runs`。旧深链
`<board>:<card_id>` 与 `kanban://` 引用保留解析,但新记录使用 `task://<task-id>` 并把
`kanban://` 作为 backend evidence。删除兼容层必须以真实消费观测为依据。
