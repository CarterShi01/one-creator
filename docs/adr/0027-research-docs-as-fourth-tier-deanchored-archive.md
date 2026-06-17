---
id: "0027"
title: "调研档 = 文档体系第四类:去锚定,归 docs/research/"
status: accepted
date: 2026-06-18
decision: "把一次性【调研/设计快照】确立为文档体系的第四类工件(继代码 / design 现状 / ADR 决策之后),统一收进 `docs/research/` + 顶部历史 banner + 明确无权威性;现状只在 `docs/design/`。区别于'活参考'(仍在 shop 的菜单 / 仍成立的机制规范,留 `docs/` 顶层带「活参考」头)。归档前先把仍成立、但 design/ 未写的当前状态【捞料】进对应 design 章节(不丢信息)。"
why: "docs/ 顶层长期散落 ~30 篇 team/能力/编排调研文档 —— 它们既非现状(design)也非决策(ADR),却以'看起来像现状'的姿态被人/LLM 当 live 约束读,过期结论【锚定】思考、拽着捍卫旧架构(正是 ADR-0023 给 ADR 治过的病)。ADR-0023 只去锚定了 ADR,调研档这一类一直没纪律。本 ADR 补上:给它第四类身份 + 物理围栏 + banner,使'现状=design/'这条单一真相源真正干净。"
design_refs: ["README"]
deciders: [founder, architect]
tags: [docs, design-system, de-anchoring, research, single-source-of-truth, glue-only]
depends_on: ["0022", "0023"]
related_to: ["0007", "0016", "0024", "0025"]
agent: architect
model: claude-opus-4-8
session: "2026-06-18 team 调研资产去锚定 + 文档体系第四类"
---

# 0027. 调研档 = 文档体系第四类:去锚定,归 docs/research/

> **一句话(Y-statement)**:在"`docs/` 顶层散落 ~30 篇调研文档、既非现状也非决策、却被当 live 约束读而锚定思考"下,面对"ADR-0022 立了 design/=现状单一真相源、ADR-0023 去锚定了 ADR,但调研档这一类没纪律",我们决定**把调研档确立为第四类工件、统一围栏进 `docs/research/` + banner + 无权威性**,放弃"留在顶层加注释"和"直接删除",以达成**现状真相源(design/)干净不被历史污染**,接受**归档前必须先捞料(把仍成立的当前状态搬进 design/)+ 维护一份 research 索引**的成本。

## 为什么 / 取舍

文档体系原本三类:代码(地面真相)/ `docs/design/`(现状,ADR-0022)/ `docs/adr/`(决策档案,ADR-0023 已去锚定)。但**调研/设计快照**是第四类——一次性产物,价值在"怎么来的",不在"现在如何"。混在 `docs/` 顶层时,它和现状文档平级,读者(尤其 LLM)无从分辨,过期结论便成了锚。

**判据(放哪):**
- 有"选项+取舍+论证" → **ADR**;是**当前状态** → **design/**;是该记住的事实/教训 → **记忆**(reflux)。
- 一次性**调研/设计快照** → **`docs/research/`**(本 ADR)。
- 仍在 shop 的**菜单** / 仍成立的**机制规范**(还在用)→ **活参考**,留 `docs/` 顶层 + 「活参考」头(如 `team-references` / `hermes-orchestration-mechanics` / `orthogonal-layers-and-orchestration`)。

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)第四类 + 围栏 docs/research/ + banner + 捞料** | 现状源干净;历史可追溯不丢;banner 防锚定;与 ADR-0023 同款纪律 | 要逐篇定级 + 捞料 + 改交叉链接(一次性) |
| B 留顶层只加 banner | 改动小、链接不动 | 顶层仍新旧混杂,围栏弱;读者仍易误当现状 |
| C 直接删冗余调研 | 最少文件 | 丢"怎么来的"论证链;不可逆;违背"决策/调研可追溯" |

## 落地

- **物理家**:`docs/research/`(+ `README.md` 索引,标"非现行真相源")。子集合保留结构(`research/oc-1n-modeling/`)。
- **banner**:`⚠️ 历史调研档`(快照,可能已被 ADR 取代)或 `📐 设计深挖`(现行设计的完整稿,如 reflux-v2-design)。
- **捞料铁律**:归档任一篇前,把它仍成立、但 design/ 未写的当前状态结论先补进对应 design 章节;未落地的"债"(如 eval 方法论)留原文 + banner 点名,不伪装成现状。
- **文档体系**:`docs/design/README.md`「三层真相」升「四层真相」,焊进第四类及其无权威性。
- **首批**(2026-06-18,team 调研去锚定):role-team · super-team-blueprint · skill-ecosystem-and-management-research · team-eval-system-research · learning-routing-eval-evolution · learning-hermes-execution-model · hermes-team-{research,playbook} · pattern-management · 整个 oc-1n-modeling/ → `docs/research/`。

## 影响

- 现状推理从 `docs/design/` 出发,顶层 `docs/` 只剩"活参考 + how-to + 入口",噪声大降。
- 新增纪律:出一份新调研 → 落 `docs/research/` + banner,别落顶层;若它产出了现状变化 → 同时更新 design/。
- CI:`design_refs: ["README"]` ⟷ `docs/design/README.md` frontmatter `adrs` 回指(ADR-0022 provenance 不变量)。
