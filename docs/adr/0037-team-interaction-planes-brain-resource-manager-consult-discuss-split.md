---
id: "0037"
title: "大脑=L2手资源管理器 · /team 面↔大脑 profile 两侧对齐(chief-consultant 拆 team-consult/team-discuss · /team <profile>)"
status: accepted
date: 2026-06-21
deciders: [founder, architect]
tags: [team, interaction-planes, brain-as-resource-manager, profile-alignment, consult, discuss, naming, glue-only]
decision: "把'大脑 Hermes = 所有 L2 手的资源管理器(管 skill/mcp/plugin/profile 四类资源,手侧统一经 /team 命令消费)'确立为 team 交互的心智模型,并让每个 /team 面与一个大脑侧 profile 一一对齐:① chief-consultant 一身二职(只读咨询 + 议事 chair)拆成 team-consult(咨询面 /team <目标> 的大脑侧对齐,只读推荐 profile/架构/缺口)+ team-discuss(议事面 /team discuss 的 council chair);② /team cto 正名为 /team <profile>——能拆卡由 kanban-orchestrator 能力决定,cto 只是位置最高/默认的 orchestrator,非唯一;③ meta 治理 profile(agent-ops/oc-revolution)= 大脑独占,hand:none、不投影 L2 手侧,oc-revolution 补 hand:none(此前缺省落 claude-code 会被误投手侧)。team_discuss/oc-discuss.py/team.md 的默认 chair 从 chief-consultant 改指 team-discuss。"
why: "ADR 0035 把交互理顺成三正交面后,'咨询'能力仍碎在三处(CC 内联 /team <目标> · brain consult() 引擎 · chief-consultant 的 .md prose),且 chief-consultant 名为 consultant、唯一硬接线却是议事 chair(team_discuss(chair=) 默认值)——名实不符、两侧(手 /team {consult,discuss} 与大脑 profile)不对齐。同时 /team cto 把'拆卡'这一面绑死在某个角色名上,与 ADR 0034'能力决定行为'(能拆卡=有 kanban-orchestrator 能力,非角色专属)相悖。再者 oc-revolution 作为治理 OC 自身的 meta profile 却缺 hand 标签→缺省落 claude-code→被投影成 CC subagent,违背'治理资源本身的活归大脑、手只经 /team 消费'的资源管理器模型。把这些一次对齐:一能力↔一 profile↔两侧入口,名字镜像 /team 子命令(team-consult/team-discuss),消除碎片与名实不符;面命名去角色化(/team <profile>);meta profile 收归大脑独占。全程只加不减:咨询/议事/拆卡/装备四面能力悉数保留,仅更清晰地归位 + 新增 team-discuss 专职 chair profile。"
design_refs: ["collaboration"]
superseded_by: null
depends_on: ["0034", "0035"]
related_to: ["0024", "0025", "0032", "0036"]
---

# 0037. 大脑=L2手资源管理器 · /team 面↔大脑 profile 两侧对齐

> **一句话(Y-statement)**:在"ADR 0035 理顺三面后,咨询能力仍碎在三处、chief-consultant 名实不符(名 consultant 实为议事 chair)、/team cto 把拆卡面绑死角色名、oc-revolution 缺 hand 被误投手侧"的 context 下,面对"两侧(手 /team 子命令 ↔ 大脑 profile)不对齐 + 面命名绑角色 + meta profile 越界下手"的题,我们决定**确立'大脑=L2手资源管理器'心智模型 + 让每个 /team 面与一个大脑 profile 一一对齐(拆 chief-consultant→team-consult/team-discuss、/team cto 正名 /team <profile>、meta profile 收归 hand:none 大脑独占)**,放弃"一个 profile 身兼咨询+议事、面命名绑某角色、治理 profile 缺省投影手侧"的旧形态,以达成**一能力↔一 profile↔两侧入口对齐 · 名实相符 · 能力决定行为 · 治理归大脑**,接受**一次跨 roster/角色/brain-mcp/命令/测试/文档的收口成本**,且**只加不减**(四面能力全保留 + 新增专职 chair)。

## 心智模型(本 ADR 确立)

**大脑 Hermes = 所有 L2 手(CC/Codex/…)的资源管理器**;它管 4 类资源 —— **skill · mcp · plugin · profile**。手侧不直接持有/编排这些资源,而是统一经 **`/team` 命令**消费大脑的资源管理能力。`/team` 每个面 = 从某类资源的管理角度切出的动作,与一个大脑侧 profile 一一对齐(同源、同行为,只是一个活在手的 slash command、一个活在 Hermes chat)。

