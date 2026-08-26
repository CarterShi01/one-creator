---
id: "0035"
title: "team 交互三面理顺 + advisor 退役(/team 顶层=咨询;拆卡=/team cto)"
status: accepted
date: 2026-06-20
deciders: [founder, architect]
tags: [team, interaction-planes, advisor-retire, reinvented-wheel, fork-risk, glue-only, consultation, orchestrator]
decision: "把杂糅的 advise/consult/cto/orchestrator/discuss/equip 理顺成三个正交面:面A 编排/路由(真相源=roster A2A 描述;工具=team_surface+team_commit;能力=kanban-orchestrator;入口=进 orchestrator profile)、面B 咨询/装备(座舱 Opus 读 team_surface 实时 roster;入口=/team <目标> 咨询 + /team equip 装备)、面C 议事(oc-discuss council,chair=chief-consultant,入口=/team discuss)。/team 命令语义收窄:顶层 `/team <目标>` = 纯咨询(关于团队一切,不拆不落卡),拆卡是进 `/team cto`(或任何有 kanban-orchestrator 能力的 profile)后才特化出的动作。退役 advisor.py 的 build/advise/list/show + _inject_soul + capability-map 产物 + 周 cron + chief-consultant SOUL 注入块;advisor.py 仅保留 equip 引擎(→ team/scripts/equip.py);chief-consultant 改读实时 roster、兼任议事 chair。"
why: "advise/cto/orchestrator/discuss/equip 这些词散落在命令、脚本、角色、SOUL 注入里,既看不清谁是底层封装谁是用户级触发,又踩了 oc-vs-hermes-audit 钉的两条:(2) advisor.advise + 静态能力图谱重造原生 kanban_decompose 的发现/推荐面(reinvented-wheel),(4) advisor._inject_soul 把生成索引写进 LIVE SOUL.md(fork-risk,绕过 as-code 单向纪律)。critic 曾提醒'别直接删 advise——原生无 dry-run CLI',但 team_surface 已暴露原生 decompose 的 system_prompt + 实时 roster = 正是那个只读 dry-run shim,座舱 Opus 套它读即同源推荐,删 advise 不丢能力。顶层 /team 默认拆卡也不对:默认就该是安全的纯咨询,真写共享 board 的拆卡动作应显式进 orchestrator(cto)才出现——能不能拆卡由'进的是哪个 profile + 有没有 kanban-orchestrator 能力'决定,和 v2 的能力决定行为一脉相承(ADR 0034)。"
design_refs: ["collaboration", "capabilities"]
superseded_by: null
depends_on: ["0034"]
related_to: ["0009", "0011", "0024", "0025", "0032"]
---

# 0035. team 交互三面理顺 + advisor 退役

> **一句话(Y-statement)**:在"advise/consult/cto/orchestrator/discuss/equip 杂糅、且 advisor 重造原生发现面又写活 SOUL"的 context 下,面对"底层封装 vs 用户级触发分不清、踩 audit 的 reinvented-wheel + fork-risk"的题,我们决定**把交互理顺成三正交面 + 把 /team 顶层收窄成纯咨询(拆卡特化进 `/team cto`)+ 退役 advisor 的图谱/推荐/SOUL 注入(只留 equip)**,放弃"顶层默认拆卡 / 静态能力图谱 + 周 cron + 注入 live SOUL"的旧形态,以达成**默认安全(纯咨询)· 同源不漂移 · as-code 单向纪律 · glue-only**,接受**一次跨命令/脚本/角色/e2e/docs 的收口成本**。

## 三个正交面(理顺结果)

| 面 | 是什么 | 真相源 / 底层 | 用户级入口 |
|---|---|---|---|
| **A 编排 / 路由** | 把目标拆成卡、派给角色、落共享 board | 实时 roster 的 A2A 描述 + 原生 `kanban_decompose` 的 `system_prompt`(`team_surface`);落卡 `team_commit`(大脑单写者,ADR 0009) | **进 `/team cto`**(或任何有 `kanban-orchestrator` 能力的 profile)→ 拆解草案 → 显式点头 → 落卡 |
| **B 咨询 / 装备** | 答关于团队的一切 + 给手按需配能力 | 座舱 Opus 读 `team_surface` / `team_roster` 的实时 roster;装备候选 = `roster_resolver.project_resources` | `/team <目标/问题>`(纯咨询)· `/team equip <任务>`(装备,引擎 `equip.py`) |
| **C 议事** | 让若干角色就开放问题辩论、收敛 memo | `oc-discuss.py` council(ADR 0032),chair=chief-consultant | `/team discuss <议题>` |

三面**正交**:A 写看板、B 不写 board(只答/只装本地手)、C 不必产出可执行卡。有歧义就问创始人。

## `/team` 命令语义收窄(关键)

- **顶层 `/team <目标>` = 纯咨询**(面 B):读实时 roster 答"谁来干 / 结构 / 可行性 / 缺不缺能力",**绝不写 board、绝不落卡**。这是默认面、安全面。
- **拆卡 = 进 `/team cto`**(面 A):拆卡是 orchestrator profile 里才特化出来的动作——**能不能拆由"进的是哪个 profile + 有没有 `kanban-orchestrator` 能力"决定**(和 ADR 0034 "能力决定行为"一致)。其他有派卡能力的 profile 同理,统一走 `/team <profile>`。
- 旧形态(顶层就套 system_prompt 做 dry-run 拆解 + 另设 `/team <role>` 进 profile)把拆解动作散在两处;现收敛:顶层只咨询,拆解只在 orchestrator profile 内。

## 退役清单(advisor 子系统)

删:`team/scripts/advisor.py` 的 `build/advise/list/show` + `_inject_soul`、`team/.gen/{capability-map.json,CAPABILITY-MAP.md}`、`team/scripts/register-capability-cron.sh`(周 cron)、`team/roles/chief-consultant.md` 的 `CAPABILITY-INDEX` 注入块。

留:`team/scripts/equip.py`(= 原 advisor 的 equip 引擎,瘦身独立)、`team/capability-descriptions.yaml`(降级为 equip 的 skill 描述源)。

改:`chief-consultant` 角色 → 读**实时 roster** 做只读咨询 + 兼任**议事 chair**(不再依赖静态注入图谱)。

> **为什么删 advise 不丢能力**:audit critic 担心"原生 `kanban_decompose` 无 dry-run CLI,不能一行换"。但 `team_surface` 已把原生 decompose 的 `system_prompt` + 实时 roster 作为**只读面**暴露——座舱 Opus 套它读 = 就是那个只读 dry-run shim,且与 Hermes 真落卡**同一份 prompt**(定义即一致,改 roster 描述两边同时变)。所以同源推荐已在,平行 recommender(advise)纯属重造。

## 影响 / 关系

- **解决 `oc-vs-hermes-audit.md` 严重度 2 的 #2/#3/#4**(reinvented-wheel + fork-risk),见该文件 ✅ 标注。
- **ADR 0025(agent-ops profile)部分调整**:其"搜内部 = advisor advise/list/show"一站改为"座舱 Opus 读实时 roster / chief-consultant 只读咨询";agent-ops profile 本身、team-ops 全生命链路其余站不变。0025 不被 supersede,仅此一站随本 ADR 更新。
- **不碰**:`team_surface`/`team_commit`/`team_roster` 的 brain-mcp 契约(ADR 0034 Phase 3)、`capability_projector`(equip 的真装步骤)、ADR 0032 议事路由(本 ADR 只把 chief-consultant 定为默认 chair 写清)。
