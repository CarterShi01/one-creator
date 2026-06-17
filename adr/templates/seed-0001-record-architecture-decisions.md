---
id: "0001"
title: "用 ADR-as-code 记录本项目的架构决策与设计"
status: accepted
date: 2026-06-09
decision: "本项目采用 one-creator 的 adr/ 记录标准:决策(diff)落 docs/adr/、现状(integral)落 docs/design/、调研(去锚定档案)落 docs/research/,frontmatter schema + CI 校验,架构类卡 DoD=附 ADR + 同 PR 更新对应设计章节。"
why: "决策若散在聊天/卡评论/记忆里,无法 review、演化、溯源;现状若散在一摞 ADR 里则会过期说谎。把它们做成机器可校验的标准,现状有单一真相源、决策可追溯、历史不冒充现状。"
design_refs: []
deciders: [founder, architect]
tags: [process, governance]
project: "<PROJECT>"
---

# 0001. 用 ADR-as-code 记录本项目的架构决策与设计

> **一句话(Y-statement)**:在本项目需要可追溯的决策史 + 干净的现状真相源的背景下,面对"决策散在聊天/卡评论里无法 review/演化、现状散在 ADR 堆里会过期说谎"的问题,我们决定**采用 one-creator `adr/` 记录标准**(决策/现状/调研三类工件 + frontmatter schema + CI),放弃"只靠 Kanban 评论 / 口头约定",以达成可 review/可演化/可溯源 + 单一现状真相源,接受"每个架构决策多写一份 ADR 并同 PR 更新设计章节"的成本。

## 为什么 / 取舍

本项目由多角色(agent)协作;每次重要 event 都产生决策与现状变化,需要耐久、可读、可演化的记录,而不是埋在 kanban 库或聊天里。

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A·ADR-as-code(选中)** | 同 repo/PR/CI、状态机、frontmatter 可校验、现状有单一真相源 | 每决策多写一份 + 更新设计章节(CI + merge 门兜纪律) |
| B·只 Kanban 卡评论 | 零额外文件 | 二进制库、不可 review、不进 git → 决策史丢失 |
| C·写聊天/记忆 | 最省 | 不可检索/演化/溯源 → 知识蒸发 |

## 后果

- 好:决策可 review/演化/溯源;现状读 `docs/design/` 一处即可,不用拼一摞 ADR;agent 可经 frontmatter 图边遍历。
- 代价:每个架构决策多一份 ADR;改了现状的还要同 PR 更新对应设计章节(CI 守双向 provenance)。
- 后续:现状真相源见 `docs/design/README.md`;决策索引见 `docs/adr/README.md`(自动生成);新决策从 `adr-template.md` 起、新设计章节从 `docs/design/design-chapter-template.md` 起。标准全貌见 one-creator `adr/README.md`。
