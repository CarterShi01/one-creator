# Context Protocol + 中心 Object DB — 详细实施计划

<!-- markdownlint-disable MD024 -->

> **状态：计划完成，尚未实施。** 基于 `one-creator@51f090968730340c933b48613f4f4a0f9e068eb9` 的
> current code 只读摸排编写。目标设计以
> [`context-interface.md`](../design/context-interface.md) 为准；本文件回答怎样安全抵达该终态。
>
> **范围纪律：**本轮先构造新主链，再切 authority，最后删除旧链。允许临时 shadow read/compare，
> 不允许长期 dual-write、dual-read、legacy fallback 或第二 Context truth。
>
> **不可逆动作：**Goal/Project authority cutover 与旧 WorkItem fresh cut 必须分别设人工确认门；未经
> backup、restore drill、shadow compare 和 E2E 通过，不得执行。

---

## 0. 最终目标

```text
                    domain/context.py
                    ContextProtocol
                           │
          ┌────────────────┼─────────────────┐
          ▼                ▼                 ▼
     GoalContext      ProjectContext    WorkItemContext
          │                │                 │
          ▼                ▼                 ▼
       Goal row         Project row       WorkItem row
       context_json     context_json      context_json
          └────────────────┴─────────────────┘
                           │
               $OC_STORAGE_ROOT/state/oc.db
                  owner/visibility 逻辑隔离
                           │
           ContextEnvironmentConfig + 执行现场
                           │
                           ▼
                  ContextEnvironment
                           │
             guide + inventory + instructions
                           │
                           ▼
                       ContextPack
                    ┌──────┴──────┐
                    ▼             ▼
              MCP Resource   Session boundary
                              Runner/Command/Gateway
                                    │
                                    ▼
                              SessionEnvelope
                                    │
                                    ▼
                              Hand/LLM Session
```

### 0.1 最终不变量

1. Context 是 `domain` 元协议，不是独立一级公民。
2. Context 无独立 ID；身份、owner、visibility、revision、状态与生命周期全部复用宿主。
3. Goal、Project、WorkItem 是首批 Context-enabled 对象；首版通过结构闸识别，不引入真实 mixin。
4. 每个宿主必须持有非空 `ContextConfig`；配置只保存实例差异，不保存静态 guide/instructions 或正文。
5. `ContextConfig.version` 是 schema version；并发只有宿主 `revision` 一个 CAS token。
6. `ContextEnvironmentConfig` 持久化；当前 principal/Hand/session/handle 只进入临时 `ContextEnvironment`。
7. `ContextProtocol.compile()` 是唯一 ContextPack 语义实现。
8. MCP Resource adapter 与 Session-boundary adapter 只运输/注入同一 ContextPack，不各自拼装。
9. 有稳定地址的读取只用 MCP Resource；搜索与复杂查询才使用 Tool。
10. 终态不存在 `context_read`、`context://index`、`ContextManager`、carrier registry 或
    `workitem.context.root_ref`。
11. Goal、Project、WorkItem 等结构化对象统一位于中心 Object DB；隔离由 owner、membership、visibility
    和认证上下文落实，不按 principal 复制 truth。
12. Project 文档、Work Unit、Backlog、Memory、Desk、Notebook、Session 保持各自正确 authority。

### 0.2 明确不做

- 不建立通用 Context CRUD、Context 表、Context 状态机或 `context_compile` Tool。
- 不建立万能 `objects(type, body_json)` 表。
- 不把 Project 文档、Memory、Desk、Notebook 正文塞进 SQLite。
- 不重造 A2A、MCP、Backlog mailbox、Provider Session。
- 不在本轮顺手迁 Team、Infra、Architecture authority。
- 不让 WorkItem Runner 自动写个人 Notebook。
- 不以“兼容”为由保留永久双轨。

---

## 1. Current code 摸排

## 1.1 Domain 元模型

当前 `domain` 已有两类元协议：

```text
domain/citizen.py   Citizen：字段、identity、store、引用、不变量、通用写机械
domain/manager.py   Manager：read/write/transition/append/amend/document/compile
domain/operation.py OperationSpec：目标、CAS、approval、validators、writes、exposure
domain/schema.py    字段/方法 → JSON Schema
domain/store.py     YAML stores + InjectedStore
domain/ops/         manifest generation、domain validation、结构自测
```

关键现状：

- `Citizen.__init_subclass__()` 在类创建期收集 annotations 和 fields；真实 mixin 会影响字段顺序及继承合并。
- `Manager.__init_subclass__()` 校验方法签名与 `OperationSpec` 一致。
- `InjectedStore` 已经提供“声明层不依赖 SQLite、Brain 注入实现”的正确方向。
- `gen-citizen-manifest.py` 仍用固定 `MANAGERS` 表生成八个 domain manifest，其中包含 ContextManager。
- `gen-domain-capabilities.py` 从 domain manifests 编译 Capability Catalog。
- `citizen_reflect.py` 已经完成：
  - 无地址 read/compile + write family → MCP Tool；
  - 有地址 read → MCP Resource；
  - 方法 docstring → tool description/summary；
  - 方法签名和 Citizen fields → input schema；
  - mutation → approval context、audit、`Manager.invoke()`。

