---
doc: design
title: "Project Tree、Intent 与 Source Reconciliation"
status: current
summary: "Project 以 parent、Type 和 Tag 表达结构、强制行为与筛选；Intent 保存项目内部规范图；Source Reconciliation 把授权的 Agent 证据转成精确可审阅的 Owner 计划。"
canon_ref: modules
last_reconciled: "2026-11-07"
owns: [project, project-intent, reconciliation]
---

# Project Tree、Intent 与 Source Reconciliation

术语索引：[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、
[Domain](../glossary.md#domain)、[Object DB](../glossary.md#object-db)、
[Task Context](../glossary.md#task-context)。

## 1. Project 是唯一组合容器

Project 是可嵌套的持续工作与内容边界。稳定 `slug` 是身份，`parent` 形成 Project Tree；移动只改变
`parent`，不改变 Project ref。`types` 是有界、排序且无重复的 Team [Role](../glossary.md#role) name，必须完整解析；`tags` 是无行为的描述元数据，`memory`
等词只形成视角，不创建新的 owner、目录或状态机。

Project 保存 title、description、parent、types、tags、status、exposure、文档政策、owner 和 revision。所有 Project
都具有相同的 Resource、Work 与 Intent 基础能力；Type Role 强制定义类型方法，视角筛选由内容和 Tag 决定，不保存能力开关。成员与
授权来自 Authorization 的 Project scope 投影，不在 Project 文档中复制。Work board 由 `<slug>/_work` 在
adapter 内派生，不是 Project 字段。

Project Application 对新 parent 做存在性与环路检查，并使用 revision/CAS 防止并发覆盖。不可见父节点不会
导致有权读取的子 Project 消失：读取投影把它显示为受限根，但不泄漏父标题或权限。

## 2. Project Resource

Project 下的长期内容统一使用 `project://<slug>/context/...`。`notes`、`resources` 和六文种都是普通
Resource collection；原长期 Memory 是其中带来源、标签或约定路径的 Resource，不再拥有平行索引。
Task Context 位于 `project://<slug>/work/tasks/<task>/context`，仍由 Work 控制生命周期，但正文属于
Project Resource 存储边界。

前端把 Project 与 Resource 投影成同一棵可浏览目录；后端保持两种写语义，不创建带大量可空字段的万能
Node 表。Project 管容器与生命周期，Resource 管正文、目录、ETag、回收和恢复。

Managed navigation producer 只从当前授权的 Project/Resource 公开 API 读取有界 metadata，隐藏父节点
投影成受限根，缺页或超过预算明确拒绝；不读取或保存正文。每个 Project 是稳定 ref 对应的导航容器，
Resource 目录/ref/ETag 留在 `one-creator:project-navigation` extension，文档不自动变成 Role 或指令。
独立 disclosure-only dataset 经同一个 accepted GraphOwner 的普通 `reconcile` 事务执行 exact
preview/approval/commit；Project `parent`/revision 和 Resource 正文/ETag 仍只由原 Owner 改写。
Host 必须显式提供 source/identity 协调 fence 和 factory；默认不 seed、不开第二个数据库、不启用导航写。
已确认 receipt 先查再恢复，未确认操作先重读来源与 accepted base，漂移则要求重新审阅。

## 3. Project Intent

Project Intent 是 Project 内部的规范图。节点表达意图、约束、假设、决定与证据，有类型边表达支撑、冲突
和从属。`dream` 与 `ask-context` 只生成建议，不直接写权威；写命令要求 revision 并重新执行图校验。

目标约束不要求 Goal Module：它可以是带 `goal` Type 的 Project、Project Intent 中的 constraint，或一份
Project Resource。选择取决于是否需要容器、结构化推理或长正文，而不是为语义名词新增领域对象。

## 4. Source Reconciliation 与组合关系

Reconciliation 是跨来源消费 owner，不是新的内容容器。它从授权的 Session、Agent 或 request-scoped upload
读取限界证据，以 `selector + scope + Coverage` 统一冷启动、增量、全量重审和持续同步；冻结精确计划后，
只有当前用户批准同一 digest 才调用 Project、Team 或 Schedule 的公开 Application API。Owner operation
receipt 支持同一 run 恢复，Coverage 只在批准或明确 dismiss 的终态事务中前移。

已批准但停在 `applying` 的 run 可以用原 plan digest 恢复；恢复仍先用原 revision/CAS claim，
不创建平行 saga。已保存的成功 Owner receipt 也必须匹配同一 plan digest。Schedule 写后确认丢失时，
必须成功查到既有 job 或确认不存在才可继续；缺少或失败的 lookup 明确报 `owner_receipt_unknown`，
不能把未知当作不存在而重复创建。Project Resource 恢复仍经原公开 Owner API 和 provenance 去重；
这些本地 registered-SQL 场景不代替生产 Provider、进程故障或部署签收。

Managed Reconciliation 可显式注入可信 target-version capture/async fence。目标 Graph ID/revision/
definition（可选 manifest）与 source/identity digest 冻结在原 operation payload，参与 operation ID 和
plan digest，不新增数据库或 saga；Owner 业务参数不携带这份内部 metadata。批准与恢复在实际 Owner
调用到 Coverage 终态提交之间持续持有 fence；缺失 source 或版本漂移在写入前拒绝，必须重新审阅，
不会自动升级旧计划。默认 static 路径与 no-action 不采纳新版本；明确 dismiss 仍是不执行 Owner 的
Coverage 决策。生产 capture 与异步协调 fence 由部署 composition 提供，存下来的 JSON 不是权限。
启用 accepted Team catalog、Project navigation factory 或版本 source 的 Host 必须使用 managed target
边界；source 缺失则明确拒绝 Owner 计划与旧静态计划的执行，不偷偷退回未版本化写入。

Reconciliation 使用冻结 plan、receipt 和 checkpoint 保证审阅与恢复；兼容读取器只解释迁移资产，
不构成 Runtime 公开 Role，也不接受新流量。`/adopt` 与 `/learn` 是统一 Reconciliation 的预设，
不编排平行 saga。

```text
Project(parent) ──contains──► child Project
       ├────────────────────► Resource
       ├────────────────────► Project Intent graph
       └────────────────────► Work lens / Kanboard Task
```

上述关系只使用各功能所需的明确字段和 ref；系统不维护一个通用 Relation 领域。Architecture 可以组合这些
事实，但没有自己的可写模型或数据库。

代码锚点：`oc_app/modules/project/domain/entities.py:1`、
`oc_app/modules/project/application/service.py:1`、`oc_app/modules/project/context_storage.py:1`、
`oc_app/modules/project_intent/domain/graph.py:1`、`oc_app/modules/project_intent/application/service.py:1`、
`oc_app/modules/reconciliation/domain/model.py:1`、`oc_app/modules/reconciliation/application/service.py:1`。
