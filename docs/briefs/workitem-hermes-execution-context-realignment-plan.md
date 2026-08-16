# WorkItem × Hermes 执行 × Context 重整实施计划

> **状态:** draft-for-review
>
> **目标:** 把 OC 从“WorkItem = Brain-owned A2A Task + Hermes 可选 backend”的双运行内核，
> 收敛为“WorkItem 管业务与共享 Context，Hermes Kanban 管本地 Task/DAG/Run，agentgateway
> 管 MCP/A2A/LLM 通信边界”。
>
> **本计划明确包含:** 重写 WorkItem、迁移 Context/Artifact、收口 Workflow、切换 Cockpit、
> 删除一级 `task/`、删除 Brain Task Store、删除全部 `task_*` MCP 接口、删除伪 A2A AgentCard/
> Task capability 投影、清理文档与部署件。
>
> **本计划明确不包含:** Cockpit 到私域 Hermes WebUI 的低摩擦跳转、反向代理、深链、跨区
> 操作代理。原因是能访问公网 Cockpit 的终端不一定能访问私域 WebUI，这个问题需要单独从
> 身份、网络区和操作委派重新设计，不能顺手塞进本轮。

---

## 0. 决策摘要

### 0.1 最终概念模型

```text
Project
└─ WorkItem                         OC 业务对象 + 最小持久 Context 单元
   ├─ objective / success / constraints / labels
   ├─ execution policy             允许/偏好的 Role 与 Hand，不保存实际执行事实
   ├─ contextRootRef               指向项目内一整个 WorkItem 目录
   ├─ artifactIndexRef             指向正式产物索引
   └─ rootCardRef
         ↓
      Hermes Root Card             本地执行图锚点
         ├─ Card @pm
         ├─ Card @architect
         ├─ Card @dev
         └─ Card @qa
              ↓ task_links
         Hermes Run                一次执行尝试
              ↓ worker lane
      Hermes / Claude Code / Codex / remote MCP
```

### 0.2 唯一 authority

| 信息 | 唯一 authority |
|---|---|
| WorkItem 身份、业务状态、执行约束、引用 | `$HERMES_HOME/projects/<project>/workitems/<id>.yaml` |
| WorkItem 共享 Context 与角色产出正文 | `<project>/docs/work/<id>-<slug>/` |
| 本地 Task 状态、Task DAG | Hermes `tasks` + `task_links` |
| 本地执行尝试 | Hermes `task_runs` |
| Role/Profile 间交接 | Card body + done parent handoff + comments + run history |
| Hand/Engine 间交接 | 同一个 Card 的 `build_worker_context`，不另造文档 |
| 正式 WorkItem 产物目录 | WorkItem 目录中的 `artifact-index.yaml`，只存引用 |
| 固定执行图模板 | `workflows/*.yaml` |
| Workflow 一次运行的实际图 | WorkItem root 下的 Hermes Card DAG |
| MCP/A2A/LLM 网络通信治理 | agentgateway |

### 0.3 六条不可违反的不变量

1. **WorkItem 不等于 Task。** WorkItem 是一次完整业务改变；Task/Card 是一个 Role/Profile
   可以独立执行和完成的节点。
2. **本地只有一个 Task 内核。** 状态、依赖、claim、retry、Run 都归 Hermes Kanban；OC 不再
   维护第二套 SQLite Task Store。
3. **Card 不是第三个业务概念。** 本地语境下 `Task` 的物理表示就是 Hermes Card；`Run` 是一次
   Attempt。
4. **持久 Context 最小到 WorkItem。** Card body 是从 WorkItem Context 裁出的执行 brief；它是
   快照和交接载荷，不是第二份 Context authority。
5. **Workflow 是模板，不是第二个 runtime。** Workflow 只能生成 Hermes Task DAG；运行状态
   不得留在 Workflow 自有 checkpoint/state machine。
6. **A2A 只在真实远端 authority 边界出现。** 当前无真实远端 A2A peer，因此不保留本地 A2A
   Task Plane。未来由 agentgateway + 薄 worker-lane adapter 接入，不恢复本地 Task Store。

---

## 1. 现状问题与删除闭包

### 1.1 现状重复了同一个执行内核

| Brain 本地 Task Plane | Hermes Kanban |
|---|---|
| `tasks` | `tasks` / Card |
| `task_dependencies` | `task_links` |
| `task_attempts` | `task_runs` |
| Brain Task 状态机 | Card 状态机 |
| lease + heartbeat | claim + heartbeat |
| `task_artifacts` | result / run metadata / attachments |
| `HermesTaskBackend` 同步 | dispatcher 原生执行 |

这不是“协议抽象更完整”，而是同一事实两份 authority。`HermesTaskBackend` 只能持续修补两份状态
之间的一致性，无法消除双写本身。

### 1.2 必须删除的旧 MCP 接口（前次清单曾容易漏掉的部分）

以下 **8 个接口整组删除**，不保留兼容别名：

```text
task_send
task_get
task_list
task_cancel
task_claim
task_report
task_artifact
task_complete
```