这意味着 Context 不应新增第四种 operation 或第二套 reflector。

## 1.2 当前 SQLite

当前唯一连接入口是 `brain-mcp/kernel/oc_store.py`：

- schema version 4；
- WAL、`synchronous=FULL`、foreign keys、10 秒 busy timeout；
- 写事务使用 `BEGIN IMMEDIATE`；
- 当前主要表：`workitem`、`record`、`work_lease`、`session`、`run_event`、
  `runner_execution`、`runner_node`、`runner_kick`、`export_state`；
- 当前路径是 `storage://work.runtime-db` → `state/tenants/{principal}/oc.db`；
- 隔离大量依赖“连接到了哪个 principal 文件”，而非所有 SQL 都显式带 owner predicate；
- recovery export 当前主要证明 WorkItem/Record，不足以证明未来中心 Object DB 全量恢复。

切到中心库不能只改路径，必须同步修改 tenancy guard、schema、backup、doctor、activation 与 restore drill。

## 1.3 Goal 和 Project 当前 authority

Goal：

```text
goal/core/areas.yaml
goal/core/goals.yaml
goal/core/focus.yaml
```

由 `goal/model.py` 的 `YamlList/YamlDoc` 读写；`GoalManager` 反射 Goal/Area/Focus Resources 和 mutations。

Project：

```text
project/core/<slug>.yaml
```

由 `project/model.py` 的 `YamlDir` 读写；`Project.normalized()` 仍经过 materialize resolver；Project
visibility、WorkItem foreign key、Project Intent、Context Reader、Cockpit snapshot 等均消费它。

因此 Goal/Project 迁移策略是**导入并切 authority**，不能像旧 WorkItem 一样删除。

## 1.4 WorkItem 旧 Context 链

当前 WorkItem row 内保存：

```text
context.root_ref
context.revision
runtime.board_ref
runtime.root_card_ref
artifact_index_ref
```

创建链由 WorkItem id/project/title 生成 `work://<project>/<unit>`，再推导：

```text
Work Unit ref → board ref → root Card
Work Unit ref → artifact-index.yaml
Work Unit ref → spec/plan/acceptance/reports/outputs
Work Unit ref → retire/archive
```

`context.root_ref` 这个名字混淆了“Context identity”和“Work Unit authority identity”。终态必须保留 Work
Unit ref，但把它作为 `ContextConfig.sources[kind=work-unit]` 的 required immutable binding。

## 1.5 当前顶层 Context 和双读面

当前 `context/` 同时持有：

- `Carrier`、`ContextSlot`、`HarvestSpecial`；
- ContextManager 与 Memory/Desk extra mutations；
- Resource templates 和 ref schemes；
- carrier catalog compiler/validators；
- Project 六文种 schemas/templates/validators；
- WorkItem spec/plan/report templates；
- session/memory 说明。

Brain 读取面同时存在：

```text
context_read Tool
repo:// / work:// / memory:// / desk:// / artifact:// Resources
context://index 聚合 Resource
```

代码已经把 Resource 标成同一读取能力的正确 MCP 原语，Tool 是迁移兼容。终态要删除 Tool 和聚合母路由。

---

## 2. 目标数据模型

## 2.1 `domain/context.py`

首版提供纯 stdlib 类型与验证函数：

```text
ContextProtocol            typing.Protocol
ContextConfig              持久化实例差异
ContextEnvironmentConfig   持久化环境策略
ContextEnvironment         本次运行解析值
ContextGuide               类型级静态说明
ContextInventory           Sources/Sinks/Channels
ContextInstructions        执行纪律
ContextSource
ContextSink
ContextChannel
ContextPack                Hand-neutral 编译结果
SessionEnvelope            Subject + ContextPack + runtime policy
```

`ContextProtocol` 推荐形状：

```python
class ContextProtocol(Protocol):
    def guide(self) -> ContextGuide: ...
    def inventory(self, subject, environment) -> ContextInventory: ...
    def instructions(self, subject, environment) -> ContextInstructions: ...
    def compile(self, subject, environment) -> ContextPack: ...
```

`compile()` 的共享机械放纯 helper；具体 Protocol 实现可复用 helper，但不要求继承 ABC。

## 2.2 Context-enabled 结构类别

首版不新增 `ContextEnabledCitizen` Python 父类。结构条件是：

```text
Citizen 有 required context: ContextConfig 字段
+ owning Manager 声明 context=<ContextProtocol implementation>
+ domain static gate 通过
+ Object DB context_json NOT NULL + json_valid
```

首批只有 Goal、Project、WorkItem。Area、Focus、词表等不为目录对称而强制加入。

## 2.3 ContextConfig

目标逻辑形状：

