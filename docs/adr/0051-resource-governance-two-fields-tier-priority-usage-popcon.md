---
id: "0051"
title: "资源治理双字段:声明 tier(Priority)+ 实测 usage(popcon);tier-0 = profile-less 共享货架"
status: accepted
date: 2026-06-30
decision: "把资源治理的两个【不同种类】的量拆成两个永不互污的字段:① **tier**(= Debian Priority)——【声明的】本质层级,进 `team/core`(`labels.tier`,值 0..3,0=基础共享),人工拍板、可 selector 命中、当推荐【先验】;② **usage**(= Debian popcon)——【实测的】流行度,进 state 库(`$HERMES_HOME/projects/one-creator/` 用量台账,经 `oc_paths.py`),机器写(brain-mcp dispatch 计数 + CC hook spool,metadata-only)、checkup/advisor 读。两者只在【推荐器读时】撮合(tier 先验 × usage 证据),不落库、不互相回写。**`tier:0` = 共享货架**:装在【手全局作用域】(CC `~/.claude/` 等),供手【裸用(无 profile)】时有默认 skill/mcp/plugin,**不**强绑进每个 per-role profile,故对 E5 孤儿检查【豁免】。本决策落地并取代 `resource-model-execution-plan.md` 悬置的 E6(base profile 显式化)——属性长在资源自身,不另造合成 profile、不散进 hands.yaml。"
why: "资源治理要回答两个【种类不同】的问题:『这资源该多基础/通用』(设计判断,稳定)与『它实际多被用』(现实测量,时变)。把后者塞进声明文件 = 立刻『声明↔现实漂移』(创始人头号反模式:你拍的数字不会自己改);把前者塞进运行态台账 = 丢了人工评审与 git 追踪。Debian 二十年就是分开存——control 文件的 `Priority`(声明该多基础)vs popcon 服务器的实测流行度——我们直接照抄:tier 在 `team/core`(声明、git、可 select),usage 在 state 库(机器写、实测、不进 git 当声明真相)。具体反例钉死必须分开:`a-win`(Windows 控制)是 Codex 的【基础共享件 tier=0】但【极少被调用(usage 低)】——合并成一个字段就表达不了『基础但冷门』。tier-0 解决『手裸用(无 profile)时也要有默认装备』:它是装在手全局层的共享货架,不强绑 per-role profile,故豁免 E5;这比 E6『合成一个 base profile 装基线』更干净——资源的属性长在资源自己身上(单一真相源 = `team/core/resources.yaml`),不另造假 profile、不把基线散进 `hands.yaml`(后者在 `team/materialize/`,会把 team 细节扯出 core)。"
design_refs: ["resource-model", "resource-model-execution-plan"]
depends_on: ["0047", "0048", "0034"]
related_to: ["0045", "0046", "0052"]
deciders: [founder, architect]
tags: [resource-model, tier, priority, usage, popcon, recommendation, declare-vs-measure, profile-less, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-06-30 team 深度:tier/usage 双字段(Debian Priority+popcon)+ tier-0 共享货架取代 base-profile"
---

# 0051. 资源治理双字段:声明 tier(Priority)+ 实测 usage(popcon)

> 决议来自 [`resource-model.md`](../design/resource-model.md) §11;落地编排见 [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md) E7/E11。

## 一句话(Y-statement)

在 _OC 要给资源治理一个『该多基础』+『实际多常用』的双轴,且不让声明与实测互相污染、不让手裸用时无默认装备_ 的语境下,面对 _把『流行度』做成声明 tier 会立刻漂移、而把基线合成一个 base profile 会散落且造假 profile_ 两个陷阱,我们决定 _把 tier(声明=Debian Priority,进 labels/team-core,可 select+当推荐先验)与 usage(实测=Debian popcon,进 state 库,机器写)拆成两个永不互污的字段、只在推荐器读时撮合,并令 tier-0=装手全局的共享货架(供 profile-less 裸用、豁免 E5)_,放弃 _单字段兼表声明与实测 / E6 合成 base profile_,以达成 _声明可评审稳定 + 实测实时不漂 + 裸用有默认货架 + 单一真相源_,接受 _validate_roster 加 tier-0 豁免分支 + gen-profiles 装货架到手全局 + 新增 usage 台账件_。

## 为什么 / 取舍

**两个字段是两个【种类】,不是一个轴的两端:**

| | tier | usage |
|---|---|---|
| 性质 | **声明的**、稳定 | **实测的**、时变 |
| 业界对应 | Debian `Priority`(required→optional) | Debian popcon(popularity-contest) |
| 家 | `team/core`(`labels.tier`,git) | state 库(`$HERMES_HOME/projects/one-creator/`,经 `oc_paths.py`) |
| 谁写 | 人(评审拍板) | 机器(brain-mcp dispatch + CC hook,metadata-only) |
| 谁读 | selector / gen-profiles / 推荐器 | checkup `--usage` / 推荐器 |
| 能 select? | ✅(`tier == 0`) | ❌(运行态,不进声明面) |

**两条铁律(防互污):** ① usage 绝不写进 `resources.yaml`(实测塞声明=漂移);② tier 绝不进 state 库(声明判断要 git 评审+可 select)。两者只在 **推荐器读时** 合成 `sort_key = f(tier 先验, usage 证据)`,读时计算、不回写任何一方。

**tier-0 = 共享货架(取代 E6 base profile):** `tier:0` 装在手全局作用域(`~/.claude/`、`$CODEX_HOME`、Hermes 全局),手裸用(无 profile)即有默认装备;per-role profile 在货架默认之上叠自己的显式 `bind`。对 E5『citizen 不得 profile-less』豁免——它不是某角色的公民,是手全局默认。用 `hand`/`project` 既有轴定向(`{tier:0, hand:claude-code}` = CC 全体货架)。**比 E6 干净**:属性在资源自身(单源),不造合成 profile、不散进 `hands.yaml`。

## 后果

- **好**:① 声明/实测各归其位、永不互污;② tier 可 select + 当推荐先验(冷启动合理),usage 实时反映现实(不漂);③ profile-less 裸用有默认货架,且单一真相源(资源自身 label);④ 落地 execution-plan 悬置的 E6(用更轻机制)。
- **代价**:① `validate_roster` E5 加 `tier==0` 豁免分支;② gen-profiles/install 把 tier-0 装手全局层(非 per-role);③ usage 台账是新运行态件(经 `oc_paths.py`);④ tier 值需人工维护(这是特性=人工设计判断,非 bug)。
- **改了哪些设计章节**:`resource-model.md` §11(本决策 integral)· `resource-model-execution-plan.md`(E6→superseded by E7,新增 E7/E11)。

## 关联
- design:[`resource-model.md`](../design/resource-model.md) §11 · [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md) E7/E11。
- ADR:0047(资源三层/E5 孤儿不变式)· 0048(两模式)· 0034(labels/selector)· 0045(kind 家族)· 0046(promote)· 0052(provenance/usage 消费侧)。
- 代码锚点:`team/core/labels.yaml`(tier 维度)· `team/core/resources.yaml`(`labels.tier`)· `team/materialize/check/validate_roster.py`(E5 豁免)· `team/materialize/render/hermes/gen-profiles.py`(货架装手全局)· `team/scripts/oc_paths.py`(usage 台账定位)· `team/team-ops/checkup.py`(`--usage`)· `team/scripts/advisor.py`(撮合)。
