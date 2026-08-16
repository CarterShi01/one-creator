# Task Plane —— A2A-native Task 协议与跨仓迁移实施计划

> **状态:P0-P8 已完成;Task source/Cockpit/Records closure 已实现,尚未部署,生产运行路径未变。**
>
> **给谁**:后续逐阶段实施的 architect/dev。本文负责“怎么落”;架构与不变量的权威是
> [`docs/design/1-citizens/workitem.md`](../design/task-plane.md),决策增量是
> [ADR 0077](../adr/0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md)。冲突时 canonical 优先。
>
> **跨仓范围**:`one-creator`(协议/运行时/Infra/投影) + `oc-cockpit`(人分辨率契约与 UI)。
> 每个 Phase 单独 worktree/分支/commit,过门才进下一 Phase;不得把协议、Store、Hermes 迁移与 UI
> 一次混进一个不可 review 的大提交。

---

## 0. P0 冻结结论

1. A2A `1.0` 的 Task/Message/Artifact/TaskState 是规范核心。
2. OC 只以 `https://oc.enjoyapier.cloud/extensions/task/v1` 扩展 metadata。
3. `task/` 是一级协议域;不保存 Task 实例,不新建独立服务。
4. Brain MCP 现有进程承载 Task Store、policy、MCP binding 与 backend adapters。
5. 系统默认平级 Agent;Hermes 只在被选中时协调,Kanban 只是可选 backend。
6. 五域关系为 Goal→Project→Task,Task 引用 Team×Infra;禁止反向 `tasks[]`。
7. Task backend port 归 Task,provider descriptor 归 Infra,adapter 归 Brain MCP。
8. Cockpit“运行”页迁为 TaskProjection;Run/Card 是二级执行细节。
9. 终态 Task 不可重启;follow-up/retry 建同 context 的新 Task。
10. 迁移必须 tasks+runs 双读双出一段时间,不能硬切。

### 0.1 Phase 依赖图(不是线性瀑布)

```text
P1 Task contract ───────┬──▶ P3 Store/policy ─▶ P4 Brain binding ─┬──▶ P5 self/peer
                        │                                          ├──▶ P6 Hermes adapter
P2 Infra provider ──────┘                                          └──▶ P7 Cockpit dual contract
                                                                     │
P6 + P7 ─────────────────────────────────────────────────────────────┼──▶ P8 Records/Memory
P5 + 第一个真实外部 A2A peer ────────────────────────────────────────└──▶ P9 A2A HTTP
```

P1/P2 可并行;P6 与 P7 可在 P4 后并行。P7 先以 direct Task + runs fallback 验证,不必等待
Hermes adapter 完成。每个节点仍独立 worktree/commit/门。

## 1. 现状基线与要消掉的漂移

| 现状 | 问题 | 迁移目标 |
|---|---|---|
| Hermes `tasks` 表与 `Task` 类 | 只覆盖 Kanban backend,名称占了系统级 Task | adapter 出口改称 HermesCard |
| Brain MCP `work_*` | 只领/回报 Card,worker 不能建自有工作 | `task_*` 管 Task,`work_*` 作为 Hermes executor 兼容层 |
| `team_commit` | 名字像管 Team,实为建 Card graph | 后续退为 Hermes orchestrate adapter |
| Cockpit `RunProjection` | ready/blocked 也被叫 Run | TaskProjection + currentAttempt/native detail |
| Records type=run | 只索引 Hermes attempt | 新增 Task receipt,run receipt 退为 backend evidence |
| 永久 Hermes 单脑叙事 | 无法表达无主 self/peer delegation | per-Task coordinator 可空 |

## 2. 目标目录与公共门

### 2.1 `task/` 协议域

```text
task/
├── README.md
├── core/
│   ├── README.md
│   ├── task-plane.yaml
│   ├── task-plane.schema.json
│   └── oc-task-extension.schema.json
├── materialize/
│   ├── __init__.py
│   ├── api.py                       # 外部唯一 import 门
│   ├── model/
│   │   ├── a2a_contract.py          # 官方类型 wrapper/version guard
│   │   ├── extension.py             # OC extension parse/validate
│   │   ├── backend_port.py          # Task 对执行 backend 的需求接口
│   │   └── validate_task_plane.py
│   ├── compile/
│   │   └── gen-contracts.py         # core → .gen
│   └── tests/
└── .gen/
    ├── task-protocol.v1.json
    └── oc-task-extension.v1.json
```

