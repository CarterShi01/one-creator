---
doc: design
title: "Context 渐进披露与持久化边界"
status: current
summary: "Goal、Project 与 Task 通过子 Role 渐进披露各自上下文；Task Context 是内部文件树，不是第二业务实体。"
canon_ref: application
last_reconciled: "2026-09-05"
owns: [context-role, context-storage]
---

# Context 渐进披露与持久化边界

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)、
[Application](../glossary.md#application)、[Storage Catalog](../glossary.md#storage-catalog)、
[owner Module](../glossary.md#owner-module)。

Context 不是独立业务实体，也不是每次调用前临时拼装的全库 prompt。它是一组按主体寻址的读写协议：

```text
goal://<slug>       Goal 方向与长期判断
project://<slug>    Project 持续工作线的上下文
kanban://<project>/_work/<task>/context  Task 私有执行上下文
memory://project/*  经筛选后仍值得长期保留的项目知识
```

## 1. 渐进披露

Contexture Role 先披露能力摘要，Agent 只有在任务需要时才打开具体主体或调用读工具。MCP Runtime 面负责
真实读取；Architecture 面只解释结构和 owner，不提供业务正文。Cockpit 的 Role 图谱同样只展示静态结构。

## 2. 写入边界

Goal/Project/Task Context 的写入由各 owner Module 授权，Memory 只接受明确上浮的长期内容。调用者必须提供稳定
主体 ref；principal/project scope 在 Module Application 中裁决，文件路径和 UI 可见性都不是授权边界。

## 3. Project Task 上下文

Project Task 的描述、依赖、状态和摘要归 Kanboard；专属补充材料位于 Storage Catalog 的 Task Context
文件树，通过 `work/context` 子 Role 暴露 `list/read/write/append`。Agent 启动时只收到 Task ref 和入口，
必须先 list 元数据，再按需 read 选定正文。Context 没有独立 id、状态机或 DAG，生命周期跟随 Task，因此
不会另建平行任务实体或 Card mailbox。现有文件树承载旧 Card 协作协议的四条边：系统从直接依赖的
`findings.md` 重算当前 Task 的 `inherited.md`；执行 Agent 通过同一 Context Role 维护续做所需的
`notes.md`、给人和下游的 `findings.md`，以及逐项验收证据 `acceptance.md`。规划提交生成的 `brief.md`
和派生的 `inherited.md` 由 Work workflow 管理，Agent 不能覆写。Session transcript、terminal 与 files
仍归 Omnigent，具体产物留在声明的 workspace 或外部系统，Context 只保存必要说明和稳定引用。
OC App 与中心 Automation Worker 都用 Storage Catalog 从同一 `OC_STORAGE_ROOT` 寻址这棵树；不存在
Worker 私有副本。automatic Task 只有在 `brief.md` 写入成功后才发布可派发标记，完成时重新读取
`findings.md` 与 `acceptance.md`，Session idle 本身不改变业务完成状态。

## 4. 长期沉淀

运行输出不会自动成为长期真相。人或受控流程选择仍成立的结论后，才通过 Memory/Notebook 入口追加，
并保留来源 ref。这样执行噪音不会直接进入未来 Agent 的默认上下文。

代码锚点：`oc_app/capabilities/goal/context_role.py:1`、
`oc_app/capabilities/project/context_role.py:1`、`oc_app/modules/memory/application/service.py:1`、
`oc_app/capabilities/work/context_role.py:1`、`oc_app/modules/work/context_storage.py:1`。