```json
{
  "version": 1,
  "environment": {
    "session_policy": "current",
    "memory_scopes": ["project"],
    "desk_policy": "explicit-refs",
    "notebook_policy": "explicit-refs",
    "inheritance": ["project", "goals"],
    "explicit_refs": []
  },
  "sources": [],
  "sinks": [],
  "channels": []
}
```

规则：

- 无独立 `revision`；宿主 revision 是唯一 CAS token。
- 数组字段必须存在，可为空。
- 静态默认项不逐行复制进 DB。
- `inheritance` 有序去重；按宿主类型限制合法值。
- binding id 在 source/sink/channel 各自范围稳定唯一。

实例只允许：

1. 增加显式 binding；
2. 禁用 optional default source；
3. 收窄 audience/budget/scope/inheritance。

实例禁止：

- disable/replace required default；
- 改写默认 authority/operation；
- 放宽 visibility、approval、scope 或 tool policy；
- 存储正文、搜索结果、绝对路径、token、session id 或 runtime handle。

合并算法固定：

```text
类型默认
→ 实例 add/disable/narrow
→ authenticated ContextEnvironment 再收窄
→ 去重/预算/omission disclosure
→ ContextPack
```

冲突与放宽请求 fail closed，不使用 last-write-wins。

## 2.4 中心 Object DB

新增独立 store id，建议：

```text
oc.object-db
scope: global
path: state/oc.db
medium: sqlite
```

首批 typed tables：

```text
area
goal
focus
project
project_member
project_intent_node
project_intent_link
workitem
record
work_lease
session
run_event
runner_execution
runner_node
runner_kick
export_state
```

不建立万能 objects 表。Goal、Project、WorkItem 各自有 `context_json NOT NULL`；所有结构化对象显式携带
owner/visibility/revision 等需要的列。Project 共享通过 membership 表表达，不复制 row。

## 2.5 Work Unit binding

新 WorkItem ContextConfig 必须恰有一个 required immutable binding：

```json
{
  "id": "work-unit",
  "kind": "work-unit",
  "ref": "work://<project>/<unit>",
  "required": true
}
```

新增 pure helpers：

```text
parse_work_unit_ref()
work_unit_binding_of(workitem)
board_ref_for_work_unit()
artifact_index_ref_for_work_unit()
```

删除或重命名所有 `board_ref_for_context()` 一类混淆 API。

---

## 3. 一个 compiler、两个 adapter

```text
ContextProtocol.compile(subject, environment)
                │
                ▼
      ContextCompiler application service
        ├── host repository lookup
        ├── ContextEnvironment resolve
        ├── owner/membership/visibility narrowing
        ├── defaults + config merge
        ├── inheritance/ref composition
        ├── budget/dedupe/omitted
        └── plain JSON ContextPack
                │
       ┌────────┴────────┐
       ▼                 ▼
MCP Resource adapter  Session-boundary adapter
跨进程/按需读取        Runner/Command/Gateway 注入
```

### 3.1 Resource adapter

使用现有 `@read` + `citizen_reflect`：

```text
goal://<goal>/context
project://<project>/context
workitem://<project>/<workitem>/context
```

要求：

- MIME=`application/json`；
- 返回 plain dict；
- FastMCP response 可 `json.loads()`；
- unauthorized 与 nonexistent 同貌；
- Resource 注册不等于自动注入。

### 3.2 Session-boundary adapter

统一入口建议：

```text
compile_session_envelope(subject_ref, authenticated request context, receiver, budget)
  → Subject projection
  → ContextEnvironment
  → ContextPack
  → SessionEnvelope
```

Runner、Command、Gateway 不得自行分别调用 `guide/inventory/instructions` 拼装。

### 3.3 Tools

Tools 只承担：

- 宿主/ContextConfig typed mutations；
- 搜索；
- 无单一稳定 URI 的复杂查询。

不建立 `context_compile` Tool，不为同一 ContextPack 同时暴露 Tool 和 Resource。

---

## 4. 阶段依赖图

```text
P0 设计冻结
├── P1 ContextProtocol 基座
├── P2 中心 DB custody
└── P3 Current baseline/constructive tests

P1 + P2 → P4 Object repository/schema
P1      → P5 Project 文种归位
P4      → P6 Goal/Project importer + shadow compare
P4 + P5 + P6 → P7 Goal/Project Context Resources
P7 → P8 Goal/Project authority cutover
P4 + P8 → P9 WorkItemContext + Work Unit identity
P9 → P10 Runner ContextPack pilot
P7 + P10 → P11 Command boundary
P10 + P11 → P12 Gateway/Cockpit boundary
P9 + P10 + P12 → P13 WorkItem destructive fresh cut
P8 + P13 → P14 旧 Context/双读面退役
P14 → P15 Canon/restore/release closeout
```

并行规则：

- P1、P2、P3 可并行开发；
- P5 可与 P4/P6 部分并行；
- P11 与 P12 可在 compiler 稳定后并行；
- P8、P13、P14 是串行 cutover，不得互相并行。

---

## 5. 分阶段实施