禁止新增:`task/core/<task>.yaml`、`task/service/`、`task/store/`、`task/backends.yaml`。

### 2.2 Brain MCP runtime

目标职责位置(文件名在对应 Phase 创建时最终确认):

```text
brain-mcp/intent/control/    task_* MCP binding
brain-mcp/native/task/       Task runtime/store/policy
brain-mcp/native/task/backends/  hermes/a2a adapters
brain-mcp/projection/adapters/   Task metadata projection
brain-mcp/serve/             A2A HTTP binding(有真实 peer 后)
```

Brain MCP 只 import `task.materialize.api`,不得深捅 `task/materialize/model`。

## 3. 五域协议改动矩阵

| 域 | P0 | 实施时最小改动 | 明确不做 |
|---|---|---|---|
| Goal | 文档加入 Task 海拔 | validator 提供只读 `goal://` resolve API(若现有不足) | 不加 `tasks[]` |
| Project | 确认 Task 必属一个 Project | 公共 resolver 可校验 `projectRef` 与 exposure | 不加 `tasks[]`,不改运行态字段 |
| Task | 新 canonical/ADR | core/materialize/Store/API | 不复制其它域对象 |
| Team | AgentCard 是 assigned/coordinator 外键靶 | A2A 1.0 Card + Task capabilities extension | 不保存 assigned Tasks |
| Infra | backend provider/health/capacity | `provides` + `task_backend` payload + resolver/doctor | 不拥有 Task state/port interface |

跨域只传 URI:

```text
area:// · goal:// · project:// · task:// · agent:// · infra://
hand:// · hermes-webui:// · kanban:// · records:// · memory://
```

Task 创建时强校验外键;查询时按 principal scope 先裁剪再读,无权与不存在统一 not-found。

## 4. P1 —— Task core 与 A2A contract

### 4.1 文件

- 新建 `task/README.md` 与 §2.1 目录。
- pin 官方 A2A 1.0 proto/SDK 的确切 release + hash;版本锁写入 `task/core/task-plane.yaml`。
- `oc-task-extension.schema.json` 分 Task metadata 与 TaskStatus Message metadata 两块。
- `materialize/api.py` 暴露 `load_contract/validate_extension/compile_contract/check`。

`task-plane.yaml` 必须包含且不得留空:

```yaml
a2a:
  protocol_version: "1.0"
  release: "<P1 核实后的官方精确 tag>"
  normative_proto: "<官方 release artifact URL>"
  sha256: "<artifact sha256>"
  sdk: {package: "<如采用>", version: "<精确版本>"}
extension:
  uri: "https://oc.enjoyapier.cloud/extensions/task/v1"
  schema_version: 1
runtime_defaults:
  attempt_heartbeat_sec: 120
  attempt_lease_ttl_sec: 2700
```

P1 第一步是验证官方 SDK 对核心机 Python/Node 版本的兼容性。SDK 不兼容时 pin normative proto
并生成本地类型/fixture,**不得为了用 SDK 升级整套 Brain runtime,也不得手抄 core schema**。

### 4.2 Extension v1 必填/选填

`oc-task-extension.schema.json` 至少有三个独立 `$defs`:

```text
sendMessageRequestMetadata   → SendMessageRequest.metadata[extension URI]
taskMetadata                 → Task.metadata[extension URI]
statusMessageMetadata        → Task.status.message.metadata[extension URI]
```

Task metadata payload:

```text
必填:schemaVersion · title · objective · projectRef · createdByRef · assignedAgentRef · execution.mode
选填:goalRefs · successCriteria · constraints · coordinatorRef · dependencyTaskRefs · execution.backendRef/nativeRefs/surfaceRef
```

TaskStatus Message metadata payload:

```text
holder · substate · nextAction{actor,label,guide,command?,surfaceRef?}
```

显式 `/work new/delegate/plan` 在 SendMessage request metadata 携带
`tracking=required`;普通问答用 `tracking=auto`。前者必须返回 Task,后者允许直接 Message。

准确 wire 形状:

```json
{
  "metadata": {
    "https://oc.enjoyapier.cloud/extensions/task/v1": {
      "tracking": "required",
      "executionMode": "self",
      "targetAgentRef": "agent://dev-codex"
    }
  }
}
```

