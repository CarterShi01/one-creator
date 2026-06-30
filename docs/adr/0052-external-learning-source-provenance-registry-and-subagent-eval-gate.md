---
id: "0052"
title: "外部学习源溯源(provenance)+ 学习源注册表 + 入册前 subagent 评估门(扩 0046)"
status: accepted
date: 2026-06-30
decision: "给『从外部开源项目学来的资源』补三件,全挂在既有 0046 promote 管道上、不另起通道:① **provenance**(= SLSA 出处)结构化进 `metadata.provenance`{derived_from, ref, via}(资源与角色皆可带——角色可被 import,见 0046 三类落点),`derived_from` = `team/reference/sources.yaml` 的 id【外键】;② **`team/reference/sources.yaml`** 学习源注册表(`id/repository/ref/license/refresh/miner_skill`):每个外部项目(yao-meta-skill / databuff…)= 一条注册 + `team/reference/<id>/` 镜像 + 一个 miner skill + 定期 refresh(克隆 `sync-hermes-docs.sh` 套路)= 0046『源 B』的泛化(『源 C』:策展外部 repo);③ 在 0046 的 HITL promote **之前**插一道 **subagent 评估门**(借 yao-meta-skill 8 维 rubric 裁剪,出 keep/block/promotable + 分),**喂**创始人 HITL 门、**绝不自动 promote**(守 0046 对自动 promote 的否决)。`validate_roster` 加一条规则 **4e(provenance-FK,与孤儿检查 4d 并列)**:`provenance.derived_from` ∈ `sources.yaml` 的 id。provenance 落 `metadata`(不上顶层:顶层只放协议标准信封,自定义沉 metadata——0047 schema 既定原则,且 SLSA 出处在 K8s/Agent-Skills 惯例里本就属 metadata/annotations)。"
why: "0046 已把 promote 管道(有门、一次一条、三类落点)和『源 A=/learn、源 B=手本地 store』定了,但缺三样这次要的:(a)『这资源从哪个外部项目派生』无可查字段——业界原生术语是 provenance(SLSA:source repo+commit),且 `resources.schema` 的 `metadata` 早预留了 `source` 槽,把它结构化即可,不动顶层、不撞刚 accept 的 0047;(b)0046 源 B 只读『已接入手的本地 store』,而我们要【策展一批外部 repo】(yao/databuff)当长期学习源——需要注册表 + 镜像 + 定期刷,正是 `reference/hermes-docs` 那套的泛化;(c)0046 的门只有『创始人点头』,没有『实时当场评估』——把外部 skill 直接放行风险高,补一道 subagent 评分【喂】那道 HITL 门(不取代、不自动),正好补上『当场评估』这个硬需求,且不破 0046『自动 promote 灌路由面降准 80→75』的红线。`source` 不叫 `source` 而叫 `provenance`:业界 `source` 约定指『本制品自己的出处仓库』,与我们要的『从 X 派生』正相反,SLSA 的 `provenance` 才是『从哪来/怎么产出』的原生伞词。"
design_refs: ["resource-model", "team-paradigm"]
depends_on: ["0046", "0047", "0049", "0034"]
related_to: ["0021", "0024", "0045", "0051"]
deciders: [founder, architect]
tags: [provenance, slsa, learning-source, registry, reference, subagent-eval, promote, hitl, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-06-30 team 深度:外部学习源溯源 + sources 注册表 + 入册前评估门(扩 0046)"
---

# 0052. 外部学习源溯源 + 学习源注册表 + 入册前 subagent 评估门

> 决议来自 [`resource-model.md`](../design/resource-model.md) §11 + [`team-paradigm.md`](../design/team-paradigm.md) §5(0046 promote 前插评估门);依赖 ADR 0046(promote 管道)先行。

## 一句话(Y-statement)

在 _OC 要把『从外部开源项目学技能』做成可溯源、可策展、入册前当场评估的闭环,且复用 0046 而不另起通道_ 的语境下,面对 _0046 缺出处字段、源 B 只触手本地 store、门只有人工点头没有当场评估_ 三个缺口,我们决定 _补 provenance(SLSA,进 metadata)+ `team/reference/sources.yaml` 学习源注册表(0046 源 B 的泛化)+ 在 0046 HITL 门前插一道 subagent 评估门(喂门、不自动)_,放弃 _新建平行反向通道 / 把 provenance 上顶层 / 让评估自动 promote_,以达成 _外部学习可溯源(接 0051 usage 算『哪个源真赚复利』)+ 复用 0046 管道 + 守不自动 promote 红线_,接受 _sources 注册表 + 每源 sync 脚本 + miner skill + 评估 subagent 是新工件 + validate_roster 加 E7 FK_。

## 为什么 / 取舍

**三件补在 0046 上,不另起:**

| 补 | 形态 | 接到 0046 哪 |
|---|---|---|
| provenance | `metadata.provenance`{derived_from→sources.yaml id, ref, via} | 资源/角色入册时带;`via∈{repo-learn, store-import, learn-session, manual}` |
| 学习源注册表 | `team/reference/sources.yaml` + `team/reference/<id>/` 镜像 + miner skill + `refresh` 脚本 | 0046『源 B(手本地 store)』泛化为『源 C(策展外部 repo)』,共用 promote 尾巴 |
| 入册前评估门 | subagent 借 yao 8 维 rubric 裁剪 → keep/block/promotable + 分 | 插在 0046 的『①运行态私有 → ②descriptor.skills』HITL 门【之前】,出建议**喂**门 |

**取舍:**
- **provenance 进 metadata,不上顶层**:0047 schema 既定『顶层只放协议标准信封,OC 自定义沉 labels/metadata』;且 SLSA 出处在 K8s annotations / Agent-Skills metadata 惯例里本就属内层。叫 `provenance` 不叫 `source`:业界 `source`=『本制品自己的仓库』,与『从 X 派生』相反;SLSA `provenance` 才对。
- **评估门喂 HITL、不自动**:守 0046——盲自动 promote 灌路由面降准(80→75)。评估只出分+建议,放行仍是创始人一次一条点头。
- **复用 reference 镜像套路**:`reference/hermes-docs` + `sync-hermes-docs.sh` 已验证;每加一个学习系统 = 注册一行 + 一个镜像目录 + 一个 miner skill,机械可背诵。

## 后果

- **好**:① 外部学习闭环【可溯源】(哪条 skill 从哪学、`derived_from` 外键回指注册表;接 0051 usage 即可算『哪个源产出真被用』);② 复用 0046 promote + reference 镜像,净新增 = provenance 字段 + sources 注册表 + 一道评估门;③ 守 0046 不自动 promote 红线。
- **代价**:① `team/reference/sources.yaml` + `sources.schema.json` + 每源一个 sync 脚本 + miner skill 是新工件;② 评估 subagent + rubric 是新工件;③ `validate_roster` 加规则 4e(FK 校验 `derived_from ∈ sources.yaml`)。
- **改了哪些设计章节**:`resource-model.md` §11(provenance 落点)· `team-paradigm.md` §5(0046 promote 前插评估门,accept 时回写)· `resource-model-execution-plan.md`(新增 E8/E9/E10)。

## 关联
- design:[`resource-model.md`](../design/resource-model.md) §11 · [`team-paradigm.md`](../design/team-paradigm.md) §5。
- ADR:0046(promote 管道 = 本 ADR 的宿主)· 0047(资源/AgentCard/metadata 分层)· 0049(reference vendor-first 分发策略)· 0034 · 0021(/learn 引擎)· 0024(能力联邦)· 0045(kind 家族=落点)· 0051(usage,溯源的消费侧)。
- 代码锚点:`team/core/resources.schema.json`(`metadata.provenance`)· `team/reference/sources.yaml` + `team/reference/sources.schema.json` · `team/materialize/check/validate_roster.py`(E7)· `scripts/sync-<source>.sh`(克隆 `sync-hermes-docs.sh`)· `team/core/skills/learn-from-<source>.md`(miner)· `brain-mcp/.../learn_api.py`+`oc-reflux-reflect.py`(0046 promote 尾巴接评估门)。
