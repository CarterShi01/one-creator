---
id: "0046"
title: "能力反向投射 + 有门 skill-promote(手商店 → 中心抽象)"
status: accepted
date: 2026-06-24
decision: "把'能力反向投射'(手商店对象 → 注册进中心 team 抽象)定为**物化的镜像**,复用同一 (资源性质 × hand) 分类。`/learn` 已是抽象引擎(context → 运行态私有 skill,落 `hermes-home/profiles/<role>/skills/`),为其补一条**有门的 skill-promote ①→②**:① = 运行态私有 skill,② = roster `descriptor.skills[]`(as-code 蓝图、可被编排器/别的手感知),**镜像记忆 promote 的 `write_approval` 门**。落点按三类分(判据=装进我某 role 身份=装备 / 有独立 loop·入口我去调用委派=peer):① 可投影原子(skill/mcp)→ 入册 resources + bind(+ descriptor.skills 派生,见 ADR 0045/P5);② 手特化(cc-plugin/cc-workflow)→ hand-fused kind;③ peer 产品/agent(如 Codex 桌面独立产品)→ 注册成独立 A2A 名片/MCP peer、路由委派,**不折进 role**。L2 商店反向导入(源 B)= 读已接入手本地 store 规约成资源/A2A skill,与 `/learn`(源 A)共用 promote 尾巴。promote **永远 HITL、一次一条、强制角色归属判断**,归 team-builder 生命周期。"
why: "上游编排 + 别的手感知能力是 roster 单源**白送**(card↔string 同源不变式);唯一真缺口 = 把手商店对象注册进中心(② 落点 = `descriptor.skills[]`,ADR 0045/P5 的 bind 派生使其工作)。`/learn` 已经在'从 context 抽象出一条 skill'(deposit + 周 reflect 用原生 skill_manage 沉淀成角色私有 skill),但它**不碰 roster 蓝图、不进路由/感知面** —— 差的只是一条把私有运行态 skill 顶进蓝图的 promote 尾巴。**不能做成自动反射**:实测盲改 description 路由准确率降 80→75,瓶颈是角色设计重叠而非措辞 —— 反向投射必须人审、一次一条、带角色归属判断,绝不自动灌路由面。**peer 折进 role 是范畴错误**:有独立 loop 的产品该当 A2A peer 委派(ADR 0044 已有 Agent Card 结构),把它塞进某 role 的 skills 是把'调用对象'误当'装备'。"
design_refs: ["team-paradigm", "capability-materialization", "team-paradigm-execution-plan"]
depends_on: ["0045", "0021", "0009", "0034"]
related_to: ["0024", "0011", "0044", "0005"]
deciders: [founder, architect]
tags: [team, capability, reverse-projection, reflux, promote, a2a-peer, hitl, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-06-24 team 精简范式梳理(物化↔反向投射同表 + 反向回流落点三类 + /learn 引擎复用)"
---

# 0046. 能力反向投射 + 有门 skill-promote

> **草稿(proposed)。** 决议来自 [`team-paradigm.md`](../design/team-paradigm.md) §5;落地编排见 [`team-paradigm-execution-plan.md`](../design/team-paradigm-execution-plan.md) P6。依赖 ADR 0045(三类落点的 kind 家族)先行。accept 时须把本 id 回写进 design_refs 章节的 `adrs`。

## Y-statement

在 _OC 要让某只 L2 手自带商店里的能力(skill/profile)被上游编排和别的手感知、且不锁死在手本地、不撑爆维护面_ 的语境下,面对 _中心抽象只靠 roster 路由面被感知、而手商店对象进不来这条路;`/learn` 已能抽象出 skill 却只落角色私有运行态、够不到蓝图_,我们决定 _把反向投射定为物化的镜像(同一 (资源性质×hand) 分类),复用 `/learn` 抽象引擎 + 补一条有门 skill-promote ①→②(镜像 write_approval),落点按可投影原子/手特化/peer 三类分_,放弃 _新建平行反向通道、自动 promote、不分类全塞 descriptor.skills_,以达成 _能力联邦闭环(感知 roster 单源白送)+ 不锁死(② 是 as-code 可移植)+ glue-only(复用既有件)_,接受 _promote op + L2 store reader 是新工件 + 依赖 ADR 0045/P5 先落 + promote 必须 HITL_。

## 为什么 / 取舍

**两件事先分清(防混淆):**
- **感知共享 = 白送**:能力一旦进 roster,编排器 decompose + 别的手 `team_surface` 经单源自动都感知(`validate_roster` 的 card↔string 同源不变式守)。这不是缺口。
- **唯一缺口 = 入册**:把手商店对象搬进 roster 的可感知槽位(② = `descriptor.skills[]`)。ADR 0045/P5 让 descriptor.skills 从 bind 派生 → ② 落点才真工作。

**`/learn` 是现成抽象引擎,差 promote 尾巴**:`learn_deposit` → 项目记忆 + 周 reflect 用原生 `skill_manage` 沉淀成 `hermes-home/profiles/<role>/skills/<n>.md`(① 运行态私有)。它**不碰 roster、不进路由面**(ADR 0021 定性=纯手侧假肢)。反向投射 = 给它接 `① → ②` 的有门 promote。

**两个源喂同一引擎**:源 A = 本次 session 学习(`/learn`);源 B = L2 商店已有成品对象(反向导入,跳过蒸馏)。共用同一条 promote 尾巴。

**三类落点(判据:装进 role 身份=装备;有独立 loop/入口我去调用委派=peer):**

| store 对象 | 落点 | 感知 | 执行可移植 |
|---|---|---|---|
| 可投影原子(skill/mcp) | 入册 resources + bind(+ descriptor.skills 派生) | ✅ 自动 | ✅ 任何手可绑 |
| 手特化(cc-plugin/cc-workflow) | hand-fused kind(ADR 0045) | ✅ 自动 | ⚠️ 锁在该手 |
| peer 产品/agent | 独立 A2A 名片/MCP peer,路由委派 | ✅ 自动 | — 它自己跑 |

**取舍:**
- **A(选中)**:复用 `/learn` 引擎 + 有门 promote + 三类落点。
- **B(弃)**:新建平行反向通道 —— 撞 glue-only,且与 `/learn`/记忆 promote 重复造轮子。
- **C(弃)**:自动 promote(像 deposit 那样无门)—— 灌路由面降准确率(80→75)、污染护城河语义。
- **D(弃)**:不分类全塞 `descriptor.skills[]` —— peer(有独立 loop 的产品)折进 role 是范畴错误。

## 后果

- **好**:① 能力联邦闭环(借 L2 脑/商店却不锁死,② as-code 可移植回流);② 复用 `/learn` 引擎 + team-builder 链 + 记忆 promote 门型 + ADR 0044 A2A 名片,净新增仅一个有门 promote op + 一个 L2 store reader;③ 单源保证(入册即一致感知,零 N×M 接线)。
- **坏 / 代价**:① promote op + L2 store reader 是新工件;② 依赖 ADR 0045(kind 家族=落点分类)+ P5(descriptor.skills 从 bind 派生)先落 → 排在关键路径末尾;③ peer 反向导入要触达手本地 store(读盘/跨机经 a-win 桥)。
- **后续动作(验证门)**:见 [`team-paradigm-execution-plan.md`](../design/team-paradigm-execution-plan.md) P6 —— 导入 Codex SKILL.md → promote → decompose 感知(smoke);peer 注册 → A2A 名片可路由;**无创始人 YES 时 promote 被门挡住(硬验收)**;**路由准确率不回退**(继承 P5 的门)。**brain-mcp 0 改动**;`/learn` deposit(无门、写私有运行态)语义不变。

## 关联
- design:[`team-paradigm.md`](../design/team-paradigm.md)(§5 反向投射 · §6 descriptor.skills 从 bind 派生)· [`capability-materialization.md`](../design/capability-materialization.md)(§1 三类判据)· [`team-paradigm-execution-plan.md`](../design/team-paradigm-execution-plan.md)(P6)。
- ADR:0045(kind 二族 = 三类落点)· 0021(reflux = `/learn` 引擎 + 记忆 promote 门型)· 0009(Hermes 中心 + 单写者)· 0034(profile≠tool,descriptor/A2A)· 0024(能力联邦)· 0044(A2A 名片 / peer 结构)· 0005(全局记忆 write_approval 门型镜像)。
- 代码锚点:`brain-mcp/learn_api.py`(learn_deposit)· `brain-mcp/reflux.py`(deposit/reflect)· `team/scripts/oc-reflux-reflect.py`(周 reflect)· `team/scripts/roster_resolver.py`(render_agent_card / descriptor.skills)· `team/.gen/agent-cards/`(A2A 名片产物)。