删除面不只在 `brain-mcp/intent/control/task_api.py`，还包括：

- `brain-mcp/server.py` 的 import 与 `task_api.register(...)`；
- `brain-mcp/gate/persona.py` 的 `TASK_INTENTS` / `BOT_TASK_INTENTS` / surface 并集；
- `brain-mcp/gate/surface.py` 的 task 工具禁用断言；
- `brain-mcp/tests/selftest_persona.py`、`selftest_layering.py`、`selftest_task_api.py`；
- `oc-cockpit/panel/src/work-items.ts` 的 `task_send` 编译；
- `oc-cockpit/panel/src/bot/tools/registry.ts` 的 `tools: ["task_send"]`；
- Panel smoke、Web E2E、mock Brain 的 `task_send` 工具清单；
- semantic inventory 与 Brain README 的 8 个工具声明。

替代接口是业务级 `workitem_*`，不是把旧 `task_*` 换一个名字继续暴露 Task 生命周期。

### 1.3 必须保留的 Hermes 执行接口

以下接口继续作为 Hand 的执行面，不能随 Task Plane 一起误删：

```text
work_next
work_context
work_signal
work_alive
work_report
```

它们复用 Hermes 原生 Card/Run 生命周期。最终验收必须证明这 5 个接口、bridge run-id 守卫、
父卡 handoff、远程附件取回均无回归。

---

## 2. WorkItem 协议

### 2.1 WorkItem 是什么

WorkItem 是“一次完整、可验收的业务改变”。它可以跨多个 Role、多个 Hand、多个 Card 和多个
session，但只有一个业务目标、一个共享 Context 根和一个整体接受结论。

WorkItem **不直接拥有**：

- `assignedAgentRef`（单人分配属于 Card）；
- Task 状态机；
- Task DAG 边；
- Run/Attempt；
- 实际参与过的 Role/Engine/Hand 列表；
- 每张 Card 的结果正文；
- A2A `contextId`。

### 2.2 稳定引用

```text
workitem://<project-slug>/<workitem-id>
```

建议 ID 为服务端生成的全局唯一值，例如 `wi_<uuid>`。目录名使用：

```text
docs/work/<workitem-id>-<short-slug>/
```

目录 slug 只用于人读，身份只认 `workitem://` 引用和 manifest 中的 `id`。

### 2.3 WorkItem manifest v1

```yaml
schema_version: 1
id: wi_...
project_ref: project://one-creator
title: 重整 WorkItem、Hermes 执行与 Context
objective: 消除本地双 Task 内核，并把业务 Context 收口到 WorkItem
goal_refs: []
success_criteria:
  - 本地 Task/DAG/Run 只有 Hermes 一份 authority
  - Cockpit 只展示 WorkItem 业务视图
constraints:
  - 不把 Hermes WebUI 暴露到公网
labels:
  kind: refactor
  intent: simplify
  source: founder
  impact: high
  urgency: normal
  risk: high
  horizon: this-cycle
  tags: [workitem, context, hermes]

context:
  root_ref: repo://one-creator/docs/work/wi_...-workitem-context
  revision: null

execution_policy:
  coordinator_role_ref: agent://cto
  required_role_refs: []
  allowed_role_refs: []
  preferred_hand_refs: []
  allowed_hand_refs: []
  workflow_ref: null

runtime:
  board_ref: kanban://one-creator
  root_card_ref: null
  binding_state: pending
  last_error: null

artifact_index_ref: null
status: active
created_by_ref: principal://founder
created_at: "..."
updated_at: "..."
revision: 1
```

### 2.4 字段分类

| 字段 | 类型 | 规则 |
|---|---|---|
| `id/project_ref/created_at/created_by_ref` | 身份真相 | 创建后不可变 |
| `title/objective/goal_refs/success_criteria/constraints/labels` | 业务真相 | `accepted/canceled` 后不可变 |
| `context.root_ref/revision` | Context 指针 | 内容不复制进 manifest |
| `execution_policy.*` | 规划约束 | 只表达允许/偏好，不表达执行事实 |
| `runtime.*` | WorkItem ↔ Hermes 绑定真相 | 由服务更新，不接受客户端任意写 |
| `artifact_index_ref` | 正式产物索引指针 | 接受前必须可解析 |
| `status` | 业务生命周期 | 与 Hermes Card 状态正交 |
| `revision` | CAS | 每次写递增，防并发覆盖 |

### 2.5 Role / Hand 约束语义

- `required_role_refs`: WorkItem 规划必须覆盖的职责，例如安全审查；空表示无强制角色。
- `allowed_role_refs`: 若存在则是闭集；缺省/空表示由 coordinator 按 roster 决定。
- `preferred_hand_refs`: 软偏好，例如优先 Codex Windows；不可用时允许改派。
- `allowed_hand_refs`: 硬约束，只用于登录态、数据驻留、生产权限等真实限制；缺省/空表示不锁 Hand。
- 实际参与的 Role/Hand 从 root Card 子图和 `task_runs` 派生，**禁止回写 manifest 数组**。

