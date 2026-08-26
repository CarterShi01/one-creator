---
doc: design
title: "<章节标题> — 一句话说清本章问题"
status: current
canon: <分区 id>                 # 附属篇改用 canon_ref
last_reconciled: "YYYY-MM-DD"
owns: [<design-branches.yaml 中本区责任>]
acceptance_questions:            # 仅 canon 篇，恰好五条
  - "<读者只读本区应该能回答的问题一>"
  - "<问题二>"
  - "<问题三>"
  - "<问题四>"
  - "<问题五>"
---

# <章节标题>

<先用一段说明本章解决的问题、为什么需要独立边界。>

## 运行模型

<按自然流程解释部件、状态、接口与失败语义；适合时用一个最小图或表。>

## 边界

- <明确本章负责什么、不负责什么，邻接责任属于哪个章节或 owner Module。>

## 关键合同

<写稳定的输入、输出、不变量、授权、幂等和 authority；避免抄字段全集。>

## 代码证据

- `path/to/file.py:line`：<证明哪项结论>
- `path/to/other.yaml:line`：<证明哪项结论>
- `path/to/test.py:line`：<怎样看到结论变红>

写作要求：只写当前终态；首次出现的 OC 术语链接 `../glossary.md#anchor`；不设机械篇幅上限，但一章只
回答一个连贯问题，重复定义、同义表格、目录罗列和决策历史应删除或链接到其 owner。
