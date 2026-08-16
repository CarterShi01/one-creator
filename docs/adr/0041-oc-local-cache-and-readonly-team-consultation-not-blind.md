---
id: "0041"
title: ".oc/ = 项目本地 OC 缓存(锚 + team/squad 视图)+ 只读团队咨询不受失明约束"
status: accepted
date: 2026-06-22
deciders: [founder, architect]
tags: [onboarding, cache, blindness, team-consultation, oc-dir, slug-anchor, single-source-of-truth]
decision: "两条统一落地:① **`.oc/` 重定义为项目的本地 OC 缓存**(不止 slug 锚):放 `.oc/project`(锚)+ `.oc/team.json`(roster + 本项目资源候选,从脑物化)+ `.oc/squad.json`(本项目 squad,迁自 `~/.claude/.oc-squad/<slug>.json`),全部**可弃、从脑重生成、gitignored、永不权威**;真相仍在脑(team-as-code roster/core/resources.yaml + projects/<slug>/squad.yaml)。consultation 面(`/team`)读本地缓存,不每次打 MCP。② **只读团队查询(team_surface/team_roster/team_resources)从 cockpit-only 放开成任何手可读**:失明(ADR 0011)护的是【执行路径】(worker 干卡时:窄能力/一卡一作用域/board 钉死看不到别的卡/不能写),**不是**禁止读团队真相;读 roster/资源候选是刻意的只读咨询,不在执行路径上,故不违反失明。写/编排(team_commit/team_discuss)仍 cockpit-only。"
why: "起因:项目手(idea-factory repo 无 team/)问'该装什么 skill/mcp'时,资源候选查询是唯一没走 brain 的本地脚本(equip.py 读本地 team/)→ 拿不到候选,咨询面没法咨询(ADR 0040 续已加 team_resources brain 意图补这条)。创始人进一步指出两点:(a) 我把 team_resources 说成'cockpit-only 因为失明'是**类别错误** —— 失明是干活时的收窄,只读团队咨询不可能违反它;(b) 与其每次打 MCP 拉远程,不如把团队唯一真相源**缓存到本地**,放 `.oc/` 最合适(项目的 OC 上下文 co-located 在一处)。两点本是一回事:读是自由的 → 缓存到本地天经地义。统一后:`.oc/` 成为项目所有 per-project OC 状态的本地缓存(锚 + team + squad 一处可查可清),不再散在 `.oc/`(锚)+ `~/.claude/.oc-squad/`(squad)两地;只读咨询读缓存、快/离线/任何手;写仍单写者经脑(ADR 0009)。"
design_refs: ["control-plane", "repos-and-homes"]
superseded_by: null
depends_on: ["0039", "0040", "0011", "0038"]
related_to: ["0034", "0009", "0016"]
---

# 0041. `.oc/` = 项目本地 OC 缓存 + 只读团队咨询不受失明约束

> **一句话(Y-statement)**:在"项目手查不到团队资源候选(唯一没走脑的本地脚本)、且我误用'失明'去 gate 只读团队咨询"的 context 下,面对"咨询面需要团队唯一真相源、但每次打 MCP 拉远程又慢、且失明被错当成禁读团队"的题,我们决定**把 `.oc/` 从'只放 slug 锚'重定义为'项目的本地 OC 缓存'(锚 + team 视图 + squad,从脑物化、可弃),consultation 读缓存;并把只读团队查询(surface/roster/resources)放开成任何手可读**,放弃"团队真相每次远程拉 / 用失明 gate 只读咨询 / per-project 缓存散两地",以达成**咨询快·离线·任何手 · 失明回归本义(只护执行路径)· per-project OC 状态一处管**,接受**改 ADR 0039 的 `.oc/` 物化位置 + 缓存刷新/陈旧需触发管理**的成本。

## 为什么 / 取舍

**失明(ADR 0011)的本义**:护的是**执行路径**——worker 干一张卡时 ① 窄能力 ② 一卡一作用域 ③ board 钉死(看不到别的卡)④ 不能写/commit。它防的是"一个手吞掉不属于它的活 / 写控制面"。**读团队真相(roster/资源候选)不在执行路径上**,是刻意的只读咨询 → 不可能违反失明。ADR 0011 提的"worker 不该 ambient 看到全 roster"是说**执行手的环境能力**别过界(顺手吞活),不是禁止任何人查团队。故:

| | 只读团队咨询(surface/roster/resources) | 写/编排(commit/discuss) |
|---|---|---|
| 性质 | 读团队真相 | 写 board / 召集议事 |
| 失明约束 | **无**(任何手可读) | cockpit-only(单写者,ADR 0009) |

**`.oc/` 重定义**:从"只放 slug 锚"(ADR 0039)扩成**项目本地 OC 缓存**:`.oc/project`(锚)+ `.oc/team.json`(roster + 本项目资源候选)+ `.oc/squad.json`(squad,迁自 `~/.claude/.oc-squad/`)。**全可弃、从脑重生成、gitignored、永不权威**——不违反 ADR 0039 的"不放需 travel 的 truth"(缓存不 travel、不权威)。好处:per-project OC 状态 co-located 一处(好查、好清、符合"项目的 OC 上下文"心智)。

**缓存而非每次拉**:沿用 squad 已验证的范式(脑 truth → SessionStart 物化 → 本地缓存 → 读缓存)。team_surface/team_resources 退化成"刷新缓存时调";日常咨询读 `.oc/team.json`。

## 后果
- **好**:咨询快(本地读)/ 离线可用 / 任何手可读团队真相 / per-project OC 状态一处管 / 失明回归本义(只护执行,不误伤只读咨询)。
- **代价**:① 改 ADR 0039 的 `.oc/` 物化位置(squad 缓存从 `~/.claude/.oc-squad/` 迁入 `.oc/`,门读路径改,带 backward-compat 兜底)② 缓存陈旧需刷新触发(SessionStart / install-team / oc-init,同 squad)③ 远程手(Codex)的 `.oc/` 缓存需 ship 或经 MCP 自刷(同 squad/agents 的跨机物化,留作 adapter 事)。
- **改的设计章节(design_refs)**:`per-project-home`(.oc/ 缓存 + team 视图物化)· `control-plane`(失明边界:只护执行,只读团队咨询放开)。

> 注:决策档案,非现状参考。现状看 `docs/design/5-storage/repos-and-homes.md` / `control-plane.md`。