### 4.3 创建前校验顺序

以下校验全部发生在分配 Task ID/写 Store **之前**,失败返回 validation error:

1. extension schema/大小/URI;
2. `projectRef` 存在且 caller 可见;
3. `goalRefs` 存在且 caller 可见;
4. assigned/coordinator AgentRef 存在,且调用能力满足 create-self/delegate/orchestrate;
5. dependency Task 存在且 caller 可见;P1 默认同 project,跨项目留到显式 capability;
6. backendRef 已声明且支持所需 capability;client 提供的 surfaceRef 只作 hint,最终从 Team/Infra 派生。

**存在与可用分开:**已知但暂时离线的 Agent/backend 可创建 SUBMITTED Task,由 status substate
标 waiting-agent/waiting-backend;不存在、不可见或不具备 capability 才拒绝。这样动态故障不丢工作,
但拼错引用也不会落一条永远没人接的 Task。

### 4.4 验收

- 官方 A2A core fixture 通过,OC 不加顶层字段/enum。
- extension 正负例:非法 URI、未知字段、空 project、coordinator 类型、循环 dependency。
- request/task/status 三种 metadata 放错层都拒绝;tracking 非闭集拒绝。
- 同 context 允许并行 Task;同 `(principal,messageId)` 重放只返回原结果。
- bump A2A release/hash 时强制重跑 conformance,生成物未更新即红。
- `api.py` 边界检查:Brain MCP 深 import model 即失败。
- `.gen` 可重复生成且 `git diff --exit-code`。

## 5. P2 —— Infra task-backend provider

### 5.1 文件

- 扩 `infra/core/components.yaml` 组件信封:`provides[]` 与
  `task_backend{driver,protocol,capabilities,surface_ref}`。
- `infra/core/components.schema.json` 管结构,`infra/api.py` 管 provider 跨引用与 driver/capability 闭集;
  不把 Task-specific 校验塞 `doctor.py`。
- `infra/infra-ops/infra_view.py` 经 `infra.api` 投 provider capability/health,不投凭据/内网 endpoint。
- 首批 provider 新增一个**逻辑能力原子** `hermes-kanban`,但不新增服务;它以
  `depends_on_refs` 联邦引用现有 `hermes-agent + kanban-db + hermes-webui`。Task Store 另作为
  `runtime-substrate`/`provides:[task-store]` 登记,不冒充 execution backend。

### 5.2 验收

- driver 未登记、capability 非闭集、surfaceRef 非法均失败。
- Doctor 继续只读;provider down 显示 red/unknown,不返回空列表。
- Task backend resolver 只经 `infra.api.task_backend_specs()`,不解析 `infra/core/` 私有布局。

## 6. P3 —— Neutral Task Store + policy

### 6.1 Store

落点 `${HERMES_HOME}/tasks/tasks.db`,最小表:

```text
tasks(id,context_id,state,status_message,metadata,revision,created_at,updated_at,terminal_at)
task_messages(message_id,task_id,context_id,role,parts,metadata,created_at)
task_artifacts(task_id,artifact_id,name,description,parts_or_refs,metadata,created_at)
task_events(seq,task_id,kind,payload,created_at)
task_attempts(id,task_id,executor_ref,state,lease_hash,revision,started_at,heartbeat_at,ended_at,outcome)
task_dependencies(task_id,depends_on_task_id)
task_bindings(task_id,backend_ref,native_ref,cursor,state)
```

### 6.2 不变量

- server-generated opaque Task ID;
- `(principal,messageId)` 幂等;
- revision CAS,并发晚写返回 conflict;
- terminal immutable;
- 状态转移只允许 canonical §2.4 profile;跳过中间态/终态回生均拒绝;
- event seq 单调;
- `task_claim` 原子创建 attempt + lease;report/complete/artifact 必须带 expected attempt/revision;
- cancel/reassign/reclaim 关闭 attempt,迟到写入冲突而非覆盖;
- Artifact body 默认 URL/ref,单条/总大小有上限;
- SQLite WAL/backup/restore 在 Infra 先有验收再上线。

依赖非终态时 Task=`SUBMITTED/waiting-dependency`;依赖失败/取消/拒绝时=
`INPUT_REQUIRED/dependency-failed`,不得直接把下游猜成 FAILED 或继续执行。