Role 到 Engine/Hand 的默认映射继续由 Team/Infra authority 决定。WorkItem 不新增 `engine://` 轴；
只有无法由 Role 推导、且确实影响执行结果时才填写 Hand 约束。

### 2.6 业务生命周期

WorkItem v1 只保留：

```text
active → accepted
   └──→ canceled
```

- `active`: 业务改变仍在推进；root Card 是否 ready/running/blocked/done 是派生执行状态。
- root Card done 且 WorkItem 仍 active：Cockpit 显示“待整体验收”，不偷偷改业务状态。
- `accepted`: 人明确接受整体结果，要求 root Card 已 done、成功判据有证据、Artifact Index 可读。
- `canceled`: 业务改变取消；服务归档 root 子图中仍未终态的 Card。

---

## 3. WorkItem 两层落点（不是双写）

### 3.1 运行索引

```text
$HERMES_HOME/projects/<project>/workitems/<workitem-id>.yaml
```

只存 §2 manifest。选择这里是因为：

- WorkItem 是动态对象，不能像 Goal/Project 一样要求每次先改中央慢变声明；
- Brain 三个实例已经 RW 挂载 `hermes-home`；
- Cockpit 创建不需要给公网 Bot 容器项目 workspace 写权；
- 该目录已纳入 hermes-home 的 git/备份策略；
- 一项一个 YAML，易 diff、易恢复、无需新数据库。

实现要求：临时文件 + `os.replace` 原子写、进程锁、`revision` CAS、schema 校验后写入。严禁用
JSONL 追加模拟更新，也不新增 SQLite。

### 3.2 共享 Context 与产出目录

```text
<project>/docs/work/<workitem-id>-<slug>/
├─ context/
│  ├─ spec.md                    # PM 单写
│  ├─ plan.md                    # Architect 单写
│  └─ acceptance.md              # 整体验收口径与最终结论
├─ outputs/
│  ├─ pm/
│  ├─ architect/
│  ├─ dev/
│  ├─ qa/
│  └─ <other-role>/
├─ reports/
│  └─ <role>/
└─ artifact-index.yaml           # 只存正式产物引用，不复制正文
```

这个目录由拿到项目 workspace 的 Hermes/CC/Codex Card 创建和维护，不由 Brain/Cockpit 容器直接写。
Brain 只保存 `repo://` 指针。为让 ContextReader 和 Cockpit 只读正文，需要给 Brain 三实例增加：

```yaml
- ${HANDS_WORKSPACE:-../../oc-hands-workspace}:/workspace:ro
```

只读挂载，不扩大公网 Bot 的写面。

### 3.3 为什么需要文档

文档不是 Hand 传输补丁。以下情况才落 WorkItem 目录：

- 需要跨多个 Task 共同引用；
- 需要跨 session 长期成立；
- 需要人审、git diff、版本追踪；
- 是业务决策、方案、验收或正式交付物；
- Task 完成后仍有引用价值。

纯执行进度、失败重试、父子交接留在 Hermes Card/Run；换 Hand 不触发复制文档。

---

## 4. Context 与 Artifact 重构

### 4.1 四种边界的 Context 机制

| 边界 | 机制 | 是否另落交接文档 |
|---|---|---|
| 同 Role、同 Card 重试 | Card body + prior runs + comments | 否 |
| Role A → Role B | parent summary/metadata 自动进入 child worker context | 否 |
| Hermes → CC/Codex Hand | `work_context()` 复用同一 `build_worker_context()` | 否 |
| 远端 MCP Agent | Card brief 经 agentgateway 作为 MCP 参数发送 | 只在 WorkItem 层已有正文，不为传输复制一份 |

### 4.2 Card brief

每张 Card body 是 WorkItem Context 的任务切片，最少包含：

```text
WorkItem ref
当前 Task 目标
当前 Role
相关成功判据
硬约束
需要读取的 context refs
期望输出与验证标准
```

动态拆解继续复用 Hermes decomposer：root Card body 由 WorkItem manifest + Context refs 编译；Hermes
读取实时 profile roster，生成自足 child body。固定 Workflow 的每个节点 prompt 必须满足同一 brief
要求。

不新增 TaskBrief 网络协议或第二个 Context store。需要远端 MCP 调用时，将上述 Card brief 作为结构化
工具参数；远端打不开的 `repo://` 内容由调用方裁片内嵌或换成授权 URL。

### 4.3 `tasks.md` 退役

`tasks.md` 当前描述了第二份 Task 分解与 DAG。目标模型中 DAG authority 已是 Hermes `task_links`，因此：

- 从 `context/core/genres.yaml` 删除 `tasks` 工作文种；
- 删除 `context/materialize/templates/work/tasks.md`；
- 退役 `write-tasks` skill 与 roster binding；
- `spec.md` 保留业务需求与验收；`plan.md` 保留结构方案，不列运行状态；
- 已安装项目的旧 `tasks.md` 一版兼容期只读/警告，不批量删除历史文件；
- validator 不再要求或生成 `tasks.md`，也不得从它重建 Hermes DAG。

