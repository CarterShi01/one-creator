---
doc: design
title: "Task 上下文、结果发布与知识提升"
status: current
summary: "Task Context 归 Work 并独立于 Project；执行 Role 按 DAG 成员关系选择，长期文档通过 Project 知识提升进入受治理目标。"
canon_ref: application
last_reconciled: "2026-11-12"
owns: [context-role, context-storage]
---

# Task 上下文、结果发布与知识提升

[Task Context](../glossary.md#task-context) 是一次执行的材料，不是项目的影子知识库。
[Task DAG](../glossary.md#task-dag) 决定输入交接和
[Root Task](../glossary.md#root-task) 的汇总责任；
长期内容由 Project 的 [authority](../glossary.md#authority) 解释。

## 1. 两种地址与存储范围

```text
work://task/<id>/context/<document>
project://<slug>/context/notes/<path>
project://<slug>/context/resources/<path>
project://<slug>/context/<genre>/<path>
```

Work Context 在共享 Content Store 内的相对路径为 `content/work/<id>/context`。
若 `S=OC_STORAGE_ROOT`、`C=OC_LOCAL_CONTENT_ROOT`，正文位于 `C/content/work/<id>/context`；
当前 C 默认是 `S/content`，因此默认完整路径确实为 `S/content/content/work/<id>/context`，
不能省略其中一层 `content`。没有 Project 的 Task 同样可以持有上下文。
Project 内容通过自己的文件工厂和文档路由读取。相似的目录操作不意味着两者共享授权范围。

## 2. 有界输入与直接交接

`TaskContextApplication.view` 按字节预算返回文档、存在性、ETag 和截断标志：
`brief.md` 是任务合同，`inherited.md` 是直接依赖的 findings 汇编，
`notes.md` 是可恢复状态，`findings.md` 是结果，`acceptance.md` 是验收证据。
只有 Root 的文档集包含 `spec.md`。

`prepare` 只继承可读的直接依赖；无权读取的依赖不会贡献正文。
`brief.md`、`inherited.md` 及其他受工作流管理的文档不能通过普通写接口覆盖；
归档任务由 Work 的授权与状态规则控制写入。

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

Project 的六文种为 `product/design/adr/research/runbook/reference`。
每种由 revisioned 文档政策选择 `project-resource` 或 `project-git`。
知识提升保存来源、目标、政策快照、审核与应用收据；中央资源和 Git 不自动双写。
Git 目标需要已确认的工作目录和匹配 application manifest 的回执。
详见 [知识系统](../20-modules/knowledge.md)。

## 代码证据

- `oc_app/modules/work/application/task_context.py:1`：有界视图、受管文档和直接交接。
- `oc_app/modules/work/adapters/task_context_storage.py:1`：Work 独立内容路径。
- `storage/api.py:1`：本地内容根和 provider 选择。
- `oc_app/capabilities/work/execution.py:1`：执行 Role 选择。
- `oc_app/capabilities/work/publication.py:1`：结果发布声明。
- `oc_app/modules/project/application/knowledge_promotion.py:1`：长期提升工作流。
- `oc_app/modules/project/domain/document_policy.py:1`：六文种和目标政策。
