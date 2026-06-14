---
# ── 轻量核心(ADR-0023:必填只有 id/title/status/date)──
id: "NNNN"                      # 零填充编号,与文件名前缀一致
title: "简短决策标题"
status: proposed                # proposed | accepted | rejected | superseded | deprecated
date: YYYY-MM-DD
decision: ""                    # 一句话:做了什么决定
why: ""                         # 一段:为什么
design_refs: []                 # 本决策改了哪些设计章节(docs/design/<stem>);accepted 时 CI 校验回指
# ── 退役时(可选,廉价)──
superseded_by: null             # 被哪篇 ADR 取代;或用 superseded_note 写一行去向即可
superseded_note: ""             # 如:被现状取代,见 docs/design/system-model §X(不必写整篇 superseding ADR)
# ── 以下全可选,需要才填 ──
# deciders: [founder, architect]   consulted: []   informed: []   tags: []   project: ""
# depends_on: []   related_to: []   kanban: ""   agent/model/session/trigger: ""
---

# NNNN. 简短决策标题

> **一句话(Y-statement)**:在 <context> 下,面对 <facing>,我们决定 <decision>,放弃 <alternatives>,
> 以达成 <benefits>,接受 <drawbacks>。

## 为什么 / 取舍
<问题 + 考虑过的选项 + 为什么选这个。简短;别写成论文。需要对比就一张小表。>

## 后果
- 好 / 坏 / 代价 / 后续动作。
- 改了哪些设计章节(=`design_refs`):accept 的同一个 PR 要更新它们(CI 守)。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