### 4.4 工作面 frontmatter

所有 WorkItem 文档把：

```yaml
card: "..."
```

迁为：

```yaml
workitem_ref: workitem://<project>/<id>
```

目录身份由 `<workitem-id>-<slug>` 与 `workitem_ref` 一致性校验。`owner` 单写者纪律保持不变。

### 4.5 Artifact Index

```yaml
schema_version: 1
workitem_ref: workitem://one-creator/wi_...
artifacts:
  - artifact_id: context-reader
    title: Context Reader 实现
    producer_card_ref: kanban://one-creator/735
    producer_role_ref: agent://dev
    refs:
      - repo://one-creator/brain-mcp/native/context/context_reader.py
      - repo://one-creator/brain-mcp/tests/selftest_context_read.py
    summary: 实现注册表驱动的授权读取
    verified_by_refs:
      - repo://one-creator/brain-mcp/tests/selftest_context_read.py
```

规则：

- 一个 Artifact 是一个可独立命名和验收的逻辑交付物，不等于一个文件；
- 源码留原目录，索引只存 refs；
- Hermes attachment 是运行附件，只有显式进入 Artifact Index 才成为 WorkItem 正式产物；
- Index 由 coordinator/最终验收 Card 单写，其他 Role 通过 Card completion metadata 提交候选 refs；
- `workitem_accept` 前必须存在且通过 schema 校验。

### 4.6 `artifact://` 迁移

新格式保持全局 WorkItem ID：

```text
artifact://<workitem-id>/<artifact-id>
```

`brain-mcp/native/context/context_reader.py` 改为：

1. 通过 WorkItem Store 找到 `artifact_index_ref`；
2. 按调用者 project visibility 校验；
3. 读取 Artifact Index；
4. 展开允许的 `repo://` / `memory://` / `https://` refs；
5. 继续服从现有 8 refs、12KB 默认、24KB 上限和路径穿越防护。

删除 `task_runtime` / `task_store.EXTENSION_URI` 依赖和 `application/a2a-artifact+json` 命名。兼容期旧
`artifact://<task>/<artifact>` 返回 `not_found`，因为 Task Plane 未部署，不做无数据迁移壳。

---

## 5. WorkItem ↔ Hermes Root Card

### 5.1 创建 saga

`workitem_create` 的顺序固定：

1. 校验 Project/Goal/Role/Hand refs 与 labels；
2. 生成 WorkItem ID 和 manifest，`runtime.binding_state=pending`；
3. 原子写入 WorkItem Store；
4. 在 Project 对应 board 查 `created_by=oc-workitem:<id>`；
5. 没有则以同一个值作 `idempotency_key` 创建 root triage Card；
6. Card body 写入 WorkItem 核心 brief 与 `context.root_ref`；
7. CAS 更新 `root_card_ref` 和 `binding_state=bound`；
8. 任一步失败保留可恢复状态，重试先查 marker，绝不重复建 root Card。

`brain-mcp/native/kanban/kanban_tools.py:create()` 需扩充 `triage/workspace/project` 等原生参数，但仍只
调用 Hermes `kanban_db`，不另建状态表。

### 5.2 成员 Task 判定

Hermes 原生 decomposition 让执行 Cards 沿 `task_links` 最终汇入 root。一个 Card 属于 WorkItem，
当且仅当它是 root，或从 root 沿 `child_id → parent_id` 回溯依赖闭包可达；输出边仍保持真实执行方向。

- 不在 WorkItem manifest 保存 `memberTaskRefs[]`；
- Workflow 实例化与动态拆解都必须把所有节点接入 root 子图；
- 新增只读 `workitem_graph(root_card_ref)`，在 Hermes DB 中做有界遍历；
- doctor 检查 Workflow/协调器声称创建的 Card 不得成为 root 图外孤儿；
- Cockpit 的 Task 数、Role/Hand、blocked、进度全部从该图派生。

### 5.3 取消与接受

`workitem_cancel`：

- 在一个确定性操作中遍历 root 依赖闭包；
- 按离 root 最远优先归档非终态 Card，最后归档 root；
- run-id 守卫继续拒绝晚到完成；
- 成功后把业务状态置 `canceled`。

`workitem_accept`：

- root Card 必须 done；
- `artifact_index_ref` 必须存在且 schema 绿；
- 成功判据必须有证据或显式说明；
- 原子写 `status=accepted`；
- 生成 metadata-only WorkItem Record，正文仍留 WorkItem 目录。

---

## 6. Workflow 收口

### 6.1 唯一定义

```text
Workflow Definition = 可复用的 Hermes Task DAG 模板
```

Workflow 不拥有运行状态。一次触发先产生一个 WorkItem，再把模板实例化为该 WorkItem root 下的
Hermes Card DAG。

### 6.2 v1 改造

修改 `workflows/scripts/workflow.py`：