backendRef 为空的 direct Task 仍完整持久化。Agent 崩溃不自动把 Task 判失败;重启后通过
`task_list(assigned-to-me)` 找回。默认 heartbeat=120s、lease TTL=2700s;超时关闭 attempt,
只把 Task 标为 `WORKING/stalled`,由原 Agent 或获准 coordinator
创建新 attempt 恢复;没有 Artifact/明确失败证据时不猜 outcome。

backend-bound Task 的 stalled 由 native lease/event 或 Infra provider 的 `stalled_after_sec` 决定;
无权威阈值则 unknown。Panel 永不自行计算。

### 6.3 Policy

```text
create-self:assignedAgentRef == effectiveAgentRef,无 dependency/coordinator/backend override
delegate:target Agent 在 caller 可委派 allow-list
orchestrate:可写 dependency/coordinator/backend,仍受 project/surface scope
```

负例必须证明 worker 不能借 create-self 改派、看别项目、指定 cockpit-only backend。

### 6.4 Authority

| 对象 | authority | 本地保存 |
|---|---|---|
| Brain-owned OC Task | Task Store | core/status/events/artifacts |
| Hermes Card/Run | Hermes Kanban | binding ref + 同步 cursor |
| remote A2A Task | remote Agent server | remote ref/interface/cursor,非权威缓存 |

内部手是 Brain-owned Task 的 executor,不是每只手各复制一个 A2A Task server。真正调用外部 A2A Agent
时,本地 OC Task 与 remote Task 是两个对象:本地记录“委派并收回结果”,远端 server 拥有执行 Task。

## 7. P4 —— Brain MCP binding

### 7.1 Core tools

```text
task_send(message, target?, context_id?, reference_task_ids?, tracking=auto|required, extension?)
task_get(task_id, history_length=0, include_artifacts=false)
task_list(context_id?, state?, page_size?, page_token?, updated_after?)
task_cancel(task_id, reason?)
```

### 7.2 Executor extension

```text
task_claim · task_report · task_complete · task_artifact
```

`task_claim` 只允许 effective assigned Agent,返回 `attemptId + leaseToken/revision`;lease 明文不进
日志/Records。TaskAttempt 是 OC executor extension,不是 A2A core 字段。Hermes backend 将它映射
现有 run_id;direct Task 由 Task Store 原生维护。

现行 `work_*` 暂不改;它们继续服务 legacy Hermes Card。新 direct Task 只走 `task_*`。

### 7.3 验收

- MCP tools/list 按 principal+role 正确裁剪。
- cursor pagination/更新时间倒序/null vs empty。
- TaskNotFound/NotCancelable/Conflict 错误稳定且不泄漏资源存在性。
- Brain MCP 重启后 Store 与幂等键仍成立。

## 8. P5 —— 无 Hermes 两条主路

### 8.1 self

```text
Agent → task_send(self) → Task submitted/working → artifact → completed
```

### 8.2 peer delegation

```text
Agent A → task_send(target B) → B task_list/claim → report/artifact/complete
```

验收必须在 Hermes Agent/dispatcher 不可用时仍全绿,证明中央协议不等于中央 Hermes 智能。

### 8.3 follow-up / retry

`/work retry <task-id> [补充要求]` 发送新 Message,Brain 创建**新 Task ID**,沿用旧 `contextId`,
`referenceTaskIds=[old-id]`。只保存直接引用,不展开传递闭包。同 context 可有多条并行 follow-up;
并发不以 context 冲突,只以 messageId 幂等。旧 terminal Task 永不改回 WORKING。

## 9. P6 —— Hermes adapter 与 legacy 迁移

> **实施结果:**Brain-owned Task 以 `created_by=oc-task:<task-id>` 可恢复绑定 Card;并发 submit
> 由 Task Store 单写事务串行化;Card/Run/Event 投影回 Task/TaskAttempt。adapter 写路径仅在
> `OC_TASK_ENABLED_BACKEND_REFS` 显式允许时开放;orchestrator 与 no-agent housekeeping 分别显式
> opt-in,thin 面保持关闭。housekeeping 负责 deterministic reconcile。
> active 非 OC Card 只生成虚拟 legacy Task,不批量写入 Task Store。`team_commit` 保持兼容,
> 等 P7 消费观测后再迁移。

### 9.1 新 Task 绑定 Hermes