## P0 — 决策与合同冻结

### 目标

在动代码前把所有不可逆边界写成机器可检的合同。

### 变更

- 新建 ADR，至少裁决：
  - Context 从一级公民降为 domain 元协议；
  - Context 无 ID；
  - 中心 Object DB 方案 A；
  - Goal/Project 导入切 authority；
  - WorkItem old data fresh cut；
  - Tool/Resource/Session boundary 分工；
  - Notebook 保持独立 authority。
- ADR `design_refs` 指向 Context、Storage、Runtime Storage、Citizen Object Model、Tenancy、Project
  Declaration、WorkItem Execution 等 current Canon。
- 将 [Context Protocol 设计](../design/context-interface.md) 中所有目标术语作为闭集。
- 记录 center DB store id、SessionEnvelope schema version、ContextPack schema version。

### 验证

```text
PYTHONUTF8=1 python project/documents/ops/validate-adr.py
python project/documents/ops/gen-design-index.py docs/design
```

### 完成门

- 不再出现独立 Context ID/lifecycle/CRUD；
- `ContextProtocol` 明确为 `typing.Protocol`；
- Context-enabled 明确为结构类别；
- ContextConfig 无独立 revision；
- 不存在未裁定的 dual-read/write 终态描述。

### 回滚

纯文档，可整体 revert。

---

## P1 — ContextProtocol 纯基座

### 目标

建立不依赖 Brain/MCP/SQLite 的第三元协议和反例闸，不改变任何线上 authority。

### 主要文件

```text
domain/context.py                         新增
domain/manager.py                         增加 context= 注册
domain/schema.py                          ContextConfig nested schema helper
domain/ops/validate_domains.py            Context static gates
domain/ops/gen-citizen-manifest.py        反射 context metadata
domain/ops/selftest_context_protocol.py   新增
domain/ops/selftest_context_manager.py    新增
```

### 实现

1. 定义全部 Context 类型；保持 stdlib-only。
2. `ContextPack`、`ContextInventory` 提供 `to_dict()`，只产 JSON-compatible 值。
3. `Manager.__init_subclass__(..., context=None)` 保存 `__context_protocol__`。
4. 静态校验：
   - protocol 方法存在；
   - Context-enabled host 有 required context field；
   - Source/Sink/Channel id 唯一；
   - ref 不含绝对路径；
   - sink operation 非空；
   - instance config 不可放宽默认规则。
5. 扩展 manifest projection：每个 domain 输出 Context Resource、Source/Sink/Channel 目录和 config schema
   指针；不再建立全局 Context manifest truth。
6. 保持 operation kind 闭集不变。

### 测试

反例至少覆盖：

- 缺 `guide/inventory/instructions/compile`；
- 缺 required context field；
- ContextConfig 带 session id/token/absolute path；
- duplicate binding id；
- required default 被 disable；
- approval/visibility 被放宽；
- sink 指向不存在 operation；
- Context Resource 使用 `context://`。

### 完成门

合法 Goal/Project/WorkItem 假实现可被反射；所有反例 fail closed；现有 domain 全测零回归。

### 回滚

尚无数据与 wire consumer，可删除新增基座。

---

## P2 — 中心 Object DB custody

### 目标

先建立可安全托管、备份和恢复的空中心 DB，再迁任何业务 truth。

### 主要文件

```text
storage/core/layout.yaml
storage/model.py
storage/api.py
storage/activation.py
storage/migration_core.py
storage/storage-ops/doctor.py
storage/storage-ops/*backup* / *restore*
docs/design/5-storage/storage.md
docs/design/5-storage/storage.md
```

### 实现

1. 新增 `oc.object-db`，global scope，路径 `state/oc.db`。
2. 新增独立 activation scope，不能假装沿用 tenant `work.runtime-db` 的激活证据。
3. 用 SQLite backup API 实现 online consistent backup。
4. Doctor 检查：
   - path/containment；
   - schema version；
   - integrity；
   - required tables/indexes；
   - owner/visibility null count；
   - orphan refs；
   - backup freshness；
   - restore sample receipt。
5. 建空根 restore drill：恢复到临时空根，跑 schema/integrity/semantic checks。
6. `work.runtime-db` 暂时保留，直到 P13。

### 验证

- Storage layout validator；
- fresh activation；
- DB backup → temporary restore；
- Doctor 在缺表、坏 schema、过期 backup、非法 owner 时红；
- 正常业务仍只使用旧 principal DB。

### 完成门

空中心 DB 可以创建、激活、备份、恢复并通过 Doctor，但尚无线上 writer。

### 回滚

删除未激活/空的 store；不触及旧 authority。

---

## P3 — 基线冻结与构造式测试夹具

### 目标

在迁移前记录当前 wire、数据和恢复行为，以结果等价而非实现相似作为后续门。

### 冻结内容

