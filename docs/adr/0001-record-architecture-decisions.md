---
id: "0001"
title: "用 ADR-as-code 记录本项目的架构决策"
status: accepted
date: 2026-06-09
deciders: [founder, architect]
consulted: []
informed: [dev, qa]
tags: [process, governance]
project: "one-creator"
agent: architect
model: ""
session: ""
trigger: "install-records.sh 初始化本项目 ADR 机制"
supersedes: null
superseded_by: null
depends_on: []
related_to: []
kanban: ""
---

# 0001. 用 ADR-as-code 记录本项目的架构决策

> **Y-statement**:在本项目需要可追溯的架构决策史的背景下,面对"决策散落在聊天/记忆里、
> 无法 review/演化"的问题,我们决定**采用 ADR-as-code**(决策与代码同 repo、同 PR、CI 校验),
> 放弃"只靠 Kanban 卡评论 / 口头约定",以达成可 review、可演化、可溯源,接受每个架构决策要多写一份 ADR 的成本。

## Context and Problem Statement
本项目由 Hermes 多角色(agent)协作开发;每次重要 event 各角色会产生决策。需要一处**耐久、可读、可演化**的记录,而不是埋在 kanban 二进制库或聊天里。

## Decision Drivers
- 决策要能 review(同 PR)、能演化(状态机 + supersede 链)、能溯源(哪个角色/模型/事件)。
- 标准要可机器校验(CI),不靠人肉纪律。
- 与 one-creator 的 `adr/` 全局标准一致(install→runtime)。

## Considered Options
| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A·ADR-as-code(选中)** | 同 repo/PR/CI、状态机、frontmatter 可校验 | 每决策多写一份 | 纪律不守则空转 → 用 CI + merge 门兜 |
| B·只 Kanban 卡评论 | 零额外文件 | 二进制库、不可 review、不进项目 git | 决策史丢失 |
| C·写聊天/记忆 | 最省 | 不可检索/演化/溯源 | 知识蒸发 |

## Decision Outcome
**选 A**:本项目 `docs/adr/` 采 one-creator `adr/` 标准(frontmatter schema + CI validator);架构类卡的 DoD 含一份 ADR;merge 人工门检查 ADR 在不在。

## Consequences
- 好:决策可 review/演化/溯源;agent 可经 frontmatter 图边遍历相关决策。
- 代价:每个架构决策多一份 ADR + 一道 CI 校验。
- 后续:见 `docs/adr/README.md`(自动索引);新决策从 `adr-template.md` 起。

## Links
- 标准:one-creator `adr/README.md`
- Kanban: （本决策由 install 初始化,无对应卡）
