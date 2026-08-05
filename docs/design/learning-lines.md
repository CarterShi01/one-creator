---
doc: design
title: "学习这条线(大白话版):两条入口,一个资源中心"
status: current
canon_ref: learning-loop
last_reconciled: "2026-07-04"
next_arch: team-resource-drafts
---

# 学习这条线 — 怎么用、学到哪、谁管

> 2026-08-06 reconciliation:本文记录的是当前已落地学习线。新架构将 `/learn` 从
> "人工确认后直入资源中心"收敛为"生成 `team_resource_draft`,经 `/next` 或
> `oc-cockpit` 审批后晋级"。见 [`team-resource-drafts.md`](team-resource-drafts.md)。

> 目标:让手(CC/codex)干活中学到的东西,变成能复用的 skill。**就两条入口 + 一个真相源。** 不引入多余概念。

## 一个真相源,一个候选区

- **资源中心** = `team/core/resources.yaml` + `team/core/skills/` —— **你亲手管的唯一真相源**。skill 进了这里,
  install-team 就把它发到相关角色 profile,大家就能用。
- **候选区** = 各角色 profile 里 Hermes 每周自学攒下的 skill(`profiles/<role>/skills/`)。它们先**蹲在这**,
  你看顺眼的才**搬**进资源中心。候选区**不是**真相源,是个预备区。

## 两条入口

### Line A — `/learn`(人工策展,直入资源中心)★ 主线
你主动触发 → 手读**这次整个 session + 项目记忆**,蒸馏出**一条成型 skill** → **停下来给你看 + 问你给谁用** →
你点头 + 填范围 → 写进**资源中心**。

- 命令:`team/core/commands/learn.md`(CC);蒸馏在手侧做,**不烧大脑 token**。
- **蒸馏骑官方 skill-creator**(Anthropic / OpenAI Codex 都有原生的,`anthropics-skills` marketplace 已挂)+
  两家趋同的最佳实践(description=触发器写主动点 · 只补 agent 不知道的 · 祈使句+讲why 不堆 MUST · 渐进披露 ·
  name 小写连字符)——这套焊进 learn.md 的 prompt,**OC 不自维护蒸馏逻辑**(glue-only,价值全在 prompt)。
- 落盘:`brain-mcp/bridge/sourcing/learn-skill.py`(写 `team/core/skills/<name>.md` + `resources.yaml` 一条绑定)。
- 人就是质量门:**没等你确认,绝不写真相源。**

### Line B — hook 提醒 + 一句上报(自动,跑着看)
后台 hook 每 ~20min 在**任何 OC 项目**里提醒一句"刚才有值得记的就 `learn_deposit` 一句话" →
攒一周 → Hermes 一并提炼成 skill,放**角色 profile 候选区**。

- 提醒:`team/materialize/compile/cc/hooks/reflux-deposit.sh`(闸 = 任何 OC 项目都提醒,不只领卡;非 OC 目录静默)。
- 上报:`learn_deposit`(领卡时也顺带挂在 `work_signal` 上)→ 项目记忆 + 每周队列。
- 提炼:`brain-mcp/bridge/sourcing/oc-reflux-reflect.py`(每周 `hermes chat` 把队列炼成候选 skill)。

## 搬运(候选 → 资源中心,人工门)

候选区某条你看好了,搬进资源中心:
```
python3 brain-mcp/bridge/sourcing/promote-learned.py --role dev --skill <name>
```
它复用 `learn-skill.py` 写进资源中心、删掉候选副本。搬进去后跟 Line A 的 skill 一样被 install-team 发下去。
(给你点头用的前端 = 等 team webui 优化完再做;现在 CLI / 飞书回一句话即可。)

## 一张图

```
   资源中心(team/core/resources.yaml + team/core/skills/)= 唯一真相源
        ▲                          ▲
  Line A │ 你确认                    │ 搬运(promote,你点头)
  直接进 ─┘                          │
                                    候选区(角色 profile,Hermes 自学)
                                     ▲
                          Line B:hook 提醒 + 一句上报 → 每周 Hermes 炼
```

**人定的直接进真相源;机器学的先蹲候选区,你点头才进。**

## 记忆边界与档案纪律(2026-07-04 定)★本段 canonical(loop §记忆分层反向指此)

- **deposit 判据(手记忆 ↔ 脑项目记忆的边界,成文)**:凡是**换一只手 / 换一个会话也该知道**的结论
  → `learn_deposit` 上脑(`projects/<slug>/memory.md`);只关于"**这只手自己**怎么干活"的偏好/细节
  → 留手侧原生记忆(CC auto-memory 等),脑不吞。判断在手侧 LLM 就地做,门槛 = 「会改变未来跨任务决策」。
- **raw 不过界**:原始会话谁产谁归档,永不跨界——手 transcript 留手侧原生位置(要回溯就地
  grep/`--resume`);脑的会话由 runlog-export 自归档 `memories/runlogs/`(它是脑的自归档,
  **不是**手→脑通道)。跨界只有三样蒸馏物:**state**(`work_signal` 卡摘要)→ 看板 ·
  **lesson**(deposit 结论)→ 项目记忆 · **skill**(`/learn`·promote)→ 资源中心。
- **注入频率 ⇄ 准入门槛**:一层记忆被注入/读得越频繁,写入门槛越高——MEMORY.md/USER.md 每轮注入
  = 只收人工/curator 精选;项目记忆按需 recall = 一句话高价值结论即可;runlogs 无人主动读 = 无门槛全收。
- **修剪(记而不动)**:`projects/<slug>/memory.md` append-only 无 curator;涨到影响 recall 信噪时
  挂进 checkup/prune 既有机制(ADR 0059 同款"只举手"通道),现在不建。

## 代码在哪(功能净逻辑 ~200 行;机制 canonical = [`learning-loop.md`](learning-loop.md),本表只是速查)

| 件 | 文件 |
|---|---|
| Line A 命令 | `team/core/commands/learn.md` |
| 写资源中心(共用) | `brain-mcp/bridge/sourcing/learn-skill.py` |
| Line B 提醒(闸) | `team/materialize/compile/cc/hooks/reflux-deposit.sh` + `hooks/lib/oc-gate.py` |
| Line B 上报 | `brain-mcp/intent/control/learn_api.py`(`learn_deposit`)· `brain-mcp/bridge/sourcing/reflux.py` |
| Line B 每周炼 | `brain-mcp/bridge/sourcing/oc-reflux-reflect.py`(cron 注册在 `hermes-home/cron/jobs.json`,周日 23:00) |
| 搬运 | `brain-mcp/bridge/sourcing/promote-learned.py` |

> 观测/度量(漏斗账本 · 周报 · 心跳)见 [`learning-loop.md`](learning-loop.md) §观测与度量(ADR 0056)。