- `instantiate` 必须接收/生成 `project_ref` 与 WorkItem；
- 复用 WorkItem 创建 saga 创建 root triage Card；
- 用 Hermes `decompose_triage_task(root, children=...)` 一次性物化节点和边；
- `role` 继续 1:1 映射 Card `assignee`/Hermes profile；
- `parents` 继续映射 `task_links`；
- `workflow_template_id/current_step_key` 只作追溯标签；
- 删除独立 completed anchor Card，WorkItem root 就是审计和收口锚；
- 同一个 `run_id` 重试必须返回同一个 WorkItem/root graph。

### 6.3 v2 退役

删除：

- `workflows/scripts/workflow_v2.py`；
- `workflows/scripts/selftest_workflow_v2.py`；
- `workflow.py` 中 `nodes:` shape 分支；
- Workflow MCP 中 v2 同步执行/输出处理。

迁移 `idea-top3-to-cto`：

```text
定时/事件脚本 → 经 agentgateway 取 top3 → 创建一个 WorkItem → root Card 交 cto 动态拆解
```

纯 tool/code/LLM 自动管线若未来确有复用需求，另名 `Automation` 评估；本轮不预建新一级模块。

### 6.4 Workflow 与 Context

Workflow 模板只描述相对稳定的 Role、prompt 与 DAG。每次实例化时，将当前 WorkItem ref、成功判据、
约束、Context refs 注入每个节点 brief。模板禁止内嵌 WorkItem 实例状态或绝对 Card ID。

---

## 7. MCP、agentgateway 与未来远端 Agent

### 7.1 当前路径

当前远端 Agent/能力优先作为 HTTP MCP 叶子：

```text
Hermes Card / Role
→ MCP worker/tool call
→ agentgateway per-profile route
→ remote MCP Agent
→ summary/artifact refs
→ 同一个 Hermes Run/Card
```

agentgateway 已负责聚合、per-profile 收窄、工具 RBAC、凭证、跨机桥和 OTel。OC 不再为这个路径保留
A2A Task Store。

### 7.2 真实 A2A peer 的触发条件

只有同时出现以下需求，才新增 `a2a-worker-lane` adapter：

- MCP 请求返回后远端工作仍长期运行；
- 远端生成并持有自己的 Task ID；
- 需要远端查询/取消/订阅；
- 需要 `input-required` / `auth-required`；
- Artifact 分批流式产生；
- 远端是独立安全域和 Task authority。

届时：

```text
Hermes Card
↔ thin A2A worker-lane adapter
↔ agentgateway A2A route
↔ remote A2A Task authority
```

本地只保存 `localCardRef ↔ remoteTaskRef` 绑定，仍不恢复一级 `task/` 或 Brain Task Store。

### 7.3 本轮不做的 A2A 件

- 不给 agentgateway 增加虚构 A2A route；
- 不生成不完整 AgentCard；
- 不 pin/复制 A2A proto；
- 不维护 A2A extension schema；
- 不实现本地 A2A HTTP server；
- 不把普通 Role/Profile 冒充远端 A2A Agent。

---

## 8. Cockpit 目标面

### 8.1 Cockpit 只展示 WorkItem

新快照字段：

```typescript
workitems: WorkItemProjection[] | null
```

`WorkItemProjection` 包含：

- WorkItem 业务字段与 labels；
- `business_status`；
- 派生 `execution_state`；
- Task 总数、done/running/blocked 数；
- 当前 Role/Hand；
- 异常摘要；
- Context/Artifact refs；
- `execution_surface_ref: hermes-webui://kanban`（语义引用，不承诺浏览器可达）。

不包含完整 Card DAG、Run 日志、Card 编辑字段和 A2A state enum。

### 8.2 创建表单

移除唯一 `assigned_agent_ref`，改为：

- coordinator Role；
- required/allowed Roles；
- preferred/allowed Hands；
- 可选 Workflow；
- 业务目标、成功判据、约束、labels。

Panel 的 `workitem.create` 从 `task_send` 改调 `workitem_create`。

### 8.3 执行细节边界

Cockpit 只提示：

```text
详细拆卡、DAG、重试、reassign、评论和 Run 历史在 Hermes WebUI 管理。
```

本轮不实现：

- 公网 Cockpit → 私域 WebUI 深链；
- Tailscale Serve 自动跳转；
- Panel 代理 WebUI 操作；
- Cockpit 内 Task 编辑器；
- 跨区 unblock/retry/reassign 快捷按钮。

### 8.4 兼容切换

发布期先让 Core 同时输出：

```text
workitems: 新 WorkItemProjection
tasks: 旧字段（仅兼容旧 Cockpit，一个发布周期）
```

Cockpit 切到 `workitems` 后，下一阶段删除 `tasks`。由于 A2A Task Plane 尚未生产启用，兼容字段不做
新双写，只把 WorkItem 投影复制到旧字段并明确 deprecated。

---

## 9. 分阶段实施

### W0 决策冻结与基线取证

**改动**

