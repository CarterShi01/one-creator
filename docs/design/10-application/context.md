---
doc: design
title: "Context：Task 执行记录与 Project 多文种知识"
status: current
summary: "Memory 同时承载 Task 范围执行记录与长期记忆；Project 按文种把长期文档单写到中央私有 Desk 或项目 Git。"
canon_ref: application
last_reconciled: "2026-09-07"
owns: [context-role, context-storage]
---

# Context：Task 执行记录与 Project 多文种知识

术语索引：[Task Context](../glossary.md#task-context)、[Task DAG](../glossary.md#task-dag)、
[Application](../glossary.md#application)、[authority](../glossary.md#authority)、
[principal](../glossary.md#principal)、[Storage Catalog](../glossary.md#storage-catalog)、
[owner Module](../glossary.md#owner-module)。

Context 不是独立业务实体，也不是每次调用前拼装的全库 prompt。它是围绕现有主体组织的可审查 Markdown，
并通过稳定 ref 渐进披露。当前有两条相互连接、但信任等级不同的主链：

```text
Task 执行链（本次工作，working / archived）
Kanboard Task/DAG ──生命周期──> Work
                         └──编译规则──> Memory Task Context Markdown

Project 知识链（跨任务，curated）
Task findings + 其他证据 ──提出候选──> Founder 审核 ──> Project 六文种文档
                                                    ├── Desk（默认，中心原子写入）
                                                    └── Project Git（清单 + commit 回执）
```

稳定地址如下：

```text
memory://global/<document>                              全局长期记忆
memory://project/<project>                             Project 长期记忆
memory://project/<project>/tasks/<task>/context        一次 Task 的执行记录目录
memory://project/<project>/tasks/<task>/context/<doc>  一份 Task 执行文档
project://<project>/context/<genre>/<path>              Project 多文种业务地址
desk://projects/<project>/documents/<genre>/<path>     Desk 物理目标的稳定显示地址
```

`memory://` 表示 Memory 是正文 owner，不等于所有内容都是长期事实。`scope=task|project|global`、具体路径和
`trust=working|archived|curated` 共同表达生命周期与可信度。Kanboard 只保存 Task、状态、依赖、评论和必要
meta/ref，不保存 Markdown 长正文。

## 1. Task Context

### 1.1 责任边界

- **Kanboard**：Task、状态、DAG 原生依赖、归档事实的唯一 authority。
- **Work Application**：创建/归档 Task 时控制 Context 生命周期；按 DAG 编译交接材料；决定哪些文档由流程管理。
- **Memory Module**：Task Context Markdown 的 owner，负责稳定 URI、正文存储、授权、按需 list/read。
- **Omnigent**：Session、transcript、terminal、files 的 authority；Task Context 不复制完整聊天和工作区文件。
- **Cockpit**：只做查询与导航；不维护 Task/Context 镜像，也不把正文批量塞进 Board。

Task Context 的物理目录由 Storage Catalog 的 `memory.task-context` 解析：

```text
durable/git/projects/<project>/tasks/<task>/context/
├── spec.md        # 仅 Root：整件事为什么做、边界与成功标准
├── brief.md       # 每个 Task：本节点执行契约
├── inherited.md   # 每个 Task：由直接前置 Task 的 findings 确定性重算
├── notes.md       # 执行 Agent：续做现场、临时判断与尚未收口事项
├── findings.md    # 执行 Agent：提供给人和直接下游的结论与引用
└── acceptance.md  # 执行 Agent：逐项验收证据
```

Root 是 Kanboard DAG 的唯一汇点，不是额外 WorkItem。`spec.md` 只属于 Root；`brief.md`、`inherited.md`
属于流程管理文档，Agent 不能覆写；其余三份由执行过程维护。单节点事项中，同一 Task 同时是 Root 和执行节点。

### 1.2 产生、交接与归档

1. Planning 产生整件事的结构化 spec，并拆成一张只有唯一汇点的原生 Task DAG。
2. `commit-plan` 创建 Task 与依赖，给 Root 写 `spec.md`，给每个节点写 `brief.md`；全部成功后才发布自动 Task。
3. 创建/续接 Session 前，Work 读取当前 Task 的直接依赖，并用它们现存的 `findings.md` 确定性重算
   `inherited.md`。这就是早期 Card 间 Context 交接的现行实现，不另造 mailbox、消息表或第二张图。
4. Agent 先读 `brief.md` 与 `inherited.md`，执行中维护 notes/findings/acceptance；Session transcript 只留引用。
5. Task 归档后 Context 不删除，读取面显示 `trust=archived`；它仍是“这次工作发生过什么”，不会自动变成
   下一次任务可以默认相信的 Project 知识。

无论自动还是人工执行，只有进入 Task 协作合同的 Session 才接收这套材料。automatic Session 在创建时自动
进入；空白创建或关联的人工 Session 保持普通现场，用户在 Task 详情显式点“进入 Task 协作”后，服务端重算
`inherited.md`、向原 Session 幂等投递合同，并把 policy id/version、Task revision 与 Context ref 写进 binding。
前端提示不是准入事实，Agent 不能通过绕开页面跳过合同。非 founder 把 Task 移到 done 时，服务端必须看到
非空 `findings.md` 和 `acceptance.md` 中独立的 `OC-ACCEPTANCE: PASS`；自动化使用完全相同的判定函数。

Root 归属永远从依赖边派生，因此 Task Context URI 不含 Root id。修复 DAG 边不会令文档地址失效。

### 1.3 查看与装载

- 任务看板继续只展示 Root，不随列加载 Context。
- Root 详情可直接打开 Root `spec.md` 或进入“空间 → 记忆 → 任务记录”。
- 任务记录必须先选 Project，分页列出包含 archived 在内的 Root；选择 Root 后才读取完整 DAG，选择具体
  节点后才读取它的 Context 六文档。
- Agent 只收到 Task ref 与 Context 根 ref，先 list 元数据再按需 read；禁止全项目正文预灌入 prompt。

## 2. Project 多文种长期 Context

Project 长期文档是经过筛选、改写并保留来源 ref 的知识，不是 Task 输出的自动拷贝。关闭 Task、`/learn`
或人工回流都不是它存在的必要条件；未来自动化可以提出候选，但写入仍必须遵守 Project 的文档政策。

固定文种为 `product / design / adr / research / runbook / reference`。每个 Project 持有一个带 revision 的
`document_policy`：总开关以及每个文种的 `enabled`、`location=desk|project-git`。新 Project 默认全部启用并
写 Desk；路由到 Git 必须显式选择。每个文种任一时刻只有一个写 authority，禁止双写和后台同步镜像。

### 2.1 Desk 目标

Desk 是 OC 中央管理的一棵私有文件夹，只浏览这棵目录，不能借 Desk API 浏览服务器其他目录或远端机器。
当前 Desk 只对 founder 开放，不加入共享/协作语义；共享区是未来 TODO。Project 文档的 Desk 位置是：

```text
durable/git/desk/projects/<project>/documents/<genre>/...
```

对外仍使用 `project://...` 业务 ref；`desk://...` 只解释实际落点。Desk 由 OC durable Git 托管，因此没有
原生 Git workspace 的项目也能获得可追踪、可备份的 Markdown 文档，并可在“系统 → 文件”中查看。

### 2.2 Project Git 目标

如果某个文种选择 `project-git`，实际正文只存在已确认 ProjectWorkspace 的 `docs/<genre>/...`，由该机器上
的 Agent 使用原生文件与 Git 工具编辑、提交和推送。中央 Project Context API 只返回目标 workspace、Machine
和相对路径，不读取或镜像正文；workspace 未确认时明确显示不可用。通常 `design` 适合留在代码仓，其余文种
是否进入 Git 由每个 Project 自己决定。

### 2.3 从 Task 提升为 Project 知识

Agent 不能直接改写 curated Project 文档。它通过 Project Role 提交一个 `KnowledgePromotion` 候选：候选必须
属于一个现存、未归档 Task，至少引用该 Task 的 `findings.md`，其他 source ref 也必须位于同一 Task Context。
候选正文继续存放在该 Task 的 `promotions/<promotion-id>.md`；Project ObjectDB 只保存状态、目标、来源、策略
版本、CAS revision 与回执，不在 Kanboard 或元数据表复制长正文。

```text
pending ──Founder reject──> rejected
   └─────Founder approve──> Desk: applied
                        └─> Project Git: approved ──commit receipt──> applied
```

- pending 会生成一条可在“今日”处理并直达 Project“知识提升”的信号；审核完成后由同一 producer resolve。
- Desk 审批由中心服务原子写入，已存在文件必须携带预期 etag，最终文档追加 promotion、Task 和 source refs。
- Project Git 审批只产生不可变 application manifest（workspace、相对路径、正文摘要和来源）；目标 Machine 上的
  Agent 写入并提交后，必须回传匹配 manifest 的 commit receipt，OC 才把候选标记为 applied。
- rejected、approved 与 applied 都保留，构成从 Task 执行事实到长期知识的可审计链；审批不改变原 Task Context。

可调整的流程判断必须位于 owner Module 的 `policies/`：Work 决定交接与完成证据，Hands 决定 Session 激活
消息，Project 决定提升来源/目标/溯源，Automation 决定派发与运行信号。Application 只执行这些决定并记录
policy id/version，不能把策略散落回 HTTP、MCP、Prefect 或前端。

### 2.4 兼容与迁移

旧 `project.docs` 文档在迁移期只读兼容：当新 Desk 目标为空时可以读取旧内容，但所有新写入只去 policy
声明的唯一目标。旧 principal Desk 必须先盘点冲突再并入中央 Desk；迁移程序不能静默覆盖同名文件。

## 3. 不变量

1. Kanboard 不存 Context 长正文，Memory 不拥有 Task 生命周期或 DAG。
2. Task Context 出现在 Memory 中不代表它已提升为长期事实。
3. Project 文档按文种单写；Desk 与 Project Git 之间不做隐式双写、回写或镜像。
4. 稳定业务 ref 不暴露物理根目录；所有本地持久路径通过 Storage Catalog 解析。
5. Task 间交接只沿 Kanboard 直接依赖读取；Project 沉淀必须保留来源 Task/Memory ref，不能丢失 provenance。
6. Cockpit 按 Project → Root → Task → Document 渐进下钻，正文按需读取。
7. Agent 对 curated Project 文档没有直接写工具；所有新知识先形成 Task 内候选，再经 Founder 决策和目标回执。

代码锚点：`oc_app/modules/memory/adapters/task_context.py`、
`oc_app/modules/memory/application/service.py`、`oc_app/modules/work/application/service.py`、
`oc_app/modules/project/context_storage.py`、`oc_app/modules/project/domain/document_policy.py`、
`oc_app/modules/project/application/knowledge_promotion.py`、`oc_app/modules/project/policies/knowledge_promotion.py`、
`oc_app/modules/workspace/adapters/desk.py`。
