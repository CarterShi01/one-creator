---
id: "0023"
title: "ADR 轻量化 + 去锚定:ADR 降为按需查的决策档案,现状归设计文档"
status: accepted
date: 2026-06-15
decision: "把 ADR 机制瘦身(必填只剩 id/title/status/date + 一句话 decision/why,去掉总误报的 supersede 双向 CI、退役改廉价),并把 ADR 定位成『按需查的决策档案』而非喂给 LLM 的推理上下文——现状真相归 docs/design/。"
why: "设计文档(ADR-0022)接走了『当前状态参考』这职后,ADR 可卸重瘦回纯决策档案。三痛同根=ADR 被当现状喂 LLM:① 锚定(过期 ADR 拽着捍卫旧架构、压新想法)② 太重(16 字段 + AgDR 仪式)③ 总出错(supersede 双向半链)。"
design_refs: ["README"]
related_to: ["0017", "0022"]
tags: [meta, adr, documentation, de-anchor, lightweight]
project: "one-creator"
---

# 0023. ADR 轻量化 + 去锚定:ADR 降为按需查的决策档案

> **一句话**:在"设计文档已成为现状单一真相源(ADR-0022)"下,面对"ADR 太重、总出错、且过期决策锚定 LLM 压住更好的新想法",我们决定**把 ADR 瘦回轻量决策档案、请出 LLM 默认推理上下文**,放弃"ADR 兼当现状参考 + 重 schema + supersede 双向不变式",以达成"决策有迹可循但不带偏现在的判断",接受"机器可读 provenance 减弱、退役链不再强一致"。

## 为什么 / 取舍

ADR 原身兼两职:记"为什么决定" + 当"系统怎么运作的参考"。**第二职让它锚定 LLM**——读到过期 ADR(如 0020 说 plan_request 存在),LLM 把它当 live 约束去捍卫,而非提更好的新想法。ADR-0022 的设计文档接走了第二职,ADR 就能卸重。

考虑过:① 降为纯决策日志(扔 schema/CI,最简但失 provenance + design_refs 链);② 只去锚不动机制(不解决"重/出错")。选**轻量化保留 as-code**:保住 design_refs 链 + 机器可读 + 轻 CI,同时砍掉重和错的来源。

## 后果

- **去锚定(核心)**:推理从 `docs/design/` 出发,不从 ADR 堆;过期 ADR 自动加大字"历史·不代表现行"banner;ADR 是按需查的档案。
- **轻量**:schema 必填只剩 `id/title/status/date`;新增轻核心 `decision`/`why`;`deciders`/AgDR(agent/model/session/trigger)/consulted/informed 全降可选;模板瘦身。
- **退役改廉价**:`status: superseded` + `superseded_by`(ADR)**或** `superseded_note`(一行去向)即可,不必写整篇 superseding ADR。
- **CI 去错源**:删 supersede 双向回指不变式(半链总误报);保留"指向存在 + 状态自洽" + 新的 `design_refs` 双向链。
- **代价/接受**:supersede 链不再强双向一致(靠 banner + design_refs 兜);存量 22 篇 ADR 不受影响(新字段可选、旧字段仍允许)。
- **设计章节**(`design_refs`):`docs/design/README.md`(加了"去锚定"原则 + 四工件定位表)。
- amends ADR-0017(as-code ADR 标准)的"重"那部分:0017 的 as-code 框架留着,只把仪式砍轻。

> 注:本文是决策档案,不是现状参考。ADR 机制现状看 `docs/design/README.md` + `adr/README.md`。
