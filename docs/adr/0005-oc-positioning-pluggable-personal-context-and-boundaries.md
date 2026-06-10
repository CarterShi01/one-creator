---
id: "0005"
title: "OC 定位:可插拔个人上下文层 + 三层归属边界;workspace 保留为 OC 自进化工作区(暂休眠)"
status: accepted
date: 2026-06-10
deciders: [founder, architect]
consulted: [dev]
informed: [qa, pm]
tags: [architecture, positioning, memory, boundary, mcp, workspace, self-evolution]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-10 重构会话(OC 定位 + cc/codex↔oc 与记忆的分界线)"
trigger: "项目代码移到 CC 启动目录后,workspace 还有何用?cc/codex↔oc 与记忆的边界在哪?"
supersedes: null
superseded_by: null
depends_on: ["0002", "0004"]
related_to: ["0003"]
kanban: ""
---

# 0005. OC 定位:可插拔个人上下文层 + 三层归属边界;workspace 保留为 OC 自进化工作区(暂休眠)

> **Y-statement**:在中心移到 CC、项目代码住在 CC 启动的任意目录(ADR 0004)的背景下,面对
> "workspace 还有何用、cc/codex↔oc 与记忆的边界在哪"的问题,我们决定**把 OC 定位成"可插拔的
> 个人上下文层"**——经 MCP 插在 CC/Codex 等任意工具上、持续吸收多源经验、维护你跨工具跨项目跨机器
> 的整个上下文;并定**三层归属边界(跟会话走→工具 / 跟代码走→repo / 跟你走→OC)**;`oc-hands-workspace`
> **不再装项目代码**,而**保留为 OC 自己 LLM 做"自我进化"材料工作的工作区,当前分项目粒度休眠,未来再定**。
> 放弃"workspace 当项目代码家"与"删掉 workspace";以达成**工具可换、记忆不锁、个人积累跟着你走**,
> 接受**workspace 的具体自进化用法暂未定型**。

## Context and Problem Statement

ADR 0002 把中心移到 CC、Hermes 降为 MCP 大脑;0004 把项目代码归到 CC 启动目录、用 roots/slug 做项目 scope。
随之要回答两个根问题:

1. **`oc-hands-workspace` 还有何用?** 它原是"手的材料工作区(项目 repo 住其下)"。代码移出后它空了。
2. **cc/codex ↔ oc 的边界、记忆的边界在哪?** 这决定 OC 到底是什么。

**创始人对 OC 的定位(本 ADR 的北极星,原话)**:
> "OC 是可插拔的个人经验和积累的总和,可以以 MCP 的方式插拔在 CC、Codex 等不同工具上,不断吸收我来自
> 不同源头的经验,积累我个人的数据和经验,并且维护我个人的整个上下文。"

**关键补充(创始人)**:OC 自己那只 LL(Hermes/LKEAP)有**持续自我进化**的部分(蒸馏、记忆固化、实验、
数据准备等),这类**OC 自己的材料工作**可能仍需要在 workspace 下按项目建目录——故 workspace **保留**。

## Decision Drivers

- **工具可换、记忆不锁**:换 CC→Codex 不该丢上下文;OC 是跟着你走的资产。
- **多源吸收**:repo、CC 会话、Codex、runlog、notebook 等多源经验要汇进一处可查的个人上下文。
- **边界清晰**:谁拥有什么必须无歧义,否则记忆串、权威重复。
- **给 OC 自进化留物理空间**:OC 的脑侧材料工作(非 CC 的项目执行)需要一块自己的工作区。

## 三层归属边界(决策核心,判据 = "跟着谁走")

