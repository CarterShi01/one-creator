---
doc: design
title: "Task 执行发布与 Project Resource"
status: current
summary: "Work 以 Execution Role 和 Publication 收口 Task 结果；Task Context 与长期知识都使用 Project Resource 地址，Root 再提交受治理的知识提升。"
canon_ref: application
last_reconciled: "2026-10-21"
owns: [context-role, context-storage]
---

# Task 执行发布与 Project Resource

术语索引：[Task Context](../glossary.md#task-context)、[Task DAG](../glossary.md#task-dag)、
[Application](../glossary.md#application)、[authority](../glossary.md#authority)、
[principal](../glossary.md#principal)、[Contexture](../glossary.md#contexture)、
[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、[Root Task](../glossary.md#root-task)、
[Object DB](../glossary.md#object-db)、[Storage Catalog](../glossary.md#storage-catalog)。

Context 不是独立业务实体，也不是每次调用前拼装的全库 prompt。它是围绕 Project 和 Task 组织、可按需读取
的 Resource。Execution Role 说明 Agent 怎样使用材料，Publication 说明结束前怎样留下可复核结果；它们不
取代正文 owner、业务校验或审批状态机。

```text
Task 执行链（working / archived）
Kanboard Task/DAG ──Root 判定──> Work Execution Role
                                   ├── Project Task Context
                                   └── Publication ──> findings + acceptance

Project 知识链（curated）
Root findings + 其他证据 ──> KnowledgePromotion ──> Founder 审核
                                                 ├── Project Resource
                                                 └── Project Git + commit receipt
```

## 1. 稳定地址与兼容边界

```text
project://<project>/context/notes/<path>                   项目笔记
project://<project>/context/resources/<path>               通用资源与原长期记忆
project://<project>/context/<genre>/<path>                 Project 六文种
project://<project>/work/tasks/<task>/context              一次 Task 的执行目录
project://<project>/work/tasks/<task>/context/<document>   一份 Task 执行文档
```

新写入和新合同只生成 `project://`。`memory://project/.../tasks/.../context/...` 与早期 `kanban://.../context`
仅由 Task Context decoder 作为迁移期读入别名接受，不再代表一个 Memory owner。Kanboard 保存 Task、状态、
依赖、评论和必要 ref，不保存 Markdown 长正文。

## 2. 执行与发布 Role 图

```text
OC Application
├── WorkRole
│   ├── PlanningRole
│   ├── TaskExecutionRole
│   │   └── TaskPublication
│   └── RootTaskExecutionRole
│       └── RootTaskPublication
│           ├── TaskPublication
│           └── ProjectKnowledgePublication
├── Team → professional Role tree
└── ProjectRole → ProjectKnowledgeRole
```

Role 图是静态能力声明，不复制运行时 Task DAG，也不保存 Project、Task、Session、Attempt 或审批状态。
Team 的 Role、Skill、Tool 仍由 Team 声明；Agent 只是承担 Role 的运行主体。

普通 Task 进入 `work/task-execution`；DAG 唯一汇点进入 `work/root-task-execution`。Work 只依据 Kanboard
下游依赖派生的 `dag.role` 选择入口，多汇点或未知图失败关闭。Session 收到 execution ref 后先 open Role，
Contexture 再渐进披露 publication ref；open 不执行 Tool，也不把自然语言指令冒充完成保证。

## 3. Task Context

### 3.1 责任边界

- **Kanboard**：Task、状态、DAG 原生依赖和归档事实的唯一 authority。
- **Work Application**：控制 Context 生命周期、编译直接依赖交接、执行完成门。
- **Project Resource adapter**：保存 Task Context Markdown，提供稳定 ref、授权和按需 list/read/write。
- **Omnigent**：Session、transcript、terminal 和 files 的 authority；Context 不复制完整聊天或 workspace。
- **Cockpit**：查询和导航，不维护 Task/Context 镜像，也不把正文批量塞进 Board。

每个 Task 的目录固定为：

```text
project://<project>/work/tasks/<task>/context/
├── spec.md        # 仅 Root：整件事的边界与成功标准
├── brief.md       # 每个 Task：节点执行契约，流程管理
├── inherited.md   # 直接前置 Task findings 的确定性编译，流程管理
├── notes.md       # 执行续做现场
├── findings.md    # 给人和直接下游的结论与引用
└── acceptance.md  # 逐项验收证据
```

Root 是 Kanboard DAG 的唯一汇点，不是额外 WorkItem。`spec.md`、`brief.md`、`inherited.md` 由流程维护，
Agent 不能覆写；其余文档由执行过程维护。单节点事项中，同一 Task 同时是 Root 和执行节点。

### 3.2 产生、交接、完成与归档

1. Planning 产生结构化 spec，并拆成只有唯一汇点的原生 Task DAG。
2. `commit-plan` 创建 Task 与依赖，给 Root 写 spec，给每个节点写 brief；全部成功后才发布 automatic Task。
3. 创建或激活协作 Session 前，Work 只读取直接依赖的 `findings.md`，确定性重算当前 Task 的
   `inherited.md`；不建立 mailbox、关系表或第二张图。
4. Agent 按需读取 brief/inherited，执行中维护 notes；transcript 只留引用。
5. Publication 写 findings 与 acceptance。非 Founder/automatic 完成仍要求非空 findings 和独立的
   `OC-ACCEPTANCE: PASS`，因此漏读指令不能绕过完成门。
6. Task 归档后 Context 不删除并变为只读，`trust=archived` 只说明这次工作发生过，不自动成为长期知识。

automatic Session 创建时自动进入 Task 协作；空白人工 Session 和关联现场默认保持普通工作台。用户显式选择
“进入 Task 协作”后，服务端重算 inherited、幂等投递合同，并把 Task revision、Context ref、execution ref、
publication ref 和 policy receipt 写入 binding。release 只解除引用，不删除上游 Session。

## 4. Project 长期知识

长期文档必须经过筛选、改写并保留来源，不是 Task 输出的自动拷贝。只有 Root 的
`ProjectKnowledgePublication` 能从本次 affair 提出六文种候选；普通节点先把结果交给直接下游。

固定文种为 `product / design / adr / research / runbook / reference`。Project 的 revisioned
`document_policy` 为每个文种选择 `project-resource` 或 `project-git`，任一时刻只有一个写 authority。

候选正文保存在 Root Context 的 `promotions/<promotion-id>.md`；Object DB 只保存状态、目标、来源、策略版本、
CAS revision 和回执：

```text
pending ──Founder reject──> rejected
   └─────Founder approve──> Project Resource: applied
                        └─> Project Git: approved ──commit receipt──> applied
```

- Project Resource 目标在批准时原子写入；已存在文件必须带预期 ETag。
- Project Git 目标只产生不可变 manifest，目标 Machine Agent 提交后回传匹配回执。
- rejected、approved、applied 都保留来源链；审批不改变原 Task Context。
- Root done 不等待异步审核；pending/approved 不得伪装成 applied。

## 5. 渐进披露与产品视图

- Work 看板只加载 Root 卡片和有界计数；选择任务后才读取 DAG，再选择节点读取 Context。
- Project 与 Work 复用同一 Project Tree；Task 不形成另一棵目录。
- Project Resource 页面在同一树中显示 Project、目录和页面；搜索命中仍需通过正文读取授权。
- 原“记忆中心”能力由 Project Resource 搜索、Task Context 视图和 Knowledge Promotion 入口承接，不保留
  Memory Tab 或第二份索引。
- Agent 只收到 Task ref 和 Context 根 ref，先 list 元数据再 read 目标正文。

## 6. 不变量

1. Kanboard 不存 Context 长正文；Project Resource 不拥有 Task 生命周期或 DAG。
2. Task Context 不因出现在项目目录中而成为 curated 知识。
3. Project 文档按文种单写；Project Resource 与 Project Git 不隐式双写或镜像。
4. 稳定业务 ref 不暴露物理根；所有持久路径由 adapter/Storage Catalog 解析。
5. Task 交接只沿直接依赖；长期沉淀必须保留来源 Task/Resource ref。
6. archived Task Context 只读；所有写入继续执行授权、路径、大小与 CAS 检查。
7. Agent 对 curated 文档没有绕过治理的直接写工具。
8. Role containment 不复制 Task DAG、Team Role 或运行状态。
9. ordinary/root 只由 Work 从 Kanboard DAG 派生；UI、Hands、Automation 不重新判断。
10. Publication 是收尾责任的渐进披露，不是自动回调或存储 owner。

代码锚点：`oc_app/modules/work/application/task_context.py:1`、
`oc_app/modules/work/application/service.py:1`、`oc_app/modules/work/policies/task_collaboration.py:1`、
`oc_app/modules/project/adapters/openviking_resources.py:1`、
`oc_app/modules/project/context_storage.py:1`、
`oc_app/modules/project/application/knowledge_promotion.py:1`、
`oc_app/modules/project/policies/knowledge_promotion.py:1`、
`oc_app/capabilities/work/execution.py:1`、`oc_app/capabilities/work/publication.py:1`、
`oc_app/capabilities/project/knowledge_role.py:1`、`oc_app/capabilities/project/publication.py:1`、
`hands/task_sessions/application.py:1`。