1. 新建 ADR 0081，supersede ADR 0077；只修正 ADR 0079 中 `task_send`/A2A WorkItem 部分，不整体
   supersede Bot 架构。
2. 新建 canonical `docs/design/1-citizens/workitem.md`。
3. 将 `docs/design/1-citizens/workitem.md` 改为 superseded 指针页，保留旧 URL，禁止继续当 current canon。
4. 冻结本计划 §0 的六条不变量。
5. 核查生产 `OC_TASK_DB`、Task receipt、Task backup 是否存在真实数据；若有，先导出清单和 metadata-only
   Record，再删除；若无，留下“零数据”验收证据。
6. 准备一次性只读导出器 `tools/export-retired-task-store.py`：输出到
   `$HERMES_HOME/tasks/retired/<timestamp>/{tasks.jsonl,artifacts.jsonl,bindings.jsonl,REPORT.txt}`。
   JSONL 只保留协议元数据、状态、refs、时间戳和关联键；Message/history/Artifact 正文不复制。导出后
   逐表记录行数与源 DB SHA256，原 DB 只改名归档，不在同一发布中物理删除。

**验收**

- ADR validator 绿；
- canon 唯一；
- Task Store 数据处置有明确报告；导出行数与源表行数一致，或明确证明 DB 不存在/零行；
- 未开始改 runtime。

### W1 WorkItem contract 与文件 Store

**新增**

```text
workitem/
├─ __init__.py
├─ api.py
├─ README.md
├─ core/
│  ├─ workitem.schema.json
│  ├─ artifact-index.schema.json
│  └─ labels.yaml
├─ .gen/workitem-contract.v1.json
├─ materialize/compile/gen-contracts.py
└─ workitem-ops/validate_workitems.py

brain-mcp/native/workitem/
├─ workitem_store.py
├─ workitem_service.py
└─ workitem_errors.py
```

`labels.yaml` 从 `task/core/work-item-labels.yaml` 迁移，值零改动，先保兼容读取。

**测试**

- schema 正负例；
- ID/ref、Project/Goal/Role/Hand 外键；
- 原子写、CAS 冲突、重启恢复；
- 一个坏 manifest 不拖垮其它 WorkItem list；
- `.gen` hash 漂移门。

### W2 WorkItem MCP 与 root Card saga

**状态（2026-07-31）**：dev-complete；vendor-free 契约、saga、surface、Records、mounts 与 Compose
门已通过。裸 Windows host 无 `hermes_cli`，真实 Hermes runtime 的 create/recover/subgraph/cancel 仍须在
core 部署前检执行。

**新增接口**

```text
workitem_create     Bot + Founder
workitem_get        Founder
workitem_list       Founder
workitem_update     Founder
workitem_accept     Founder
workitem_cancel     Founder
```

Hands 不获得这些工具；执行手继续只用 `work_*`。

**修改**

- 新增 `brain-mcp/intent/control/workitem_api.py`；
- `persona.py/surface.py/server.py` 注册 WorkItem surface；
- 扩 `kanban_tools.create()` 原生参数；
- 实现 root Card marker/idempotency/recovery；
- 实现 root graph 只读遍历和整图取消；
- 新增 WorkItem metadata-only accepted/canceled Record。

**验收场景**

1. 同 request/id 重试只产生一个 manifest + 一个 root Card；
2. Card 创建成功、manifest 更新前进程崩溃，重试可恢复；
3. 不存在的 Project/Role/Hand fail-closed；
4. WorkItem 创建不要求唯一执行 Agent；
5. cancel 后旧 Run 的晚到完成被 Hermes run-id 守卫拒绝；
6. accept 在 root 未 done 或 Artifact Index 不存在时失败。

### W3 WorkItem Context 与 Records 迁移

**状态（2026-07-31）**：dev-complete。Project × WorkItem 文档协议、`tasks.md` 退役、scaffold、
WorkItem Artifact reader、carrier/TS contract、team 分发与 Brain RO mounts 已通过离线/Compose 门；core
部署前检仍须在真实容器内各读一个外部项目 Artifact 与 `repo://one-creator/docs/work/...`。

**修改**

- `context/core/genres.yaml`：`card` → `workitem_ref`，退役 `tasks`；
- work-doc schema、templates、validator、index generator；
- `write-spec/write-plan/write-report/records-protocol` skills；
- roster 删除 `write-tasks` binding；
- 新 WorkItem 目录模板；
- Brain 三实例挂载 `/workspace:ro`；
- `context_reader._artifact()` 改读 WorkItem Artifact Index；
- `context/core/carriers.yaml` 的 artifact authority/scope/lifecycle；
- `.gen/context-protocol.v1.json` 与 Cockpit context contract。

**兼容**

- 旧 `card:` 和 `tasks.md` 只读警告一个发布周期；
- 安装器仍识别旧项目布局；
- 新建 WorkItem 一律只用新布局。

**验收**