| 层 | 谁拥有 | 住哪 | 跟着谁走 | 例子 |
|---|---|---|---|---|
| 执行 / 工作副本 | **工具(CC/Codex)** | CC 启动的任意目录 | **当下会话**(易逝、可换工具) | 当前编辑、签出的 working copy、会话上下文窗口 |
| 项目自包含记录 | **repo** | 项目 git 仓库内 | **代码** | ADR(ADR-as-code)、AGENTS.md、架构 —— clone 即带 |
| **个人累积上下文** | **OC(可插拔 MCP 大脑)** | hermes-home,经 brain-mcp 暴露 | **你**(跨工具/项目/机器) | 全局 USER/MEMORY、每项目记忆 namespace、notebook、看板、项目 registry |

- **cc/codex ↔ oc**:工具负责执行 + working copy + 易逝会话(可替换);OC 经 MCP 把持久个人上下文喂给当下这只工具。**换工具 = 拔插到下一只,OC 不变、继续积累。**
- **记忆边界**:**跟代码走的进 repo(ADR/AGENTS.md);跟你走的进 OC(全局层 + 每项目记忆 namespace + notebook + 看板);跟会话走的留在工具。** ADR 仍是 repo 权威;OC **吸收/索引**它作上下文,**不取代、不另起平行 ADR 仓**。

## Considered Options(workspace 的去留)

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A·保留,作 OC 自进化工作区,当前休眠(选中)** | 给 OC 脑侧材料工作留空间;不急着定死用法 | 暂时空置 | 长期不用则沦为僵尸目录(到期复审) |
| B·删掉 workspace | 最干净 | OC 自进化无落脚处,日后再造 | 砍早了 |
| C·继续当项目代码家 | 不动 | 与 ADR 0004(代码住 CC 目录)冲突、串概念 | 直接否决 |

## Decision Outcome

**选 A**。
- **OC = 可插拔的个人上下文层**:经 brain-mcp(MCP)插在任意工具上(ADR 0002/0003),按项目自动 scope(ADR 0004),吸收多源经验、维护你的整个上下文。承重墙 = hermes-home 的 plain-md + git(工具无关、跟你走)。
- **OC 每项目的持久化 = slug 索引的脑侧状态**(看板 + 记忆 namespace + registry),住 hermes-home、经 brain-mcp 按项目暴露 —— **不需要 workspace 目录来装**。
- **`oc-hands-workspace` 保留,但语义切换**:**不再装用户项目代码**(那是 CC 的,任意目录);**保留为 OC 自己 LLM 做自我进化材料工作的工作区**(蒸馏/记忆固化/实验/数据准备等,Hermes 在 ① 上跑)。**当前分项目粒度休眠(dormant/disabled)**,具体用法**未来再定**。

## Consequences

- **好**:工具可换不丢上下文;记忆边界清晰、无权威重复;OC 自进化有物理落脚;workspace 不与"代码住 CC 目录"打架。
- **坏 / 代价**:workspace 暂时空置(休眠);OC"维护整个上下文"的记忆层这一刀还没接(slice 2);自进化的具体材料工作流未定型。
- **后续动作**:
  - **slice 2(memory 工具)**:`memory_*` 经 brain-mcp 读写**全局层 + 每项目 namespace**(按 ADR 0004 项目 scope),把 notebook 学习闭环接入多源吸收 —— 这是把"OC 维护你整个上下文"做实的第一刀。
  - **workspace 复审触发点**:当 OC 的自进化材料工作(首个蒸馏/实验/数据准备流程)真要落地时,回来定它在 workspace 下的目录结构与生命周期;在此之前保持休眠。
  - registry 里记 slug ↔ repo 路径,让 OC 跨机/跨工具知道某项目代码在哪。

## Links

- 依赖 ADR:0002(中心移到 CC)、0004(项目为核心 scope);相关 0003(暴露与鉴权)
- 实现:`brain-mcp/`(MCP 大脑)、`hermes-home/`(plain-md + git 承重墙)、`notebook/`(学习闭环)
- 原则:`CLAUDE.md`(联邦记忆、glue-only)、`docs/notebook-learning-loop.md`(摄入→蒸馏→写回)
- Kanban:（本决策在重构会话直接拍板,无对应卡)