| `/team` 面 | 操作的资源 | 对齐的大脑 profile | 底层 |
|---|---|---|---|
| `/team <目标>`(咨询,L2) | profile | **team-consult**(只读推荐 profile/架构/缺口) | `team_roster(question=)`→`consult()` + 实时 roster |
| `/team <profile>`(编排,L2) | profile | 该 profile 自身(`cto` 是位置最高的 orchestrator,非唯一) | `team_surface` + `team_commit` |
| `/team equip`(L1) | skill/mcp/plugin | (无 profile;本地投影) | `equip.py` + `projector.py` |
| `/team discuss` | profile(借身份) | **team-discuss**(council chair) | `team_discuss`→`oc-discuss.py` |

## 决策细节

1. **chief-consultant 一身二职 → 拆成两个对齐 profile**(均 hand:none、leadership、core):
   - **team-consult**:`/team <目标>` 咨询面的大脑侧对齐 —— 读实时 roster 推荐最合适的 profile + 配套能力建议 + 介绍架构 + 指缺口,只读不执行。
   - **team-discuss**:`/team discuss` 议事面的 council chair —— 中立挑 panel、组织多 profile 辩论、收敛 memo(ADR 0032)。`team_discuss(chair=)`/`oc-discuss.py`/`team.md` 默认 chair 改指它(ADR 0032 §62 的"新设 council-chair"选项落地)。
2. **`/team cto` → `/team <profile>`(面命名去角色化)**:能拆卡 = 有 `kanban-orchestrator` 能力,任何持该能力的 profile 都能;cto 只是位置最高/默认那个,非唯一(与 ADR 0034"能力决定行为"一致)。当前角色群事实上只有 cto 持该能力 = 人口问题(扁平退化态),面的命名不该绑死角色。
3. **meta 治理 profile = 大脑独占**:`agent-ops`(管理资源)、`oc-revolution`(进化资源)是大脑自己的治理功能,非"手"→ `hand:none`、不投影 CC subagent。`agent-ops` 已 hand:none;`oc-revolution` 补 `hand:none`(此前缺省落 claude-code 会被误投手侧)。其能力(research/web/file/code_execution/write-adr)经显式 bind 全保留;失去的仅是组级 binding 给 `hand != none` 的 CC 专属 plugin(document-skills)—— 对 hand:none 的 Hermes 原生 profile 本就不适用,非能力损失。

## 边界钉死(防新 profile 跟邻居混)

- **咨询(L2)vs equip(L1)**:咨询答"该找哪个 *profile*";equip 答"给手配哪个 *skill/mcp/plugin*"。一个找人、一个配装备。
- **咨询(只读)vs agent-ops(读写超集)**:team-consult 只推荐不写;agent-ops 真写/装/部署/体检/下线。team-consult = agent-ops "搜内部/推荐"那一站的只读人格化前端。
- **咨询(不落卡)vs `/team <profile>` 编排(落卡)**:推荐止于建议;真拆卡落共享 board 必须进有 orchestrator 能力的 profile + 创始人显式点头(单写者,ADR 0009)。
- **议事(team-discuss)vs 咨询(team-consult)**:多方辩论收敛 memo vs 单点只读推荐。

## 影响 / 关系

- **不破任何既有功能(只加不减)**:咨询/议事/编排/装备四面悉数保留;新增 team-discuss 专职 chair profile;roster 角色数 +1(chief-consultant→team-consult 改名 + team-discuss 新增)。
- **ADR 0035 延续**:本 ADR 在其三面基础上做"两侧对齐 + 命名收口",不 supersede。
- **ADR 0025(agent-ops)延续**:agent-ops 与 team-consult 的"超集/只读前端"关系写清;agent-ops 本身不变。
- **ADR 0032(议事面)落地**:其"可新设 council-chair"选项由 team-discuss 实现;默认 chair 从 chief-consultant 改 team-discuss。
- **不碰**:`team_surface`/`team_commit`/`team_roster` brain-mcp 契约(ADR 0034 Phase 3)、equip 真装步骤(ADR 0036 projector/ruler)、单写者(ADR 0009)。
- **部署**:源码已落 as-code;运行时生效随 `install-team.sh`(team-discuss 是 core,默认装)。
