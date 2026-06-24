---
id: "0045"
title: "能力 kind 二族(标准件/个性化)+ hand-fused 命名 + (kind×hand) 物化器"
status: accepted
date: 2026-06-24
decision: "把资源 kind 从扁平枚举重组成两族 + 一异类:① 标准件(skill/mcp/profile,有跨 L2 标准协议=SKILL.md/MCP/A2A)→ hand 与 kind 正交、`hand:'*'` 合法、ruler 可投;② 个性化(平台专有、无跨平台标准,如 cc-plugin/cc-workflow)→ **hand 编进 kind 名**作结构不变式、`hand:'*'` 结构非法、self_supplement 物化;③ 引擎原生异类(toolset)移出资源注册表归 enforcement。给资源加机器可校验的 `portability: portable|hand-bound` 声明,validator 强制 hand-bound kind 名 ↔ `labels.hand` 一致(结构性抓住 cc-plugin `hand:'*'` bug)。物化补成 **(kind×hand) 两层派发**:ruler 投标准件内容原子(skill/mcp/rules,已 live);`self_supplement` 从'指针'升为真物化器注册表,per-enable 触发(cc-plugin → `claude plugin install`+enabledPlugins;cc-workflow → 写/软链 .js)。配套:`plugin → cc-plugin` 正名、`cli` 归 portable+install-hint、硬轴(hand/project)显式必填不继承(同防漂移根)。"
why: "扁平 kind 枚举 {skill,mcp,plugin,toolset,cli} 把标准件/个性化/服务/引擎原生混成一层,漏成三症状同根:① cc-plugin 标 `hand:'*'`(team/core/resources.yaml:301)与'plugin=cc 专属'自相矛盾=hand 当可填 label 会漂;② 物化对不同 kind 本质不同却无 (kind×hand) 派发表 → plugin 真装漏到 install-team 批量、cc-workflow 完全没接(capability-materialization §3-4 读码确认);③ 现有抽象 open-closed 在 hand 上成立、在 kind 上不成立。一处声明(portability + hand-fused 命名)同治三症。判据=标准化程度:有跨 L2 标准协议→标准件(hand 正交、ruler 投);平台专有→个性化(hand 编进名、self 物化)。关键反例:codex 的 skill 就是标准 SKILL.md(hands.yaml:106 '同 CC,无单独 codex-skills.yaml')→ 落标准 `skill` 不劈 `codex-skill`;codex 的 profile 是 L2 不是 kind → role 或 peer。故是'按标准化逐 kind 条件非正交',不是'彻底非正交'(后者会碎掉可移植标准件,撞不锁死)。"
design_refs: ["team-paradigm", "capability-materialization", "team-paradigm-execution-plan"]
depends_on: ["0034", "0036", "0024", "0044"]
related_to: ["0011", "0039"]
deciders: [founder, architect]
tags: [team, capability, kind, materialization, ruler, hand-fused, anti-drift, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-06-24 team 精简范式梳理(资源两族 + labels/axes/kind 三轴系 + 物化↔反向投射同表)"
---

# 0045. 能力 kind 二族 + hand-fused 命名 + (kind×hand) 物化器

> **草稿(proposed)。** 决议来自 [`team-paradigm.md`](../design/team-paradigm.md) §2/§3/§4 + [`capability-materialization.md`](../design/capability-materialization.md) §5;落地编排见 [`team-paradigm-execution-plan.md`](../design/team-paradigm-execution-plan.md) P2-P4。accept 时须把本 id 回写进 design_refs 章节的 `adrs`。

## Y-statement

在 _OC 要让"启用一个资源 → 真物化到执行手"对所有 kind 都成立、且不撑爆一人公司维护面、不锁死任何 L2_ 的语境下,面对 _扁平 kind 枚举把标准件/个性化/引擎原生混成一层、导致 hand 漂移 bug + (kind×hand) 物化器缺口 + open-closed 只在 hand 不在 kind_,我们决定 _按标准化程度把 kind 分成标准件/个性化二族(+ 引擎原生异类),个性化 kind 把 hand 编进名作结构不变式,并把物化补成 (kind×hand) 两层派发(ruler 投标准件内容原子、self_supplement 升为真物化器)_,放弃 _扁平不分族(继续漏接+漂移)、彻底非正交(碎掉可移植标准件)、把个性化折进 profile(profile≠tool)_,以达成 _防漂移结构化 + open-closed 补到 kind 轴 + ruler/self 职责清晰_,接受 _resources.yaml 批量改名(plugin→cc-plugin 27 条)+ self_supplement 要写真物化器 + 需回归_。

## 为什么 / 取舍

**触发**:`/team enable` 对非标准 kind(cc-plugin/cc-workflow)物化不真生效(capability-materialization §3 读码:plugin 真装只在 install-team 批量、cc-workflow 无 squad 槽 projector 零处理),且 `resources.yaml:301` cc-plugin 标 `hand:'*'` 与"plugin=cc 专属"矛盾。

**两族判据(标准化程度):**

| 族 | 成员 | 判据 | hand×kind | 物化后端 |
|---|---|---|---|---|
| **标准件** | skill · mcp · profile | 有跨 L2 标准协议(SKILL.md/MCP/A2A) | **正交**(`hand:'*'` 合法) | **ruler**(skill/mcp/rules 已 live);profile 落点平台特化(CC→self / Codex→ruler) |
| **个性化** | cc-plugin · cc-command · cc-hook · cc-workflow · codex-agent | 平台专有、无跨平台标准 | **非正交**:hand 编进 kind 名,`hand:'*'` 结构非法 | **self_supplement**(真物化器注册表) |
| **引擎原生(异类)** | toolset | 引擎内置工具面,非获取来的资源 | — | enable/disable(enforcement),移出资源注册表 |

**关键取舍:**
- **为什么 hand 编进 kind 名**:hand 当可填 label 会漂(cc-plugin `hand:'*'` bug);把 hand 编进 kind 名 = 结构不变式,改名后该 bug 不可能再现。
- **为什么不彻底非正交**:codex skill 是标准 SKILL.md → 立 `codex-skill` 会人为劈裂可移植能力、丢跨手复用、撞使命"不锁死"。正交是默认、融合是例外,逐 kind 按标准化自动判定。
- **为什么不 folding into profile**:`profile ≠ skill/mcp`(ADR 0034 §1,agent 用 tool ≠ agent)。一捆装备不是一个 agent。
- **为什么物化是 (kind×hand) 表而非散落 if**:物化对不同 kind 本质不同;给特化保留携带自己物化器的命名 kind,比打散成原子更清楚 —— 这是 cc-plugin 配当独立 kind 的根本理由。

**硬轴显式必填(同防漂移根)**:`hand`/`project` 每个 role/resource 显式声明、不从 defaults 继承 —— 继承硬轴 = 漂移向量,与 cc-plugin `hand:'*'` 同根。

## 后果

- **好**:① 防漂移结构化(validator 抓 hand-bound↔hand 不一致);② open-closed 补到 kind 轴(加一种特化 kind = 往 (kind×hand) 表加一行);③ ruler(标准件内容原子)/ self(profile + 个性化)职责清晰;④ 与 ADR 0044 gateway 的"工具扁平+前缀=roster 扁平+标签"同构,一套组织哲学打通 team+tools。
- **坏 / 代价**:① `resources.yaml` 批量改名(plugin→cc-plugin 27 条)+ 逐条标 portability;② `self_supplement` 要从指针写成真 (kind×hand) 物化器;③ toolset 移出资源需迁;④ 需回归(gen-profiles `.gen` + selftest + CI)。
- **后续动作(验证门)**:见 [`team-paradigm-execution-plan.md`](../design/team-paradigm-execution-plan.md) P2(硬轴显式,`.gen` byte-identical 门)/ P3(kind 二族 + validator 抓 `hand:'*'`)/ P4(enable 真装 smoke)。**brain-mcp 0 改动**:全在 team adapter 层。**路由面不感知物化**:plugin/workflow 是携带装备,不进 routing。
- **不预建空 kind**:cc-workflow/cc-command/cc-hook 只在 P4/真资源出现时才加,不铺空。

## 关联
- design:[`team-paradigm.md`](../design/team-paradigm.md)(§2 资源两族 · §3 labels/axes/kind 三轴系 · §4 物化双后端)· [`capability-materialization.md`](../design/capability-materialization.md)(三类资源 + (kind×hand) 缺口诊断)· [`team-paradigm-execution-plan.md`](../design/team-paradigm-execution-plan.md)(P2-P4)。
- ADR:0034(元模型 v2,profile≠tool)· 0036(底座编译器 + ruler/projector)· 0024(能力联邦)· 0044(agentgateway,mcp 物化=共享指针)· 0011(hand 失明)· 0039(每项目 squad)。
- 代码锚点:`team/core/resources.yaml:301`(hand:'*' bug)· `team/scripts/roster_resolver.py:27`(RESOURCE_KINDS)· `team/scripts/projector.py:179-190`(self_supplement/project)· `team/scripts/install-team.sh:163,213`(plugin 批量装)· `brain-mcp/selftest_squad.py:36`(squad 槽)· `team/bridge/hands.yaml:106`(codex skill=标准 SKILL.md)。