- orchestrate Task 可选择 `infra://hermes-kanban`;
- Brain 先在一个 Task Store transaction 创建 parent Task + 可独立跟踪的 child Tasks/dependencies,
  再由 adapter 为 child 创建 Hermes Cards;不得先建整图 Card 再事后猜哪些该是 Task;
- adapter 调现有 `stage_plan/team_commit` 的兼容内核,保存 Task↔Card native refs;
- Hermes Card/Run/Event 映射到 Task status/OC substate/evidence;
- run-id 晚到完成仍由原子守卫拒绝,再转成 Task conflict event。

adapter import 铁律:`brain-mcp/native/task/backends/hermes_backend.py` 只能经既有
`native/hermes_native.py`/`native/kanban/kanban_tools.py` 调 Hermes,不得新增任何
`from hermes_cli import kanban_db` 站点。`selftest_hermes_contract.py` 继续守唯一反腐门。

Card 升 child Task 的判据:跨 Agent、独立权限/Artifact/生命周期、或 Cockpit 需独立跟踪。Hermes
同一 Agent 内部推理步骤保持 opaque Card。parent Task assigned/coordinated by Hermes;parent terminal
由 child Task 图确定性归并,不能靠 LLM 自报。

### 9.1.1 可恢复 binding saga

```text
Task/child SUBMITTED + binding=pending(同一 Store transaction)
  → Hermes adapter submit(task-id 作 idempotency key)
  → Card create transaction 同时写 created_by="oc-task:<task-id>"
  → adapter 收 native refs
  → binding=bound(CAS)
  → 才允许 Task 进 WORKING
```

P6 在启用写路径前必须给 Hermes 反腐层增加 `find_by_created_by` 契约与 selftest。崩在 Card create
之后、binding commit 之前时按 marker 找回并 upsert,不得盲重建。binding 状态闭集:
`pending|bound|unknown|failed|detached`;Doctor 报超时 pending/unknown。

远端 A2A 若 SendMessage 响应丢失,只有对端明确承诺 messageId 幂等/可恢复 correlation 才自动重试;
否则 binding=unknown,禁止赌式重发。

### 9.2 Legacy Card 虚拟 Task

- 不批量复制历史 Card 到 Task DB;
- active Card 以确定性 namespaced id 投只读 legacy Task;
- 缺 objective/success/context 就明确 unknown,不从 title 猜;
- Card 完成继续生成 run receipt,并可关联 Task receipt。
- legacy 虚拟 Task 不写 `tasks` 表;ID 必须 namespaced 且不可与 Brain-owned opaque ID 相撞。

### 9.3 `team_commit` 迁移

先保持 API,内部标记为 Hermes adapter;新 orchestrate 路径稳定后再让 `/work plan` 调 Task API。
没有消费观测前不删除。

## 10. P7 —— Cockpit“运行”迁移

### 10.1 私域与 contract

```text
BrainSnapshot.tasks?          新
BrainSnapshot.runs?           兼容
CockpitSnapshot.tasks         新(null=未知,[]=确认空)
TaskProjection                新
RunProjection                 deprecated/fallback
```

### 10.2 Panel

- `buildTasks()` 只做确定性状态与人分辨率投影;
- partner 在 Store/read-model 层按 projectRef∩exposure=public 裁剪;
- tasks 缺席才 fallback runs,两者同时在时不得合并重复项;
- backend internal refs 对 partner 删除。

### 10.3 Web

- 导航标签仍叫“运行”;
- 列表项显示 Task title/state/holder/agent/nextAction;
- Task detail 显示 objective/success/constraints/artifacts/evidence;
- backend=Hermes 才显示“查看 Hermes 执行图”;默认不展示 card/run-id;
- 新深链 `?v=task&task=<opaque-id>`,旧 `?v=run&run=<board>:<card>` 继续解析。

页面分层钉死:

```text
一级(始终):TaskProjection —— 系统级工作权威
二级(仅 Hermes backend):可折叠 execution detail / Hermes WebUI deep-link
兼容(P7 期间):tasks 缺席才以 RunProjection 列表顶替,不与 Task 列表混排
```

RunProjection 不成为 Task 的子真相;它只是 Hermes native attempt/detail 的旧人读投影。

### 10.4 验收

