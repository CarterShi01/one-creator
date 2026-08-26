---
doc: design
title: "上下文编译"
status: current
summary: "Context 是宿主对象按接收者、预算和稳定引用即时编译的有界 ContextPack；正文仍由各 owner Module 与 Resource 持有。"
canon_ref: application
last_reconciled: "2026-08-26"
owns: [context-compiler]
---

# 上下文编译

术语索引：[Capability](../glossary.md#capability)、[principal](../glossary.md#principal)、[Work Unit](../glossary.md#work-unit)、[Object DB](../glossary.md#object-db)。

上下文不是一张全局表，也不是业务正文的复制品。Goal、Project、WorkItem 等宿主对象声明可用来源，
编译器根据接收者、任务阶段和预算输出一份有界 ContextPack；接收者需要正文时，再按稳定 ref 从
对应 Resource 拉取。术语见 [Contexture](../glossary.md#contexture)、
[projection](../glossary.md#projection) 与 [WorkItem](../glossary.md#workitem)。

## 1. 协议

`oc_app/kernel/context.py` 定义共享的 context request/result 形状。具体宿主在自己的 Capability 中提供
child Role，把“查看对象”“编译当前上下文”“读取某个来源”组织在同一导航子树。Contexture 负责节点
发现和调用，宿主 Module 负责 scope、预算、来源选择与授权。

## 2. 来源与正文

Project 配置项目边界和组件；WorkItem 提供本次改变的目标、验收、ledger 和 Work Unit ref；Memory、
Notebook、Desk 与项目资源提供正文。编译结果只携带必要摘要、稳定引用和出处，不把整个 Markdown 树
写进 Object DB，也不把外部 Notebook 镜像成另一仓内容。

## 3. 安全与新鲜度

来源先按 principal 和 project scope 过滤，再做相关性与预算裁剪。任何不存在、无权或不可用来源都
以显式缺口返回，不能静默扩大 scope。ContextPack 是即时投影，不承诺长期新鲜；需要重放的执行由
Work Unit 保存当期输入和产出证据，而不是依赖后来重新编译得到相同文本。

## 4. 实现锚点

- `oc_app/kernel/context.py:1`：跨模块上下文协议。
- `oc_app/capabilities/project/context_role.py:1`：Project child Role。
- `oc_app/capabilities/workitem/context_role.py:1`：WorkItem child Role。
- `oc_app/modules/workitem/application/context.py:1`：工作上下文编译。
- `oc_app/modules/memory/application/service.py:1`：Memory 正文读取。
