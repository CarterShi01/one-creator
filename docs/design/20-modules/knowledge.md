---
doc: design
title: "知识系统：Memory、Notebook、Content Ingress"
status: current
summary: "Memory 管长期语义追加，Notebook 适配外部知识库，Content Ingress 负责材料分类与路由；三者不复制彼此正文。"
canon_ref: modules
last_reconciled: "2026-08-26"
owns: [memory, notebook, content-ingress]
---

# 知识系统

术语索引：[owner Module](../glossary.md#owner-module)、[Adapter](../glossary.md#adapter)、[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、[Work Unit](../glossary.md#work-unit)、[Object DB](../glossary.md#object-db)。

## 1. Memory

Memory 拥有全局和项目长期记忆，使用 Markdown tree 作为可审查正文，通过 `memory://` 稳定引用读取。
append 执行 principal/project 授权、目标选择和内容政策；Work Unit 中的当期材料只有经显式回流才会
进入长期 Memory。

## 2. Notebook

Notebook Module 对外提供 metadata、search、read、capture。Notebook authority 保持在外部 Markdown/
Git 知识库，Adapter 负责路径、格式和同步边界；OC 不把整库复制进 Object DB，也不托管编辑器状态。
不可用时返回明确故障，不能退回陈旧索引冒充正文。

## 3. Content Ingress

Content Ingress 接收来源、内容和意图，按 policy 提取材料并建议 Memory、Notebook、Work Unit 等目的地。
它不拥有原始内容，也不直接提升 Team 能力或改变项目规范。建议只有经目标 owner Module 写命令才成为
权威事实。

## 4. 回流原则

执行产出先留在 Work Unit；对未来多个任务仍有价值的事实进入 Memory；需要知识库组织和人工编辑的
材料进入 Notebook；可复用角色程序先形成 Team Draft。每种目的地由不同 owner 解释，避免一个
“knowledge”目录吞掉所有生命周期。

代码锚点：`oc_app/modules/memory/application/service.py:1`、
`oc_app/modules/memory/adapters/markdown_repository.py:1`、
`oc_app/modules/notebook/application/service.py:9`、`oc_app/modules/notebook/adapters/markdown_git.py:1`、
`oc_app/modules/content_ingress/application/service.py:1`。
