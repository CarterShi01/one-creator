---
doc: design
title: "学习这条线(大白话版):统一入口,多落点,一个能力资源中心"
status: current
canon_ref: learning-loop
last_reconciled: "2026-08-11"
---

# 学习这条线 — 怎么用、学到哪、谁管

> 2026-08-06 reconciliation:本文记录的是当前已落地学习线。新架构将 `/learn` 从
> "人工确认后直入资源中心"收敛为"生成 `team_resource_draft`,经 `/next` 或
> `oc-cockpit` 审批后晋级"。见 [`docs/briefs/team-resource-drafts-draft-design.md`](../briefs/team-resource-drafts-draft-design.md)。

> 目标:让手(CC/codex)干活中学到的东西,按形态落到该去的地方。skill 只是其中一种结果,
> 不是 `/learn` 的同义词。

## 一个入口,五类落点

- **项目记忆** = Storage `project.memory`:短、精选、未来同项目会用到的结论。
- **项目资料** = Storage `project.docs` / `project.notes` / `project.resources`:项目学习整理、复盘、资料包、项目内 runbook。
- **共享 resource** = Storage `resource.common`:跨项目工具/API/会议/第三方资料。它不是 team 资源。
- **team 能力资源中心** = `team/core/catalog.yaml` + `team/core/skills/`:可执行方法论、角色、MCP、hook、命令等。
- **OC 全局 memory** = Storage `memory.global`:极少数跨项目硬约定与精选指针;手侧默认不直写。Hermes 原生 `MEMORY.md/USER.md` 属 Provider 私有记忆,不与此持续同步。

判据一句话:**memory 是索引,resource/docs 是知识正文,skill 是可执行方法。**

## 两条入口

### Line A — `/learn`(人工策展,统一分流)★ 主线
你主动触发 → 手读**这次整个 session + 项目记忆**,先判断该落到哪一层:

- `project-memory`:一句高价值项目结论 → `learn_deposit(destination=project-memory)`。
- `project-doc` / `project-note` / `project-resource`:项目长文、复盘、资料 → `learn_deposit` 写项目之家。
- `resource`:跨项目工具/领域/会议/第三方资料 → `learn_deposit(destination=resource, domain=...)`。
- `team-skill` / `team-resource`:可执行方法或能力装配 → 生成 `team_resource_draft`,经 `/next` 或 cockpit 审批。
- `global-memory`:只给极少数跨项目硬约定/用户偏好;默认先建议,不让手把项目经验写进 `USER.md`。

- 命令：`distribution/entrypoints/specs/learn.md`；蒸馏在手侧做，**不烧大脑 token**。
- **蒸馏骑官方 skill-creator**(Anthropic / OpenAI Codex 都有原生的,`anthropics-skills` marketplace 已挂)+
  两家趋同的最佳实践(description=触发器写主动点 · 只补 agent 不知道的 · 祈使句+讲why 不堆 MUST · 渐进披露 ·
  name 小写连字符)——这套焊进 learn.md 的 prompt,**OC 不自维护蒸馏逻辑**(glue-only,价值全在 prompt)。
- team 能力落盘仍经 draft/apply:`team_draft_create` → 审批 → `learn-skill.py` / `team_upsert`。
- memory/resource/project-doc 可在你明确同意后由 `learn_deposit(destination=...)` 经 Storage Catalog 写入核心机中心数据。
- 人就是质量门:**没等你确认,不写高影响真相源。**

### Line B — 显式一句上报 + 平台原生 memory(低摩擦兜底)
不再装 OC 自定义提醒 hook。Claude Code 自己已有 auto memory:它会基于你的修正、偏好、调试发现写
per-repo 本地记忆;这类"只对这只手/这台机有用"的东西留在平台原生 memory。

OC 只保留跨手/跨机的**显式落点**:

- 上报:`learn_deposit` 默认 → 项目记忆 + 每周队列。只有你/手明确调用时才写。
- 显式非 memory destination → 只写 project-doc/resource 等资料层,不进每周 skill reflect。
- 提炼:`brain-mcp/offline/sourcing/oc-reflux-reflect.py` 每周只把 pending 里真正 procedural 的经验炼成
  `team_resource_draft(source=reflux_reflect)`,旧候选台账仅兼容过渡。

## 搬运(候选 → 资源中心,人工门)

候选区某条你看好了,搬进资源中心:
```
python3 brain-mcp/offline/sourcing/promote-learned.py --role dev --skill <name>
```
它复用 `learn-skill.py` 写进资源中心、删掉候选副本。进入 Team truth 后随下一次 Agent Profile 与
Distribution release 发到目标 Hand。
(给你点头用的前端 = 等 team webui 优化完再做;现在 CLI / 飞书回一句话即可。)

## 一张图

```
   资源中心(team/core/catalog.yaml + team/core/skills/)= 唯一真相源
        ▲                          ▲
  Line A │ 你确认                    │ 搬运(promote,你点头)
  直接进 ─┘                          │
	                                    候选区(角色 profile/Hermes 自学 → team draft)
	                                     ▲
	                          Line B:显式 learn_deposit → 每周 Hermes 炼
```

**人定的直接进真相源;机器学的先蹲候选区,你点头才进。**

## 记忆边界与档案纪律(2026-07-04 定)★本段 canonical(loop §记忆分层反向指此)

- **deposit 判据(手记忆 ↔ 脑项目记忆的边界,成文)**:凡是**换一只手 / 换一个会话也该知道**的结论
  → `learn_deposit` 上脑(Storage `project.memory`);只关于"**这只手自己**怎么干活"的偏好/细节
  → 留手侧原生记忆(CC auto-memory 等),脑不吞。判断在手侧 LLM 就地做,门槛 = 「会改变未来跨任务决策」。
- **raw 不过界**:原始会话谁产谁归档,永不跨界——手 transcript 留手侧原生位置(要回溯就地
  grep/`--resume`);Hermes Provider 的会话由 runlog-export 自归档到 `provider.hermes.home` 内(它是 Provider 的自归档,
  **不是**手→脑通道)。跨界只有三样蒸馏物:**state**(`work_signal` 卡摘要)→ 看板 ·
  **lesson**(deposit 结论)→ 项目记忆 · **skill**(`/learn`·promote)→ 资源中心。
- **注入频率 ⇄ 准入门槛**:一层记忆被注入/读得越频繁,写入门槛越高——MEMORY.md/USER.md 每轮注入
  = 只收人工/curator 精选;项目记忆按需 recall = 一句话高价值结论即可;runlogs 无人主动读 = 无门槛全收。
- **修剪(记而不动)**:Storage `project.memory` append-only 无 curator;涨到影响 recall 信噪时
  挂进 checkup/prune 既有机制(ADR 0059 同款"只举手"通道),现在不建。

## 代码在哪(功能净逻辑 ~200 行;机制 canonical = [`learning-loop.md`](learning-loop.md),本表只是速查)

| 件 | 文件 |
|---|---|
| Line A 命令 | `distribution/entrypoints/specs/learn.md` |
| 写资源中心(共用) | `brain-mcp/offline/sourcing/learn-skill.py` |
| Line B 上报 | `brain-mcp/app/learn_api.py`(`learn_deposit`)· `brain-mcp/domains/memory/reflux.py` |
| Line B 每周炼 | `brain-mcp/offline/sourcing/oc-reflux-reflect.py`(cron 注册在 Storage `provider.hermes.home` 的 `cron/jobs.json`,产出 team draft) |
| 搬运 | `brain-mcp/offline/sourcing/promote-learned.py` |

> 观测/度量(漏斗账本 · 周报 · 心跳)见 [`learning-loop.md`](learning-loop.md) §观测与度量(ADR 0056)。