- Goal/Area/Focus Resources、mutations 和落盘语义；
- Project founder/partner Resources、mutations、lifecycle；
- WorkItem create/update/accept/cancel、revision OCC；
- Work Unit ref、Board ref、Artifact Index ref；
- `work_context` worker projection；
- Context Resources 与 `context_read` 当前消费者；
- current DB table counts/export/restore hash；
- Capability Catalog slices 和 MCP surface names。

### 产物

```text
brain-mcp/tests/fixtures/context-protocol-baseline/
domain/ops/selftest_context_baseline.py
brain-mcp/tests/selftest_context_baseline.py
```

不得存生产正文或 secret，只存合成 fixture 与 canonical hashes。

### 完成门

后续每个迁移 phase 都能证明哪些行为保持、哪些按设计有意改变。

---

## P4 — 中心 typed schema 与 Object Repository

### 目标

建立中心 DB 的 typed tables、事务和数据面逻辑隔离；仍不切 Goal/Project/WorkItem 线上流量。

### 主要模块

```text
brain-mcp/kernel/object_store.py          新唯一中心 DB kernel
brain-mcp/kernel/object_repository.py     typed repositories
brain-mcp/kernel/object_scope.py          owner/member/visibility guard
brain-mcp/app/wiring.py                   注入 repositories
domain/store.py                           复用 InjectedStore contract
```

### Schema

首版创建：

- `area`、`goal`、`focus`；
- `project`、`project_member`；
- `project_intent_node/link`；
- 新 `workitem`；
- 未来接收的 runtime tables；
- recovery/export bookkeeping。

每表用显式列和约束，不建万能 JSON 母表。Goal/Project/WorkItem 的 `context_json`：

```text
NOT NULL
CHECK(json_valid(context_json))
```

完整 ContextConfig 语义由应用层校验。

### 权限

每个 repository API 必须接收认证上下文，不接受 caller 自报 owner。至少证明：

- owner 可读写；
- Project member 可按 visibility 读取；
- 非成员 private object 与不存在同貌；
- public Project 对 partner 只返回允许字段；
- ContextConfig 只能请求/收窄能力，不能授权；
- 每个 Sink 最终仍由目标 operation 再授权。

### 完成门

Center repository 在合成数据上支持 CRUD/transition/CAS 和跨 owner 隔离，但没有线上业务 consumer。

### 回滚

丢弃 staging DB。

---

## P5 — Project 文档组件归位

### 目标

先把 Project 六文种规则从顶层 Context 公民移回 Project，不改变文档路径和 Git authority。

### 移动

```text
context/documents/core/*              → project/documents/schemas/*
context/documents/materialize/*       → project/documents/templates/*
context/documents/ops/*               → project/documents/ops/*
```

必要时 `domain` 只保留跨项目文档机制基类；Product/Design/ADR/Research/Runbook/Reference 的类型语义由
ProjectContext 拥有。

### 同步修改

- imports；
- CI path filters；
- install/scaffold；
- ADR/design index generators；
- validation commands；
- README 和 Canon 指针。

### 完成门

- 所有文档校验与生成器绿；
- 新项目 scaffold 不再依赖 `context/documents`；
- Project Git 正文路径零变化；
- 无第二份 schema/template。

### 回滚

纯 Git move，可独立 revert。

---

## P6 — Goal/Project importer 与 shadow compare

### 目标

将长期 Goal/Project 数据导入中心 DB，并持续证明新读面与旧 YAML authority 等价；尚不切 writer。

### 导入范围

- Area；
- Goal；
- Focus；
- Project；
- Project members；
- Project→Goal 关系；
- Project Intent nodes/links。

导入时为 Goal/Project 生成 required default ContextConfig，只存实例差异；多文种静态规则不复制进 row。

### Shadow compare

比较：

- row count；
- canonical per-record hash；
- active/paused/archived closed sets；
- owner/member/visibility；
- Goal→Area、Project→Goal links；
- founder/partner Resource payload；
- Project Intent query；
- WorkItem foreign-key closed sets；
- Project Memory scope resolution。

### 写纪律

此 phase 禁止 dual-write。旧 YAML 仍是唯一 writer；中心 staging DB 每次从冻结 snapshot 重建或显式重导。

### 完成门

连续多次全量 compare 零差异；异常 YAML、dangling ref、非法 member 会阻断导入。

### 回滚

删除 staging rows 和 import journal。

---

## P7 — GoalContext、ProjectContext 与 Resources

### 目标

实现首批 ContextProtocol 和统一 compiler，先提供按需 Resource，不注入任何 Agent Session。

### 主要文件

```text
goal/context.py
project/context.py
goal/manager.py
project/manager.py
brain-mcp/app/context_compiler.py
brain-mcp/app/context_environment.py
brain-mcp/app/*context_resources_api.py
```

### GoalContext

默认 inventory：Goal、Area、related Projects、active WorkItems、selected Memory、explicit refs。

### ProjectContext

默认 inventory：Project Model、Project Intent、六文种、Project Memory、related Goals、active WorkItems、
explicit Desk/Notebook refs。

### Resource

```text
goal://{goal}/context
project://{project}/context
```

