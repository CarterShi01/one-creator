---
doc: design
title: "文档生命周期 — 执行计划(ADR 0057;P1 机制 / P2 canon 摊牌 / P3 清仓治理)"
status: draft
adrs: ["0057", "0049"]
last_reconciled: "2026-07-03"
---

# 文档生命周期 — 执行计划

> 机制模型见 [`idp-standards-layer.md`](idp-standards-layer.md) §10;决策档 ADR 0057。
> 本文只管"怎么落、什么顺序、验收是什么"。**按 0057 自己的规矩:做完一步删一步,
> 全部做完本文 flip status:done 并在同一 commit 退役**(它将成为新机制下第一篇正规退役的执行计划)。
> 硬边界:ADR 子系统零改动;notebook 层不碰。

## P1 — 机制(~半天,纯代码,零内容判断)

| # | 事 | 落点 | 验收 |
|---|---|---|---|
| 1.1 | schema 加受控字段:`status`(枚举)/`summary`/`canon`/`canon_ref`,先 optional(P3 末 flip required) | `design-doc.schema.json` + 新 `ops-doc.schema.json`(runbook/reference);**双侧同步**:idp-standards/records/schema/ + docs/adr/ | schema 校验绿;旧文档(无新字段)不红 |
| 1.2 | validator 新规则:目录×status 矩阵 · canon 唯一性 · canon_ref 存在性 · "单一真相源"字样无 canon → warn · research 含 TODO → warn · 顶层 frontmatter(先 warn,P3 末转红) | `validate-adr.py`(双侧同步) | 每条规则各有红例/绿例 selftest |
| 1.3 | `gen-design-index.py`:frontmatter → README AUTO 区块(canon 域分组);`--root docs` 生成顶层 `docs/README.md`(runbook/reference 分组) | `docs/adr/scripts/` + idp 标准侧 | 幂等重跑零 diff;CI diff 门生效 |
| 1.4 | CI:adr-validate.yml 加 gen-design-index diff 步(顺带修 .github 侧过时注释——审计发现的唯一双侧漂移) | `.github/workflows/` + `records/ci/` | CI 绿 |

## P2 — canon 摊牌(需创始人拍板,每域一句话)

**⏸ 待拍板清单**(推荐已给,拍完 P3 执行迁移):

| 抽象域(canon slug) | 推荐 canonical | 同域其余的去向(推荐) |
|---|---|---|
| `team-abstraction` | **team-meta-model.md**(坐标系:selector/binding/A2A/IR/adapter) | ⚠️**代码核验修正**(2026-07-03,不再"并入删"):core-protocol 与 flat-artifact-kinds 各持**不同轴**(core-protocol=core/ 声明协议+labels-as-domain;flat-artifact=command/hook kind 机制+capability-matrix),不该合并;它们 → **canon_ref 附属**(类比 info-interaction 总览+分册)。真正去重的只有**「物化两性质」表**(两处近逐字重复,留 flat-artifact 一处、core-protocol 改 xref)。team-paradigm/team-roster → canon_ref 附属 |
| `resource-model` | **resource-model.md**(ADR 0047/0048 落点) | 与 meta-model 划界写明:meta=骨架/轴/selector,resource=分层/分发/两模式 |
| `learning-loop` | **learning-loop.md**(ADR 0021/0056 落点) | learning-lines → canon_ref(大白话版,降为解释性附属) |
| `install-distribution` | **install-architecture.md**(ADR 0055 落点,现脱册) | 入册 |
| `doc-standard` | **idp-standards-layer.md**(本域) | — |
| `info-interaction` | **info-interaction.md**(总览+分册已是模范结构) | 三分册 → canon_ref |

- 拍板方式:对上表逐行"同意/改"即可;有争议的域先 draft 挂着不阻塞其他域。

## P3 — 清仓治理(体力活,拆卡派手;完成后 flip 机制到严格档)

| # | 事 | 量 | 验收 |
|---|---|---|---|
| 3.1 | design/ 47 篇逐一定 status + summary:21 篇在册章节 → current;**5 篇已完成执行计划 → 删**(team-work-refactor / resource-model-exec / team-refactor-v2-exec + deploy-checklist / brain-mcp-restructure-plan;历史在 git);提案类(team-suggestions/team-portal-ui/rnd-team-buildout-phase1 等)→ draft 或并入 canonical;skillclaw 评估 → research/ | 47 篇 | design/ 只剩 draft\|current;git 历史出现 design/ 的**第一次删除** |
| 3.2 | 顶层 51 → ~25:13 真 runbook 打 `doc: runbook`(带日期的一次性执行记录如 upgrade-2026-06 → research/);10 活参考打 `doc: reference`;~25 一次性调查/评估/旧计划(bug6 调查、Mac 迁移评估、bridge-platform-refactor-plan、capability-projection-plan 等)→ research/ 打归档 banner 或删;3 篇已标取代 → 删 | 51 篇 | 顶层每篇有 kind;`docs/README.md` 生成索引首跑 |
| 3.3 | canon 迁移(代码核验后修正):team-meta-model=canon,core-protocol/flat-artifact/team-paradigm/team-roster=canon_ref 附属(**不删**——各持不同轴);去重「物化两性质」表(留 flat-artifact,core-protocol 改 xref);**修 flat-artifact 假状态**("未合 master"→实际已 live);修关键语义漂移(toolset/cli 已删、plugin→cc-plugin、A2A skills 派生非存) | 4 域 | validator canon 唯一性绿;假状态清除 |
| 3.4 | research 活 TODO 收割:4 篇(hermes-team-playbook / pattern-management / super-team-blueprint / team-eval-system-research)的待办搬 `docs/TODO.md` | 4 篇 | research 无活 TODO(warn 清零) |
| 3.5 | flip 严格档:schema `status/summary` 转 required;顶层 frontmatter warn 转红;gen-design-index 进 CI 必跑 | — | 全量 validator + CI 绿 |
| 3.6 | write-design-doc skill 加"先查户口"步(读生成索引→改写优先→新开必须声明关系) | 1 skill | skill 文本含该步;下一篇 agent 产出的设计文档合规 |
| 3.7 | 本计划退役:flip status:done + 同 commit 删除本文件 | — | 新机制的第一次原子退役 |

## 度量(完成态)

- design/:全在册、索引=frontmatter 投影、每域恰好一 canonical、零 done/superseded 滞留。
- 顶层:51 → ~25,全部有 kind 有 summary,生成索引可导航。
- 行为:agent 写设计文档前强制"查户口";"猜哪份是真的"税清零。