- `repo://` 能读 WorkItem context；
- `artifact://<wi>/<artifact>` 能展开正式 refs；
- Partner 看不到 private Project；
- 路径穿越、未知 Artifact、坏索引都 fail-closed；
- Hand 的 `work_context` 结果与原生 worker 继续一致。

### W4 Workflow 收口

**状态（2026-07-31）**：dev-complete。v1 模板已绑定 WorkItem/root saga，并经 Hermes native
decomposition 适配；v2 state/checkpoint runtime 已物理删除；idea-top3 改为 agentgateway trigger
直接创建 cto-owned WorkItem root。vendor-free 编译/恢复/取消/MCP 门通过，真实 Hermes DB 仍须 core
部署前检验证一次完整 template graph。

**修改/删除** 见 §6。

**验收**

- v1 template 每次实例化恰好创建一个 WorkItem/root graph；
- template parents 与 Hermes task_links 一致；
- 无 Workflow 自有运行状态；
- `idea-top3` 能经 agentgateway 创建 WorkItem 并交 cto 动态拆解；
- `rg '^nodes:' workflows/*.yaml` 为空；
- `workflow_v2.py` 不存在。

### W5 Cockpit 切换

**Core**

- 新 `projection/adapters/workitems.py`；
- `CockpitSnapshot.workitems`；
- root graph 聚合；
- founder/partner 构造式白名单。

**oc-cockpit**

- `contract/work-item.ts` 扩成独立业务契约；
- 删除 `TaskProjection = WorkItemProjection`；
- `panel/src/work-items.ts` 改调 `workitem_create`；
- Bot manifest/registry/router 改绑定；
- `TasksDomain/TaskDetail` 改为 `WorkItemsDomain/WorkItemDetail`；
- 移除 A2A state/substate/attempt/backend 文案；
- 保留高层 Hermes 执行摘要与语义 surface ref；
- 更新 smoke 与 Playwright E2E。

**部署顺序**

1. Core 先发 `workitems + deprecated tasks`；
2. Panel/Web 切 `workitems`；
3. 验证生产快照；
4. Core 下一提交删 `tasks` 兼容字段。

### W6 删除本地 A2A Task Plane（含 MCP 接口）

**同一提交内的安全顺序**

1. 先让 Context、Records、Projection、Cockpit 全部只依赖 WorkItem/Hermes，新路径测试全绿；
2. 从 `server.py`、persona/surface、housekeeping、snapshot、Panel manifest 拆掉旧消费者和注册点；
3. 删除 compose env/mount、Infra provider/doctor、Team Task capability 投影；
4. 运行 import smoke，证明没有模块再 import `task_store/task_runtime/task_api/hermes_backend`；
5. 最后删除 `task/`、`brain-mcp/native/task/`、`task_api.py` 和 Task 专属测试；
6. 重生 semantic/inventory/contract 产物，再跑零残留门。

禁止先删 provider 文件再逐个修 ImportError；W6 即使是一个 commit，工作区内也按以上顺序执行。

**删除目录/文件**

```text
task/
brain-mcp/intent/control/task_api.py
brain-mcp/native/task/
brain-mcp/native/records/task_outcomes.py
brain-mcp/tests/selftest_task_*.py
```

**删除接线**

- `_paths.py` 的 native/task 路径；
- `_repo.py` 的 `task_api()`；
- `server.py` 的 task import/register；
- `persona.py/surface.py` 的 8 个 task 工具；
- `housekeeping_tick.py` 的 Task reconcile/receipt sync；
- compose 的 `./task` mounts 与全部 `OC_TASK_*` env；
- `infra` 的 `brain-task-store`、task backend provider/schema/API/doctor；
- Team hands 中 `task.capabilities/delegate_to`；
- 伪 AgentCard 生成、`.gen/agent-cards` 与相关 E2E；
- Task receipts（保留 Hermes Run receipts 和新增 WorkItem receipts）；
- Task semantic cards、inventory refs、README 工具表；
- Task CI workflow 与所有 contract conformance tests。

**零残留门**

```text
rg 'task_send|task_get|task_list|task_cancel|task_claim|task_report|task_artifact|task_complete'
rg 'OC_TASK_|TaskStore|HermesTaskBackend|A2A WorkItem|Brain-owned A2A'
```

只允许在 superseded ADR/历史 research/reference 中命中；当前代码、canon、README、compose、测试必须为零。

### W7 Canon、Semantic、部署清理

更新：

- `CLAUDE.md` Task Plane 常驻说明；
- `docs/design/{concept-hierarchy,context-plane,control-plane,execution-model,opc-cockpit,
  semantic-handbook,system-model,system-topology,team-meta-model,command-surface,card-sources}.md`；
- `docs/design/README.md`；
- Context/WorkItem/Hermes Task/Run/Worker Lane semantic cards；
- `brain-mcp/projection/semantic/dist/*` 与 Cockpit resource copy；
- `infra/core/components.yaml` 和生成视图；
- `docs/TODO.md`，删除已撤销的 P9/A2A HTTP/Task receipt 项。

ADR 0077 保持 append-only；新 ADR 与 current design 负责解释现状。