由现有 `citizen_reflect.register_resources()` 注册；Manager `@read` 方法只调用同一 application service。

### 验证

- plain JSON dict；
- MIME 正确；
- founder/partner visibility；
- nonexistent/denied 同貌；
- deterministic output；
- budget/omission；
- required/optional merge；
- no body auto-load；
- no Session injection。

### 完成门

两种 ContextPack 可被 MCP Resource 读取，但没有任何 Runner/Command/Gateway 依赖它。

### 回滚

摘除 Resource 注册即可。

---

## P8 — Goal/Project authority cutover

### 目标

中心 Object DB 成为 Goal/Project 唯一结构化在线 authority，YAML 退出正常读写路径。

### 前置硬门

- P2 backup/restore drill 绿；
- P6 shadow compare 绿；
- P7 Resource 绿；
- 旧 YAML write surface inventory 完整；
- 人工批准 cutover 窗口。

### Cutover

1. 停 `goal_upsert`、`area_upsert`、`focus_update`、`project_upsert` 与 Project transitions。
2. 冻结 YAML snapshot 和 Git commit。
3. 最终导入并记录 source digest、row counts、canonical hash。
4. 切换 Goal/Project InjectedStore/repositories。
5. 切换所有消费者：
   - Resources；
   - Project visibility；
   - WorkItem foreign keys；
   - Project Intent；
   - Memory scope；
   - Cockpit snapshot；
   - materialize/checkup。
6. 恢复新 writer。
7. YAML 仅保留迁移 archive/Git 历史，不再被正常业务读取。
8. 删除 YAML write mechanics 和旧 refresh path。

### 验证

- Goal/Project read/write/transition；
- Project member/public/private；
- ContextConfig CAS；
- recovery export/restore；
- grep 在线代码不得读取 `goal/core`、`project/core`；
- 无 dual-write。

### 回滚

仅在新 writer 尚未接受外部写入前，可恢复冻结 YAML snapshot。正式开放新 writer 后，不允许局部回切旧
YAML；只能从中心 DB backup 整体恢复。

---

## P9 — WorkItemContext 与 Work Unit identity

### 目标

构造新 WorkItem schema 和 WorkItemContext，消除新路径对 `context.root_ref` 的依赖；旧数据仍未删除。

### 主要改动

- WorkItem `context` 字段变为 required ContextConfig；
- create 时写入唯一 required `work-unit` source；
- 新 Work Unit helper 成为唯一 ref 解析源；
- `runtime.board_ref` 从 Work Unit helper 推导/校验；
- Artifact Index 从 Work Unit helper 推导；
- Work Unit materialize/state/retire 从 ContextConfig 读取；
- egress/snapshot 改成明确 `work_unit_ref` 或 ContextPack，不再叫 `context_ref`；
- `board_ref_for_context()` 改名并消除旧调用。

### WorkItem Resource

```text
workitem://{project}/{workitem}/context
```

ContextPack 包含：

- WorkItem Subject 最小事实；
- WorkItem guide/instructions；
- Work Unit/Project/Goal refs；
- Card projection 的位置说明；
- sinks/channels；
- explicit refs；
- omitted/truncated。

### 构造式证明

在 isolated center DB 创建新 WorkItem，证明：

```text
create → Work Unit → root Card → DAG → lease → work_context
→ report/artifact → accept/cancel → retire
```

全部不读取旧 `context.root_ref`。

### 回滚

新路径 feature flag/assembly switch 可关闭；旧数据尚未改变。

---

## P10 — Runner ContextPack 打样

### 目标

以 Runner 为第一个真实 Session boundary，证明 ContextPack 确实进入 Agent，而不是停在 Resource/Catalog。

### 当前链

```text
work_next → work_context → driver.run(card, context)
```

### 新链

```text
work_next
→ work_context（继续只负责编译 Card DESCRIPTION/INHERITED/NOTES/dependency summaries）
→ Card 定位 WorkItem
→ compile_session_envelope(workitem_ref, receiver=worker)
→ 合并 Card projection
→ driver.run(card, SessionEnvelope)
```

### 不变量

- FINDING/ACCEPTANCE 不自动进入 worker prompt；
- Card scope 优先，不被 Project 长期材料淹没；
- 上游 Project/Goal 默认只给 ref；
- omitted/truncated 明示；
- Driver 不理解 ContextConfig，不拼 guide/inventory/instructions；
- Claude/Codex/Hermes adapter 只转换 SessionEnvelope 到 provider payload。

### 测试

- runner mock 断言实际 prompt 包含 Subject、Guide、Instructions、Inventory index、Card projection；
- 大量上游 refs 时保留 Card，产生 omitted；
- HITL 热/冷恢复不重复副作用；
- tool policy 不被 ContextConfig 放宽；
- checkpoint/resume；
- done summary 仍能进入下游 Card。

### 完成门

至少一个真实或高保真 mock 的 end-to-end Agent run 消费 ContextPack 并完成 Card。

### 回滚

