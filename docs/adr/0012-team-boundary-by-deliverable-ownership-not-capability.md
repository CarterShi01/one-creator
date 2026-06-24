---
id: "0012"
title: "team 边界按『交付物所有权(owns/does_not)』切,不按能力 —— 让 OC 能切出不相交的卡"
status: superseded
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev, pm]
informed: [qa]
tags: [architecture, team, roster, capability, ownership, brain-mcp]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 team 构建讨论(承接 ADR 0011 吞并/重叠)"
trigger: "追问:team 构建不好也会触发 ADR 0011 的吞并/并行重叠,它是上游,该怎么设计"
supersedes: null
superseded_by: "0016"
depends_on: ["0007", "0011"]
related_to: ["0005", "0008"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0016](0016-radical-realignment-to-native-hermes.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0012. team 边界按『交付物所有权』切,不按能力

> **Y-statement**:在"ADR 0011 暴露的吞并/并行重叠,其上游是 **team 边界切法** —— 现状 `roster.yaml` 里
> 角色之间**能力(skills)严重重叠**(`software-development` 横跨 architect/dev/frontend/qa/security/
> code-reviewer/mongolist 7 个角色),区分只在 `does:` 一句散文,既非机器可检、又有真重叠(如『写测试』
> dev 和 qa 都能做)"的背景下,我们决定:**team 的角色边界按『交付物所有权』切,不按能力切** —— 每个
> role 显式声明 `owns`(它独占产出的交付物,**各角色互不相交**)+ `does_not`(交接边界/非目标);
> **能力(skills)允许重叠、不去强行收窄**(能力注定共享,且 ADR 0011 已证 capability-scoping 拦不住吞并);
> **每类交付物全局唯一 owner**;orchestrator 角色(cto/pm)`owns` 的是『路由/票』而非任何执行交付物。
> 放弃"按能力切角色""用 `resource_scope` 把角色钉死到固定路径(太绝对、不通用)";以达成 **OC 能按
> 『一角色一交付物』切出边界不相交的卡 → 给 ADR 0011 的防吞并/资源所有权一个干净的分区**,接受
> "本质纠缠的目标仍切不干净 → 残留靠事后 reconcile(no silver bullet 对 team 同样成立)"。

## Context and Problem Statement

ADR 0011:一个通用手会把本不属于它卡的活吞掉(①)、并行手会重叠(②);**能不能机制兜住,前提是卡能被
切成边界不相交的单元**。而**卡的边界继承自角色的边界**——所以 team 怎么切角色,是 0011 的上游。

现状 `team/core/roster.yaml`(实读):
- **角色按『职责/交付物』分(`does:`)是对的本能**:cto「只路由、自己绝不执行」、pm「不实现」、
  code-reviewer「绝不评审自己写的」、architect「接口契约」vs dev「实现」vs qa「测试」。
- **但三处隐患**:① **能力重叠**——`software-development` 横跨 7 个 eng 角色,任一手**有能力**做别人的活,只靠
  `does:` 拦(= 0011 说的"靠自觉");② **边界是散文**——`does:` 是一句话,OC 切卡 / 手判边界全靠读它,
  不可机检;③ **真重叠**——"写测试"dev(有 software-development)和 qa 都能做,归属没唯一化。

## Decision Outcome

### 一、边界轴 = 交付物所有权,不是能力
- 每个 role 在声明层(ADR 0007 的 `team/`)显式带:
  - **`owns`**:它**独占产出**的交付物类型(各角色互不相交)。例:architect→`设计文档/接口契约`;
    dev→`实现/draft PR`;qa→`测试 + 测试报告`;security→`安全审结论`;mongolist→`编码/整形模块`;
    cto→`路由/看板卡`(不产执行交付物);pm→`需求票/优先级`。
  - **`does_not`**:交接边界 / 非目标(防吞并的**负空间**)。例:dev `does_not: [写测试, merge, 部署]`;
    architect `does_not: [写实现]`;cto/pm `does_not: [任何执行]`。
- **能力(skills)允许重叠、不动**:coding 这类能力注定共享;ADR 0011 已证收窄能力拦不住吞并。**真正承重的是
  『谁拥有这个交付物』,不是『谁有这个能力』。**

### 二、每类交付物全局唯一 owner
消除真重叠:把"写测试""merge""部署"等每一类交付物**指定唯一 owner**(写测试=qa、dev `does_not`;
merge=创始人、人人 `does_not`)。**一类交付物只能挂一个角色名下。**

### 三、orchestrator 角色 = owns 路由,不 owns 执行
cto/pm/chief-of-staff 的 `owns` 是『卡/路由/票/简报』,`does_not: [执行]`。这把 ADR 0008/0009/0011 的
"单写者 / report-only / 不写结构"在**角色层**也钉死:编排角色天生不产执行交付物。

### 四、不要 `resource_scope`
曾考虑给角色钉死"碰哪些路径"——**否决**:太绝对、不通用(很多交付物不是文件;路径会变;跨项目不成立)。
边界用**交付物所有权(语义)**表达,落到资源是 ADR 0011 在**卡级** `touched_resources` 的事,不是角色级硬绑。

### 五、它怎么解 ADR 0011
- 角色 `owns` 不相交 → OC 按**『一角色一交付物』**粒度切卡 → 手拿到的卡**就是**它的交付物,**没有别的卡可吞**(①没土壤)。
- 卡边界继承角色边界 → 卡天然不相交 → ADR 0011 的"OC 不让碰同资源的卡并行 / 后置态判完成"有**干净分区**可用(②有抓手)。
- 能力重叠**不再是问题**——边界在所有权,与能力正交。

## Consequences

- **好**:卡能被切成边界不相交的单元(0011 的前提);能力重叠不再危险;编排/执行在角色层就分开;边界从散文升级为可机检声明 → `team_manifest` 可暴露给 OC 切卡用。
- **坏 / 代价**:本质纠缠的目标仍切不干净 → 残留靠事后 reconcile(no silver bullet);需要一轮"给每类交付物定唯一 owner"的梳理(消除 dev/qa 等模糊)。
- **零 Hermes 侵入**:全是 `team/`(我们自己的声明层)+ brain-mcp 派生面的改动,不碰 vendor/hermes-agent。
- **后续动作**:
  1. roster schema 加 `owns` / `does_not`(进 ADR 0007 ① 声明层;先 core 的 eng + leadership 角色)。
  2. 梳理并唯一化每类交付物的 owner(重点消除 dev↔qa『写测试』、各 review 角色的边界已较清晰可保留)。
  3. `team_tools`/`team_manifest` 暴露 `owns/does_not`;OC `decompose/route` 据此按"一角色一交付物"切卡 + 填 `touched_resources`(衔接 0011)。
  4. orchestrator 角色补 `does_not: [执行]`(cto/pm/chief-of-staff)。

## Links

- 依赖 ADR:**0011**(吞并/重叠;本 ADR 是其上游 team 侧解,提供"不相交的卡")、**0007**(capability 声明层,`owns/does_not` 进①)。相关 **0005**(OC 定位)、**0008**(单写者;orchestrator 不执行同源)。
- 实读:`team/core/roster.yaml`(能力重叠现状)、`team/TEAM.md`、`team/routing.md`(信号→角色 + 交接链 + 护栏)、`brain-mcp/team_tools.py`(`roster_query`)。
- Kanban:(讨论中直接拍板,无对应卡)
