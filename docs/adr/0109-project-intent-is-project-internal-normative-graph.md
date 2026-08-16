---
id: "0109"
title: "Project Intent 是 Project 内部的一等规范图，Goal 仍是业务上游"
status: accepted
date: "2026-08-11"
deciders: [founder]
tags: [project-intent, graph, ask, dream, brain-mcp]
project: "one-creator"
decision: "新增 project-intent 一级公民，以五类节点和五类 typed links 表达 Project 内部可演进的规范图；Brain MCP 是唯一 canonical mutation surface，Ask 先读该图，Hermes Dream 只提案。"
why: "Goal 只回答业务层为什么投资源，repo、Memory 与 WorkItem 又只保存证据或执行事实；系统缺少一个稳定对象表达 Project 当前相信什么、受什么约束、决定过什么以及局部 idea 是否仍符合 larger picture。"
design_refs: ["project-goal-intent", "ask-command", "citizens"]
supersedes: null
superseded_by: null
depends_on: ["0103", "0095"]
related_to: ["0097"]
---

# ADR 0109 · Project Intent 是 Project 内部的一等规范图，Goal 仍是业务上游

- 状态:accepted
- 日期:2026-08-11
- 相关:ADR 0095(`/ask`) · ADR 0103(一级公民对象模型) · ADR 0108(公民写入口)

## 背景

agent 可以把几乎任何局部想法做出来，因而“能实现”不再能过滤跑偏的决定。现有 Goal 回答的
是业务层“为什么投入这个 Project”；Project 内部仍缺一份会随认知演进、能让 `/ask` 判断当前
idea 是否符合 larger picture 的规范性上下文。历史设计、WorkItem、Memory 和 repo 各自保存了
证据，却没有一个对象负责表达“这个 Project 当前相信什么、受什么约束、决定过什么、哪些意图
互相细化或冲突”。

## 决定

新增一级公民目录 **`project-intent/`**。它是 Project 内部的规范性意图图，不是业务 Goal 的
别名，也不在 Goal 海拔新增一层：

```
Goal(业务上游) → Project → Project Intent graph(项目内部规范) → WorkItem → Hermes Task
```

一张图由五类节点组成：`intent | constraint | assumption | decision | evidence`；节点间只通过
五种类型边连接：`refined_by | constrained_by | supported_by | conflicts_with | supersedes`。
节点使用 `proposed | accepted | rejected | superseded | archived` 生命周期；Assumption 另有
`unknown | supported | refuted` 真值状态。已接受节点不就地改写语义，语义演进通过 `supersedes`。

`brain-mcp` 是唯一规范写入口。`/ask` 先读取 Project Intent，再读取业务 Goal、WorkItem、
Memory、repo 与当前 idea；Goal 始终是上游约束，不能替代 Project Intent。Dream 是纯分析与
提案动作，由常驻 Hermes 定时调用；它不得直接接受、拒绝或改写节点。

## 存储裁决

本轮只定义 `ProjectIntentStore` 注入端口和完整的读写契约，**不实现具体存储**。未来存储以
Markdown 节点为规范表示、typed frontmatter wikilink 为边，并与 Backlog/WorkItem 的排序与
数据库适配器共用基础设施。端口未注入时必须响亮返回
`project-intent-storage-unavailable`，不能静默落到临时文件或内存。

正文里的 wikilink 只作解释；只有协议字段里的 typed links 参与图推理。`ordinal` 只供展示，
`revision` 承担 CAS，不用文件顺序表达因果或优先级。

## 推理边界

- 图校验、可达性、反向边、根意图、Ask context 和 Dream findings 是确定性的派生视图。
- LLM/Hermes 可根据派生视图提出 `create / patch / link / transition / supersede` proposal，
  但 proposal 不是事实，也不能绕过 Brain MCP mutation。
- Dream 默认只看 accepted 规范、未决/被证伪假设、冲突、孤儿与证据缺口；每次输出携带图
  fingerprint，供人工复核时判断是否已经过期。
- 不自动把 repo 或聊天中的句子提升成 accepted intent。

## 后果

- Project 获得稳定、可查询、可切图的内部 larger picture；Goal 保持业务层一级公民语义。
- Kanban 与 Intent 可在未来共用 Markdown/排序/索引基础设施，但协议和状态机保持分离。
- `/ask` 仍然零存储；它只消费 Project Intent 并输出 prompt，不暗中维护图。
- 在存储迁移完成前，结构、MCP 契约、测试和 Hermes job 模板可用，真实 CRUD 会 fail closed。

## 不做什么

不新增第二套 Goal；不把 Intent 当 Task；不让 Dream 自动改 canonical graph；不在本轮实现
Markdown/Backlog/SQLite 适配器；不靠正文 wikilink 猜边类型。