只回退 Session-boundary adapter；保留新 Context Resource 和 compiler。

---

## P11 — Command Session boundaries

### 目标

让 `/work`、`/project`、`/ocgoal` 使用同一 compiler，不复制规则。

### 实现

- `/work` 选定 WorkItem 后取得 WorkItem ContextPack；
- `/project` 确定 Project ref 后取得 Project ContextPack；
- `/ocgoal` 确定 Goal ref 后取得 Goal ContextPack；
- 本地同进程直接调用 application service；远端可通过 `resources/read`；
- 命令正文仍负责阶段 workflow，不复制 Context guide；
- 无 subject 的临时对话不创建假 Context。

### 完成门

三条命令的 fixture 均证明 SessionEnvelope 注入；grep 无命令侧 Context 拼装副本。

### 回滚

摘除 command adapter，不影响 Resources。

---

## P12 — Gateway/Cockpit Session boundary

### 目标

在 Gateway run 创建前编译 ContextPack，完成第三个 Session boundary。

### 实现

```text
Action target ref
→ authenticated ContextEnvironment
→ compile_session_envelope()
→ Gateway input/structured metadata
→ Provider adapter
```

禁止发送：

- raw ContextConfig；
- Desk/Notebook handles；
- absolute paths；
- token/cookie；
- caller 自报 owner/visibility。

### 验证

- mock Gateway `/v1/runs` payload；
- partner/private denial；
- secret/path scan；
- Action target 不存在与无权同貌；
- Gateway 不自行拼装 Context；
- Cockpit snapshot 仍不持正文 truth。

### 回滚

关闭 Gateway Session adapter，不影响 compiler/Resources。

---

## P13 — WorkItem destructive fresh cut

### 目标

删除旧 WorkItem 与依附运行态，正式启用新 WorkItem schema；不迁旧 WorkItem 数据。

### 删除清单

对每个旧 WorkItem 生成不可变 deletion manifest：

```text
workitem row/ref/revision
work unit live/archive path
board + card count + root card
leases
run events
runner executions/checkpoints
artifact refs
pending/session anchors
recovery export paths
record refs（记录保留策略）
```

### 前置不可逆门

1. 所有旧 writer 停止；
2. deletion manifest 人工确认；
3. 旧 principal DB、Work Unit、Backlog、exports 完整 backup；
4. restore drill 绿；
5. 新 WorkItem E2E 绿；
6. cleanup dry-run 零未解释对象；
7. Goal/Project 已在中心 DB；
8. 新 Runner/Gateway Session 主链可用；
9. 无新代码依赖 `context.root_ref`。

### 执行

- 清理旧 WorkItem rows、lease/run/checkpoint；
- 清理或明确归档旧 Work Units/Backlog；
- 清理旧 WorkItem recovery export/export_state；
- Records 可保留历史 target ref，但 validator 必须把它视为历史引用而非 live orphan；
- 激活新 WorkItem writer；
- 删除 schema fallback、fixtures 和 compatibility parser。

### 完成门

- 新 WorkItem 全链 green；
- post-cut Doctor green；
- orphan scan green；
- `context.root_ref` 在运行代码中为零；
- 没有 dual reader/writer。

### 回滚

只能从 cutover 前全量 backup 恢复整个旧环境；不能局部恢复后与新数据合并。

---

## P14 — 旧 Context 与双读面退役

### 目标

删除顶层 Context 公民和所有迁移兼容读取面，收成每域 ContextProtocol + Capability Catalog。

### 内容归位

| 旧内容 | 目标 owner |
| --- | --- |
| Carrier/slots/harvest vocabulary | ContextProtocol typed declarations + Disclosure |
| Project documents | Project |
| WorkItem documents | WorkItem/Work Unit |
| Memory mutations | Memory |
| Desk mutations | Desk |
| Notebook refs/capture | Notebook |
| Session transcript | Hand/Provider/Execution |
| ref parsing | 各域 Resource boundary |
| budget/trim | Context compiler + Disclosure |
| global discovery | Capability Catalog + MCP resources list/templates |

### 删除

- ContextManager、context model/manager/domain manifest；
- `context_read` Tool；
- `context://index`；
- 手写 extra resource aggregation；
- carrier catalog compiler/validator；
- persona/surface/tool metadata；
- 旧 tests/fixtures/README/CI；
- `gen-citizen-manifest.py` 的 ContextManager 登记。

### 前置

所有消费者已经迁到：

- owner Resources；
- Context Resource；
- 统一 application service；
- Capability Catalog。

### 完成门

全仓运行代码搜索为零：

```text
ContextManager
context_read
context://index
context.root_ref
carrier-catalog
board_ref_for_context
```

搜索/复杂查询 Tools 仍保留，但不与有址 Resource 重复。

### 回滚

删除 release 宣告前可整体 revert；不得重新引入长期 compatibility layer。

---

## P15 — Recovery、Canon 与 release closeout

### 目标

证明新系统不仅能跑，还能恢复；把目标设计升级为 current Canon，并关闭旧 Canon。

