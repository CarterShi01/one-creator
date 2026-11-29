---
doc: design
title: "Task 上下文、结果发布与知识提升"
status: current
summary: "共享上下文按稳定引用、精确版本和预算组合；Task Context 归 Work，资料归 Project，方法归 Team，长期认可另走各自 owner。"
canon_ref: application
last_reconciled: "2026-11-27"
owns: [context-role, context-storage]
---

# Task 上下文、结果发布与知识提升

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

[Task Context](../glossary.md#task-context) 是一次执行的材料，不是项目的影子知识库。
[Task DAG](../glossary.md#task-dag) 决定输入交接和
[Root Task](../glossary.md#root-task) 的汇总责任；
长期内容由 Project 的 [authority](../glossary.md#authority) 解释。

## 1. 两种地址与存储范围

```text
work://task/<id>/context/<document>
project://<slug>/context/<relative-path>
ctxg:v1:<graph-id-base64url>:<generation-uuid>:<node-id-base64url>
```

Work Context 在共享 Content Store 内的相对路径为 `content/work/<id>/context`。
若 `S=OC_STORAGE_ROOT`、`C=OC_LOCAL_CONTENT_ROOT`，正文位于 `C/content/work/<id>/context`；
当前 C 默认是 `S/content`，因此默认完整路径确实为 `S/content/content/work/<id>/context`，
不能省略其中一层 `content`。没有 Project 的 Task 同样可以持有上下文。
Project 内容通过自己的文件工厂和文档路由读取。相似的目录操作不意味着两者共享授权范围。
Project 的 `notes/resources` 和六个旧 genre 名都是普通材料目录；
旧物理 `documents/<genre>` 只做兼容翻译，规范引用不改变，不是第二份正文。

## 2. 有界输入与直接交接

`TaskContextApplication.view` 按字节预算返回文档、存在性、ETag 和截断标志：
`brief.md` 是任务合同，`inherited.md` 是直接依赖的 findings 汇编，
`notes.md` 是可恢复状态，`findings.md` 是结果，`acceptance.md` 是验收证据。
只有 Root 的文档集包含 `spec.md`。

`prepare` 只继承可读的直接依赖；无权读取的依赖不会贡献正文。
`brief.md`、`inherited.md` 及其他受工作流管理的文档不能通过普通写接口覆盖；
归档任务由 Work 的授权与状态规则控制写入。

`context_bindings` 只保存来源 ref、精确 version、required 和 usage，最多 32 项。
来源可为 Project 文档、其他 Task Context 或 Team 方法；候选发现没有正文，规划不再整树拼接 Project 内容。
`read-inputs` 默认 262144、上限 1048576 UTF-8 字节，必需优先；零预算可核对版本但不声称已读正文。
必需项缺失、权限撤回、历史不可用、版本变化或预算不足均给显式 omission，并令 `complete=false`；
可选缺口也列出，不以空白正文或“最新版”冒充成功。全文不落第二份输入存储。
方法固定完整原生版本，旧 generation 不可用时明确失败，不越过当前授权偷读管理员历史。

## 3. 执行与发布

Work 的 [Application](../glossary.md#application) 返回执行投影，
选择 [Role](../glossary.md#role) `work/task-execution` 或 `work/root-task-execution`。
普通执行 Role 只暴露所需的列目录、读取和追加笔记工具；
其 Publication 声明 findings 与 acceptance 的发布过程。
Root Publication 负责按 spec 汇总，必要时沿稳定引用读取成员结果。
发布指令指导 Agent，完成门由 Work 检查实际 Context，不因 Agent 说“完成”而跳过证据。

租约提交与 Context 发布是不同步骤：先形成结果与验收材料，再 `submit-task`。
租约 Token、业务状态和 Agent 自己的会话记录不能混在 Context 文本中充当权威。

## 4. 长期沉淀

项目资料没有强制六文种。`doc_type/tags` 是分类；来源与本地认可分开，目录名不授予可信状态。
默认提升仍以同项目事项结果为来源；显式 `source_policy="explicit-task"` 可选择无项目/步骤/归档结果，
源读权和目标 Project 写权分别检查，草稿存于目标 owner 的提议 JSON，不要求回写源 Task。
批准前复核来源版本与权限；正文应用和收据、curation 绑定分步确认。绑定的是所应用正文的精确 ETag，
后续编辑显示 `modified_after_curation`，不自动重新认可。部分成功有 `committed` 事实与恢复线索。
来自分享或 Space 导入的认可只保留在外来 lineage，不能升级成本地认可。
Work 的「留下成果」也可生成 Team 草稿或后续 Work；各项确认分别生效，不新建万能沉淀状态机。
详见 [知识系统](../20-modules/knowledge.md)。

## 代码证据

- `oc_app/modules/work/application/task_context.py:1`：有界视图、受管文档和直接交接。
- `oc_app/modules/work/adapters/task_context_storage.py:1`：Work 独立内容路径。
- `storage/api.py:1`：本地内容根和 provider 选择。
- `oc_app/capabilities/work/execution.py:1`：执行 Role 选择。
- `oc_app/capabilities/work/publication.py:1`：结果发布声明。
- `oc_app/modules/project/application/knowledge_promotion.py:1`：长期提升工作流。
- `oc_app/modules/project/policies/knowledge_promotion.py:1`：开放分类与安全目标路径。
