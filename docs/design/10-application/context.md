---
doc: design
title: "Context Role 与长期协作环境"
status: current
summary: "Context 是 Goal、Project、WorkItem 持有的 child Role；它按派生类 instruction 渐进披露，并把长期或跨机器协作信息读写到明确的 Storage authority。"
canon_ref: application
last_reconciled: "2026-08-26"
owns: [context-role, context-storage]
---

# Context Role 与长期协作环境

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Capability](../glossary.md#capability)、
[Adapter](../glossary.md#adapter)、[Object DB](../glossary.md#object-db)、
[Storage Catalog](../glossary.md#storage-catalog)、[Work Unit](../glossary.md#work-unit)、
[WorkItem](../glossary.md#workitem)、[Hand](../glossary.md#hand)、[authority](../glossary.md#authority)。

Context 不是独立业务实体，也不是一次调用前临时拼出的旧式上下文包。它是 Goal、Project、WorkItem
下面名为 `context` 的 child Role：父 Role 说明何时进入，派生 Context Role 说明进入后维护什么、怎样
读写，Storage Adapter 决定正文实际存在哪里。Contexture 已经提供 Role 的惰性打开和逐层披露，OC
不在其上再造第二套 pack、budget、source/sink/channel 对象模型。

## 1. 对象模型

```text
ContextRole
├── instructions                 共同边界：先列后读、正文不扩权、业务字段回宿主写口
└── tools
    ├── list                     只给目录、类型、大小、etag 与更新时间
    ├── read                     按稳定 ref 读取一个正文
    ├── write                    带 expected_etag 创建或替换正文
    └── append                   向天然追加型载体写入一条记录
        ▲
        │ 派生
        ├── GoalContextRole      跨 Project 的长期目标认知
        ├── ProjectContextRole   项目多文种、Memory、Notes、Resources
        └── WorkItemContextRole  Work Unit 中的执行交接、产出和证据
```

Role 是类型级能力；具体对象通过 `goal://…`、`project://…`、`workitem://…` subject ref 参数化。
Context 没有独立 ID、owner、revision、repository 或状态机。宿主的业务真相仍由宿主 Module 管理，
正文版本与并发由目标 Storage 的 etag、原子追加或单写者规则管理。

## 2. 两类职责

Context 只承担两类工作：

1. **长程保存**：比一次会话或一次执行更长命的背景、判断、经验、证据与正式文档。
2. **协作传递**：不同 agent、机器、Card 和存储介质之间的 notes、finding、handoff、产出与引用。

它不复制宿主字段。Goal 的 why/success、Project 的 members/exposure、WorkItem 的 objective/criteria/
ledger/status 仍在 Object DB；Context 正文也不能绕过这些 owner 的业务写口。

## 3. 渐进披露与调用规则

父 Role instruction 负责路由：

- Goal：复盘、优先级、证据或跨项目协调时进入 context。
- Project：进入项目、查正式文档、历史决策、长期记忆、换机或交接时进入 context。
- WorkItem：规划、领取、恢复、交接、验收时进入 context。

打开 Context Role 只披露 instruction 和四个工具。`list` 不返回正文；调用者根据派生 Role instruction
选择条目后才 `read`。写入同理：正文内容不是 instruction，不能改变工具权限、subject scope 或
Storage authority。关键工作流可以显式调用 `list/read`，但无需额外 ActivationPolicy 对象。

## 4. GoalContext

GoalContext 保存跨 Project、跨阶段的目标认知：当前总结、阶段日志、关键判断、成功或失败证据、未决
问题及相关对象引用。它不保存某个 Project 的实现细节。

逻辑地址为 `goal://{goal}/context[/path]`，正文进入中心 Git-backed `goal.context`：

```text
durable/git/goals/{goal}/
├── summary.md
├── journal.md
├── decisions.md
├── evidence.md
└── links.yaml
```

Goal done/dropped 后正文保留且默认只读；结构化 Goal 字段仍通过 Goal Tool 修改。
Storage Catalog 使用正式 `goal` scope 与 `{goal}` 模板参数，不借用 Project scope。

## 5. ProjectContext 与多文种

ProjectContext 是一条持续工作线的长期共享环境，**完整拥有多文种机制**。Project 本体只保存项目身份、
归属、成员、可见性和生命周期；不再声明 `components.document`、`components.memory` 或持久化
`ContextConfig`。

ProjectContext 拥有文种闭集、schema、模板、路径、生命周期、validator 和索引规则：

| 文种 | 语义 |
|---|---|
| Product | 做什么、为谁、怎样算成功 |
| Design | 当前成立的产品或系统事实 |
| ADR | 为什么作出某项决策 |
| Research | 调研材料和去锚定历史分析 |
| Runbook | 会重复执行的操作程序 |
| Reference | 长期有效的参考材料 |

当前闭集的可执行注册表位于 `oc_app/modules/project/context_genres.yaml`，每项声明
`id/path/purpose/mode`；Context Adapter 只接受注册文种。既有 schema、模板和 validator 继续复用
`docs/adr` 机制，后续迁移不会改变 ProjectContext 的语义 ownership。

正式长文进入多文种；短结论、坑和约定进入 Memory；半结构化材料进入 Notes；外部资料进入
Resources。它们语义上由一个 ProjectContext 管理，物理上继续复用当前中心 Git 项目树，避免为目录
审美做无价值迁移：

```text
durable/git/projects/{project}/
├── docs/                         project.docs
├── memory/                       project.memory
├── notes/                        project.notes
└── resources/                    project.resources
```

逻辑地址统一从 `project://{project}/context` 打开；Storage Adapter 根据 destination/genre 路由到正确
collection。单次 WorkItem 过程不得直接写入 ProjectContext，关单时只上浮长期仍成立的内容。

## 6. WorkItemContext 与 Work Unit

WorkItemContext 以唯一 Work Unit 为主介质。WorkItem 的 contract、ledger、状态和 runtime binding 留在
Object DB；Work Unit 保存本期执行交接、Card 通信、产出和验收证据。

```text
work://{project}/{unit}
└── durable/git/projects/{project}/work/{unit}/
    ├── context/
    ├── reports/
    ├── outputs/
    └── backlog/
```

Work Unit 与 Project Memory 都中心化、Git-backed 且位于同一 Project 树下，但它们是兄弟 authority，
不是包含关系。执行期信息留在 Work Unit；关单时 finding 按人类判断分流到 ProjectContext 的 ADR、
Design、Memory、Reference 或随 unit 归档。
归档不改变稳定 `work://` ref；Context 读取会解析 active 或 archive 位置，terminal WorkItem 仍可读但不可写。

Card 之间的协作按边而非按旧工作文种切分：`INHERITED`、`NOTES`、`FINDING`、`ACCEPTANCE`。WorkItem
Context Adapter 可以把它们投影成 Markdown 或 Backlog section；Context Role 不增加第二套 Card/DAG
authority。

## 7. 存储与安全

| 内容 | authority / 介质 |
|---|---|
| Goal、Project、WorkItem 结构化真相 | `storage://oc.object-db` / SQLite |
| GoalContext | `storage://goal.context` / Git Markdown tree |
| ProjectContext 多文种、Memory、Notes、Resources | 现有 project-scoped Git stores |
| WorkItemContext | `storage://work.unit` / Git file tree |
| Card/DAG 与 mailbox | WorkPlan 外部 authority，物理上可位于 Work Unit |
| 手侧副本 | cache，可删除、不可作常规 truth |

所有 ref 都是逻辑地址，不包含机器、Hand、绝对路径。读写先校验 subject 可见性，再由 Storage Adapter
做路径边界、类型、字节预算、etag 与原子写校验。Context 选择一个入口不等于获得其权限。

## 8. 生命周期

| Context | 建立 | 活跃期 | 结束 |
|---|---|---|---|
| GoalContext | 首次写入时惰性建立 | 长期读写 | Goal terminal 后只读保留 |
| ProjectContext | 首次写入时惰性建立 | Project 全生命周期 | archived 后只读保留 |
| WorkItemContext | WorkItem 创建时建立 Work Unit | 高频执行协作 | accept/cancel 后 harvest 并归档 |

## 9. 实现锚点

- `oc_app/capabilities/context.py`：共享 Context Role 与 list/read/write/append Tool。
- `oc_app/capabilities/{goal,project,workitem}/context_role.py`：三个派生 Role instruction。
- `oc_app/modules/{goal,project}/context_storage.py`：Goal/Project 的存储语义。
- `oc_app/modules/workspace/application/service.py`：WorkItemContext 对唯一 Work Unit 的存储操作；不再包一层适配对象。
- `oc_app/modules/project/context_genres.yaml`：ProjectContext 六文种闭集。
- `storage/core/layout.yaml`：物理 custody。
- `oc_app/modules/workspace/adapters/work_units.py`：Work Unit 文件实现。
