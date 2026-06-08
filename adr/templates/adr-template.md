---
id: "NNNN"                      # 零填充编号,与文件名前缀一致
title: "简短决策标题"
status: proposed                # proposed | accepted | rejected | superseded | deprecated
date: YYYY-MM-DD
deciders: [architect]           # 拍板的角色/人(必填,多角色就多列)
consulted: []                   # 被咨询的角色
informed: []                    # 被告知的角色
tags: []
project: ""                     # 项目名(install 时填)
# ── AgDR provenance(角色=agent 时填) ──
agent: ""                       # 撰写本 ADR 的角色/profile
model: ""                       # 所用模型
session: ""                     # 会话 / kanban task id
trigger: ""                     # 触发本决策的 event
# ── 图的边 / 演化 ──
supersedes: null
superseded_by: null
depends_on: []
related_to: []
kanban: ""                      # 本次 event 的看板卡 id
---

# NNNN. 简短决策标题

> **Y-statement(一句话)**:在 <context> 下,面对 <facing>,我们决定 <decision>,
> 放弃 <alternatives>,以达成 <benefits>,接受 <drawbacks>。

## Context and Problem Statement
<为什么需要这个决策;约束;问题陈述。>

## Decision Drivers
- <驱动 1>
- <驱动 2>

## Considered Options
| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)** | … | … | … |
| B | … | … | … |

## Decision Outcome
**选 A**,因为 <理由>。

## Consequences
- 好:<…>
- 坏 / 代价:<…>
- 后续动作:<…>

## Links
- Kanban: <task-id>(现场各角色意见在卡评论)
- 相关 ADR: <depends_on / related_to>
