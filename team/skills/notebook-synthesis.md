---
name: notebook-synthesis
description: "笔记库知识综合/周复盘:读近期+跨库笔记,提炼涌现主题、跨笔记连接、正在成形的不成熟想法+下一步探索、悬而未决的线头,写一篇周复盘笔记(只新增)。notebook-synthesizer 角色用,Hermes 原生自动化。Trigger: 知识综合 / 周复盘 / 笔记洞见 / 我最近在想什么 / notebook synthesis。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [notebook, pkm, knowledge-base, synthesis, review, ideation, notebook-manager]
    related_skills: [notebook-gardening]
---

# 知识综合 / 周复盘(notebook-synthesis)

> 你读的是 **`/notebook`**(notebook-manager repo,挂载在容器内)。目标:**让积累的笔记产出洞见** —— 把分散的捕获连成思考,而不是只躺在库里。园丁管"健康",你管"生发"。
>
> **铁律:读全部 + 只新增一篇复盘笔记。绝不改写/删除已有笔记。**

## 怎么综合(容器内,/notebook 已挂载)
1. **圈范围**:近期捕获(`daily/` 最近 N 天 + 本周新增/改动的 .md,可 `cd /notebook && git log --since='7 days ago' --name-only`),加上跨库相关(`knowledge/` `growth/`)。
2. **提炼四样**:
   - **涌现主题**:本周笔记反复出现的概念/方向(不是逐篇摘要,是横切的"你在反复想什么")。
   - **跨笔记连接**:相关但**还没互链**的笔记对 → 指出"这两条该连起来,因为…"。
   - **正在成形的想法(★最有价值)**:库里那些**不成熟、半截的 idea**(fleeting 里的灵感、growth 里的假设)→ 点出它"成形到哪一步了",并给**下一步探索/验证建议**(呼应"想法孵化"——把模糊想法往明确推一格)。
   - **悬而未决的线头**:open question、说了要查/要做但没下文的。
3. **节制**:短而锐,别逐篇复述;只给"横切的洞见 + 可行动的下一步"。

## 产出(只写这一篇)
写一篇**周复盘笔记**:`/notebook/daily/weekly-review-YYYY-MM-DD.md`(或 `growth/`)。结构:
- **本周主题**(3-5 条涌现方向)
- **该连起来的笔记**(笔记对 + 一句理由,供创始人去加 [[link]])
- **正在成形的想法**(每条:现状 + 下一步探索一句)
- **悬而未决**(线头清单)
- 末尾:一句"想深挖哪条?可在 chat 里继续。"(留接口给交互式想法孵化)

## 边界
- 【交付物】周复盘笔记(综合洞见 + 下一步),只新增。
- 【不做】改写/删除已有笔记 · 不对外发送 · 不替创始人下结论(给方向,不拍板)。
- 自动化:Hermes 原生 cron 定时 `hermes -p notebook-synthesizer chat -q "执行本周知识综合复盘"`(hand:none,brain 容器内跑,不走 CC/Codex)。
