---
doc: design
title: "Team — 角色、装备，与「谁来做」怎么和「做什么」保持正交"
status: current
domains: [team]
canon_ref: citizens
owns: [team]
summary: "Team 声明角色与它们的装备，用带优先级的 selector 把资源匹配给角色。它回答谁来做，不拥有任何工作事实，也不知道自己会被装到哪只手上。"
last_reconciled: "2026-08-17"
---

# Team

## 它解决什么问题

一个 agent 能不能做好一件事，取决于给它配了什么——哪些技能说明、哪些工具、哪个模型。
**把这些配置直接写进每个任务里**短期最快，三个月后没人知道某段提示词为什么在那儿。

[Team](../glossary.md#team) 把"谁来做 + 配了什么"抽出来单独声明，与"要做什么"完全分开：
换一批装备不用碰任何工作，换一批工作也不用碰装备。

## 住哪

两份人写的 YAML，慢变：

- `team/core/roster.yaml` — 角色花名册。每个角色有 `summary`（它是干什么的）、`model`、
  `bind`（它专属的资源）。
- `team/core/catalog.yaml` — 全局资源注册表。每条是一个可分发的资源（技能说明、MCP 服务、
  插件），带一组 `labels` 说明它适用于什么范围。

另有 `team/core/hands.yaml`（有哪些[手](../glossary.md#hand)）与 `team/core/labels.yaml`
（标签的闭集）。

**引擎自带的工具面和底座二进制不是资源**，所以不在 catalog 里——它们不可分发，
是运行时本来就有的东西。catalog 只登记"需要被装过去"的东西。

## 事实模型与操作

两个对象、两个操作，都在 `team/manager.py`：

| 操作 | 改什么 | [approval](../glossary.md#approval) |
|---|---|---|
| `role-upsert`（`team/manager.py:157`） | 角色的 labels / model / description / bind | 人确认 |
| `resource-upsert`（`team/manager.py:178`） | 资源的 labels / 描述 / 元数据 | 人确认 |

两个都必须人确认——改一个角色的装备会静默改变它此后所有工作的行为，这正是
"会改变系统对该做什么的判断"的典型。

## 资源怎么匹配到角色：selector

catalog 里每条资源带 `labels`（如 `kind: skill` · `hand: '*'` · `project: '*'`），
角色也带一组标签。匹配由 `team/resolver.py` 的 selector 引擎做：
`parse_selector`（`team/resolver.py:68`）解析表达式，`selector_match`（`:139`）求值。

关键是 `_specificity`（`team/resolver.py:184`）：**匹配到多条时，标签更具体的那条赢**。
所以可以先用 `hand: '*'` 铺一条全局默认，再对某只手单独覆盖，不必把默认复制粘贴 N 份。

## 五个读面

`team://roster`（全表）· `team://roster/{role}`（单个角色）·
`team://resources/{project}/{hand}`（这个项目、这只手实际该装什么）·
`team://surface/{project}` 与 `team://surface/{project}/{scope}`（角色描述与组织树的子树，
供规划用）。

`team://surface/{project}/{scope}`（`team/manager.py:123`）是给规划环节用的：
要拆一件工作，先读这条得到"这个范围里有哪些角色、各自能干什么"，再据此产出方案。

## 边界

Team **不知道**自己会被装到哪只手上，也不知道具体的安装路径、endpoint 或密钥——
这些都在 [`../4-distribution/`](../4-distribution/)。它只声明业务上的角色与装备。

Team 也**不拥有任何工作事实**：没有任务、没有卡片、没有完成态。
它和 [WorkItem](../glossary.md#workitem) 正交——WorkItem 说做什么，Team 说谁来做，
两者在执行时才相遇。

Team 更不是"全系统能力目录"。它只管**业务角色这条线的经验**；
系统侧职责（谁维护某个公民）走 [operator](../glossary.md#operator)，
在 [`../3-control/`](../3-control/)。