---

## 10. 验收矩阵

### 10.1 Core

```bash
python context/context-ops/validate_carriers.py --selftest
python context/materialize/compile/gen-contracts.py --check
python workitem/workitem-ops/validate_workitems.py --selftest
python workitem/materialize/compile/gen-contracts.py --check
python workflows/scripts/selftest_workflow.py
python brain-mcp/tests/selftest_worker_context.py
python brain-mcp/tests/selftest_bridge.py
python brain-mcp/tests/selftest_runs_projection.py
python brain-mcp/tests/selftest_context_read.py
python brain-mcp/tests/selftest_persona.py
python brain-mcp/tests/selftest_layering.py
python docs/adr/scripts/validate-adr.py docs/adr
```

本机 vendor/Python 3.8 已知失败仍按 `origin/master` 对照，不把环境失败伪装成回归。

### 10.2 agentgateway

```bash
python external/gateway/agentgateway/gen-gateway-config.py --selftest
python external/gateway/agentgateway/gen-gateway-config.py --check
```

本轮不新增 A2A route；现有 MCP per-profile route 数和工具 authz 不得漂移。
`workitem_*` 属 Brain 控制面，继续直连 Brain MCP，**不进入 agentgateway leaf 聚合配置**；因此删除
`task_*`、新增 `workitem_*` 均不应改变 agentgateway 的 target/route 数。若生成配置出现变化即视为
意外耦合并阻断发布。

### 10.3 oc-cockpit

```bash
# 各包使用自身 node_modules
panel: tsc + smoke
gateway: tsc + smoke
web: oxlint + build + Playwright
```

重点 E2E：

- 创建 WorkItem 不要求 assigned Agent；
- required Role / allowed Hand 校验；
- WorkItem 聚合显示 root graph 的进度、Role、Hand、blocked；
- Partner 不收到 private refs、Card ID、Hand/Infra 细节和私域 surface；
- UI 不再出现“A2A Task”“Task backend”“Attempt lease”；
- UI 明确把细粒度管理归 Hermes WebUI，但不渲染假可达链接。

### 10.4 Compose / Infra

```bash
docker compose config
python infra/infra-ops/validate.py
python brain-mcp/tests/selftest_mounts.py
```

确认：

- 没有 `./task` mount；
- 没有 `OC_TASK_*`；
- 没有 brain-task-store doctor；
- `/workspace` 对 Brain 三实例是 RO；
- Hermes board/bridge/agentgateway 配置不变。

---

## 11. 提交与回滚策略

每个 W 阶段独立 commit，禁止把“新 WorkItem 可用”和“旧 Task 删除”压进同一提交。

建议顺序：

```text
W0 docs decision
W1 workitem contract/store
W2 workitem MCP/root-card
W3 context/artifact/records
W4 workflow
W5a core dual projection
W5b cockpit switch
W5c remove compatibility field
W6 remove local A2A Task Plane
W7 canon/semantic/infra final cleanup
```

回滚边界：

- W1-W4 可回滚代码，已有 WorkItem YAML 与 Hermes Cards 不删除；
- W5 Cockpit 可临时回读 deprecated `tasks` 字段；
- W6 前必须确认生产 Task Store 无独占数据；
- W6 后不通过恢复 Task Store 回滚，只通过 git 回退整个 W6 commit；
- WorkItem Store 与 Hermes DB 在部署前分别做备份；
- 任何迁移脚本必须 dry-run、幂等、输出逐项报告。

---

## 12. Review 清单

请在开工前确认以下决策：

- [ ] WorkItem manifest 运行索引落 `hermes-home/projects/<slug>/workitems/`；正文不放这里。
- [ ] 项目 `docs/work/<wi>/` 是共享 Context 与角色产出的唯一正文目录。
- [ ] WorkItem 不保存实际 Task/Role/Hand 数组；只存执行约束和 root Card ref。
- [ ] 本地 Task/DAG/Run 唯一 authority 是 Hermes Kanban。
- [ ] `tasks.md` 退役，固定/动态 DAG 都只落 Hermes `task_links`。
- [ ] Workflow v2 runtime 退役，Workflow 只保留 Hermes DAG 模板语义。
- [ ] 全部 8 个 `task_*` MCP 接口删除，Hands 继续使用 5 个 `work_*` 接口。
- [ ] 一级 `task/`、Brain Task Store、Task receipts、伪 AgentCard/Task capabilities 全部删除。
- [ ] 当前远端能力默认走 agentgateway MCP；没有真实 peer 就不建 A2A route。
- [ ] 未来真实 A2A peer 只新增薄 lane adapter，不恢复本地 A2A Task Store。
- [ ] Cockpit 只展示 WorkItem 和高层执行摘要；细粒度管理留 Hermes WebUI。
- [ ] 本轮不解决公网 Cockpit 到私域 WebUI 的低摩擦访问问题。

以上全部确认后，W0 才进入 accepted，后续实施不再重新讨论核心模型，只处理代码中暴露出的局部约束。