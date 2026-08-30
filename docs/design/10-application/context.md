---
doc: design
title: "Context 渐进披露与持久化边界"
status: current
summary: "Context 是 Goal、Project 与 Memory 的按主体读写协议；Project Task 的执行上下文留在 Kanboard、Omnigent 和工作目录，不再创建 Work Unit 副本。"
canon_ref: application
last_reconciled: "2026-08-30"
owns: [context]
---

# Context 渐进披露与持久化边界

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)。

Context 不是独立业务实体，也不是每次调用前临时拼装的全库 prompt。它是一组按主体寻址的读写协议：

```text
goal://<slug>       Goal 方向与长期判断
project://<slug>    Project 持续工作线的上下文
memory://project/*  经筛选后仍值得长期保留的项目知识
```

## 1. 渐进披露

Contexture Role 先披露能力摘要，Agent 只有在任务需要时才打开具体主体或调用读工具。MCP Runtime 面负责
真实读取；Architecture 面只解释结构和 owner，不提供业务正文。Cockpit 的 Role 图谱同样只展示静态结构。

## 2. 写入边界

Goal/Project Context 的写入由各 owner Module 授权，Memory 只接受明确上浮的长期内容。调用者必须提供稳定
主体 ref；principal/project scope 在 Module Application 中裁决，文件路径和 UI 可见性都不是授权边界。

## 3. Project Task 上下文

Project Task 的描述、依赖、状态和摘要归 Kanboard；Session transcript、terminal 与 files 归 Omnigent；
具体产物留在声明的 workspace 或外部系统。OC 只保存 Task↔Session 与 Task↔Prefect attempt 引用，不再
创建 Work Unit、Card mailbox 或另一份执行上下文树。

## 4. 长期沉淀

运行输出不会自动成为长期真相。人或受控流程选择仍成立的结论后，才通过 Memory/Notebook 入口追加，
并保留来源 ref。这样执行噪音不会直接进入未来 Agent 的默认上下文。

代码锚点：`oc_app/capabilities/goal/context_role.py:1`、
`oc_app/capabilities/project/context_role.py:1`、`oc_app/modules/memory/application/service.py:1`、
`oc_app/modules/work/application/service.py:1`。