- Founder desktop/mobile + partner real-panel E2E;
- tasks unknown/empty/active/terminal/input-required/auth-required;
- backend down 但 Task Store alive 时页面仍诚实可用;
- 旧视觉基线只更新确实改变的 Runs 页面。

## 11. P8 —— Records / Artifact / Memory

> **实施结果:**housekeeping 从 Brain Task Store 只读 terminal facts,幂等写
> `records://task:<task-id>`;Record 只含 actor/outcome/project/task/Artifact refs,不读 history
> Parts 或完成正文。OC-managed Hermes Run receipt 以 `task://` 回链所属 Task,Task receipt 再把
> run receipt 当 backend evidence。completed Task 在 Cockpit 生成 project memory 候选,正文仍由人写,
> source 反链 Task receipt。runlog 仍未建,未把 Task history 冒充归档。

- Record type 增 `task`,target `task://<id>`;
- Task terminal receipt 记录 actor/outcome/project/artifact refs,不存正文;
- Hermes run receipt 作为 backend evidence,不再冒充整个 Task 结果;
- completed Task 可生成 project memory candidate,正文人写、反链 task receipt;
- runlog 未建前不把 Task history 冒充已归档。

## 12. P9 —— A2A HTTP binding(条件触发)

**触发条件:**出现一个真实、不走 MCP 的外部 A2A Agent(非 mock、非同进程测试),并能在隔离验证中
完成 AgentCard discovery → SendMessage → GetTask/更新 → terminal Artifact round-trip。只有“想以后接”
或只有 mock 不触发本 Phase。

- 同一 Brain MCP ASGI app 挂 `/.well-known/agent-card.json`、`/a2a/message:send`、
  `/a2a/tasks*`;
- 与 MCP binding 调同一 runtime/store/policy;
- TLS/auth/scope/extension negotiation/A2A-Version 全过官方 conformance;
- 不新建 service/container/port。

## 13. 兼容与退役顺序

| 发布 | 写路径 | 读路径 | 可回滚点 |
|---|---|---|---|
| R1 | 旧写不变 | tasks+runs 双出 | 关 tasks projection |
| R2 | self/peer 写 Task;Hermes 旧写 | Cockpit tasks-first/runs fallback | 禁新 task_send |
| R3 | `/work plan` 写 Task→Hermes adapter | 双读 | 切回 team_commit |
| R4 | Task/Records 闭环 | 旧深链仍读 | 保持 legacy adapter |
| R5 | 观测无旧 consumer | 停出 runs,继续解析旧 URL | 恢复 runs projection |

严禁 dual-write 同一状态到 Task Store 和 Kanban 后再“最后写赢”。Task Store 是系统级 Task authority;
Kanban 是 binding/native authority,二者用 adapter event + revision 对账。

## 14. 总测试矩阵

### 静态

- ADR/design validator + generated index drift;
- Task core schema/extension negative fixtures;
- Goal/Project/Team/Infra validators 全绿;
- Brain MCP layer/API boundary/selftests。

### 行为

- self/peer/orchestrated 三模式;
- terminal immutable + follow-up same context;
- idempotent messageId + concurrent CAS;
- create-self/delegate/orchestrate 权限矩阵;
- Hermes offline/direct Task alive;
- backend timeout/unknown 不变 empty;
- partner project scope 与 Artifact/refs 泄漏标记。

### 产品

- Panel smoke/contracts;
- Web lint/build;
- Playwright founder/partner/mobile/deep-link;
- 人眼审查 Task list/detail 基线。

## 15. 部署与跨机

1. 核心机先部署 task core + Brain MCP + Store migration/backup。
2. 核心机验 `task_send/get/list/cancel` 与 legacy Hermes adapter。
3. 北京机部署 Panel contract/tasks-first,保持 runs fallback。
4. 最后发布 Web。
5. 每个跨机阶段走新 handoff ticket;报告只贴最小日志,不含 Task history/密钥。

## 16. 停线条件

遇到任一项停止该 Phase,回到设计:

- 需要修改 A2A core schema/enum 才能表达需求;
- 需要 Goal/Project/Team/Infra 回写 `tasks[]` 才能查询;
- Task Store 与 backend 谁是 authority 说不清;
- worker 能借 create-self 越权 delegate/orchestrate;
- Cockpit 必须私建 DB 才能跨刷新;
- backend error 只能靠 LLM 猜状态;
- 为接第一个 peer 必须新建第二个 Brain/Task 服务。