### Recovery acceptance

从空根恢复并语义对账：

- center Object DB；
- Area/Goal/Focus；
- Project/member/Intent；
- WorkItem/runtime tables；
- Project documents；
- Work Units/Backlog；
- Memory；
- Desk；
- Notebook；
- Provider Home。

对 Context 额外证明：

- 恢复后相同 subject/environment 得到稳定 ContextPack hash；
- explicit refs 可解析；
- unavailable external authority 显式报错，不静默删 Source；
- backup/recovery 不成为正常读取 authority。

### Canon 更新

至少更新：

```text
docs/design/2-interfaces/context.md          draft → current / 接替旧 Context Canon
docs/design/2-interfaces/context.md
docs/design/2-interfaces/context.md
docs/design/1-citizens/citizens.md
docs/design/1-citizens/citizens.md
docs/design/5-storage/storage.md
docs/design/5-storage/storage.md
docs/design/2-interfaces/boundaries.md
docs/design/1-citizens/project-goal-intent.md
docs/design/1-citizens/workitem.md
docs/design/2-interfaces/interfaces.md
docs/design/2-interfaces/interfaces.md
```

旧 research/brief 继续作为历史，不当 current truth。

### Release 完成门

- 全量 domain/Brain/Storage/Runner/Cockpit tests；
- capability catalog 与 generated manifests无漂移；
- MCP Tool/Resource surface inventory符合目标；
- no secret/path leak；
- empty-root restore drill green；
- production smoke green；
- 没有旧 Context compatibility 路径。

---

## 6. Notebook 接入的阶段安排

Notebook 不阻塞 Context 核心。

### P7 前

只承认已有能力：

```text
notebook://{path} Resource
notebook_capture create-only inbox write
```

ContextConfig 允许 explicit notebook Source ref；不能扫描整个 Notebook。

### P7–P12

ContextSink 可以声明 `notebook-capture`，但：

- Worker 不自动执行；
- 只生成建议或由 Cockpit 显式调用；
- 必须保留 `source_ref` provenance；
- capture 仍只新建、不覆写、固定 inbox。

### 独立后续 phase

Notebook manifest/mutation contract 可单独补：

- truth owner；
- capture/promote/archive；
- owner/visibility；
- Git sync/recovery；
- Context sink approval。

不得因 Notebook 尚未完成独立 manifest 而拖延 ContextProtocol/Object DB 主链。

---

## 7. 测试矩阵

| 层 | 必测 |
| --- | --- |
| Domain | Protocol shape、ContextConfig schema、merge 反例、sink operation、host revision CAS |
| DB | schema migration、owner/member/visibility、cross-owner denial、transaction、backup/restore |
| Goal | Area/Goal/Focus import、Resources、mutations、ContextPack |
| Project | import、members、public/private、Intent、多文种 refs、ContextPack |
| WorkItem | create/update/accept/cancel、Work Unit、Board、Artifact、ContextPack |
| Execution | lease/run/outbox/checkpoint、Card handoff、runner resume |
| MCP | Tool/Resource 分流、JSON MIME、templates/list/read、not-found 同貌 |
| Session | Runner、Command、Gateway 三 boundary，Subject/Guide/Inventory/Instructions 分栏 |
| Budget | required 优先、optional omission、truncation disclosure、无全文默认注入 |
| External | Desk/Notebook explicit-only、Memory scope、Provider Session 不落 DB |
| Recovery | empty-root restore、semantic inventory、ContextPack deterministic hash |
| Cleanup | no legacy grep、no dual read/write、no ContextManager/index/tool |

---

## 8. 每个 phase 的提交纪律

- 一个 phase 可拆多个 commit，但每个 commit 必须可独立解释和 revert。
- 构造新路径与切 authority 分开提交。
- 数据 migration 脚本必须先有 `--dry-run`、inventory 和 hash compare。
- destructive script 默认拒绝运行，必须显式传人工确认 receipt/manifest digest。
- 禁止测试通过后顺手保留 fallback；删除 fallback 是同一 phase 的完成条件。
- 每个 phase 更新对应 current/draft design 的 `last_reconciled` 和代码锚点。
- Windows 本地跑文档 validator 时设置 `PYTHONUTF8=1`。

---

## 9. 推荐开工顺序

优先开工：

```text
P0 决策合同
P1 ContextProtocol 基座
P2 Object DB custody
P3 baseline tests
P4 center repository
```

第一里程碑：

> 空中心 DB 可恢复 + ContextProtocol 结构闸成立 + 合成对象可生成 ContextPack，尚未迁生产 truth。

第二里程碑：

> Goal/Project 完成导入和 authority cutover，ProjectContext/GoalContext Resources 可用。

第三里程碑：

> 新 WorkItem 从 ContextConfig 创建 Work Unit/Board，Runner 真正消费 ContextPack。

最终里程碑：

> WorkItem fresh cut 完成，顶层 Context 与双读面删除，空根恢复与全景 E2E 通过。
