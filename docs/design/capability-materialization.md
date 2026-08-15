---
doc: design
title: "能力 kind 与物化 — 三类资源 · 手特化 kind(cc-plugin) · (kind×hand) 物化器(已落地)"
status: superseded
canon_ref: team-abstraction
adrs: ["0024", "0036", "0038", "0039", "0045", "0046"]
last_reconciled: "2026-08-08"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# 能力 kind 与物化(三类资源 + (kind×hand) 物化器)

> **历史文档，已由 Distribution v2 取代。** Team 只保留业务 Role/Skill/Resource/Hand 真相；
> target renderer、plugin/profile 形态和安装事务统一位于 `distribution/`。现行设计见
> [`team-core-protocol.md`](team-core-protocol.md) 与 [`install-architecture.md`](install-architecture.md)。
> 下文保留旧 `(kind×hand)` 方案的演进背景，不可作为当前路径依据。

> **本章状态:现状记录。** 原诊断+提议版所提的 (kind×hand) 物化器已全部落地
> (`team/materialize/compile/plugins.py`);施工史在 git,本章只留现状与剩余缺口。
> 关联机制见 [`team-meta-model.md`](team-meta-model.md) §1-4(节点/资源/hand 轴/adapter)、[`platform-projection.md`](platform-projection.md)(投影机制)。

## 1. 立意:enable 一个资源,有三种本质不同的结局

OC 把"能力"统一塞进 `team/core/catalog.yaml` 的 `kind:`,`/team enable` 统一往项目 `squad.yaml` 写一条。
**但"物化"(把启用集真正落到手上)对不同 kind 是本质不同的过程**,不能用一套硬套:

| 类别 | 例子 | enable 干什么 | 物化器 |
|---|---|---|---|
| **可投影原子** | skill / mcp | 投进 profile 配置(各手原生位) | ruler / frontmatter ✅ |
| **手特化装备** | cc-plugin(未来 codex-plugin / cc-workflow) | 跑该 kind 在该 hand 上的**专属安装/写盘** | (kind×hand) 物化器 ✅ `plugins.py` |
| **peer 产品 / agent** | codex 桌面"炒股专家"等独立产品 | **不**装进 profile;注册成 A2A/MCP peer 去委派,或闭口产品走 computer-use | 路由织物 / a-cu ❌ 未建模(真实缺口) |

> 判据:**装进我某个 role 的身份 = 装备**(前两类);**有独立 loop/入口、我去调用或委派 = peer**(第三类)。
> 把第三类硬塞进资源 enable 是范畴错误。

## 2. 手特化 kind:hand 编进 kind 名(结构不变式,已落地)

cc plugin 不是业界标准原语,但有真实位置:`team-meta-model.md` §2 用它当 `hand` 硬轴的范例。已落地为:

- **`cc-plugin` 命名 kind**(`team/core/labels.yaml` kind 闭集含之;未来 `codex-plugin` 同理);
- **hand 编进 kind 名 = 结构性不变式**:名字本身钉死 `hand==claude-code`,hand 不再是可填错的 label
  (`validate_roster` 规则 4c 机检;当年 `hand:'*'` 的自相矛盾 bug 结构上不可能再现);
- 为什么不 folding into profile:`profile ≠ plugin`(agent *用* tool ≠ tool);为什么不散成原子:物化是 kind
  特定的,特化 kind **携带自己的物化器**比打散清楚——这是 cc-plugin 配当独立 kind 的根本理由。

## 3. 现状:(kind×hand) 物化器表(`plugins.py`)

派发两层:`projector.py` 按 `hands.yaml projection` 分流 `ruler | self`(hand 层);self 内部
`self_supplement` 派发到 **`team/materialize/compile/plugins.py` = 按 (kind×hand) 的物化器表**(kind 层):

| kind × hand | 物化动作 | 状态 |
|---|---|---|
| skill / mcp × 任一手 | ruler / frontmatter(`mcpServers:` 等原生位) | ✅ |
| cc-plugin × claude-code | `claude plugin marketplace add` + `claude plugin install`(`team/materialize/install/install-team.sh:141-142`;headless 强装 `CLAUDE_CONFIG_DIR=<profile>` 前缀) | ✅ |
| cc-workflow × claude-code | **待真资源出现再加一格**(不预建空 kind,`plugins.py:6,75` 明注;squad 槽仍 `{profiles,skills,mcp,plugins}`,`brain-mcp/tests/selftest_squad.py:39`) | ⏸ 有意延后 |
| codex-plugin × codex | 同上,待真资源 | ⏸ 有意延后 |
| 外部产品 agent | 不进资源模型(peer 轴,§1 第三类) | ❌ 未建模 |

`/team enable X` = 写 squad enabled 集(即时生效零重启);物化 pass 遍历 squad 按 (kind,hand) 查表执行。
**在 hand 与 kind 两个维度都 open-closed**:加手=加 adapter,加特化 kind=表里加一格。

## 4. 不变式守门(沿用 ADR 红线)

- **hand 编进 kind 名** → hand 不可填错(4c 机检)。
- **brain-mcp 0 改动**:物化全在 team adapter 层,不准加 if-platform / if-kind 分支进 L2 核心。
- **路由面不感知物化**:dispatcher 只按 role description 路由;workflow/plugin 是 profile 携带的装备,
  不进路由面(沿用 [`workflow.md`](workflow.md) 与 routing 退役 owns 的结论)。
- **不预建空 kind**:物化器格子随真资源出现才加(涌现纪律,同 research/product/work 不预铺)。

## 关联
- ★ [`resource-model.md`](resource-model.md)(ADR 0047/0048)—— 本章三类(原子/手特化/peer)的**更根分层**:底座/资源(内容件·服务件)/profile;peer≈底座或服务件、原子=内容件。
- [`team-meta-model.md`](team-meta-model.md)(节点/资源/hand 硬轴/adapter/A2A 名片)· [`platform-projection.md`](platform-projection.md)(投影机制 · self vs ruler 后端)。
- [`workflow.md`](workflow.md)(cc-workflow 当 1.5 公民、不进路由面的上游论证)。
- ADR 0024(能力联邦)· 0036(底座对称 + projector 三段式)· 0038(/team↔/work 切分)· 0039(每项目 squad 中心化)。
- 代码锚点:`team/materialize/compile/plugins.py` · `team/materialize/compile/projector.py:182(self_supplement 派发)` · `team/materialize/install/install-team.sh:141-142` · `brain-mcp/tests/selftest_squad.py:39` · `team/core/labels.yaml(kind 闭集)`。
