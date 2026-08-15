# team-ops/binding.md — harness 方法论 → OC Team/Execution 绑定层(操作平面字典)

> **这是整个 team-ops 的心脏,也是你唯一长期维护的东西。** 它把开源项目 `team/reference/harness`
> (revfactory,纯 prompt-ware,submodule pin `cceac68`)的团队治理方法论,**接到平台中立的 OC Team 上**——
> 选哪些能用、把 CC 概念重定向到 Role/Brain/Backlog 概念、标哪些 N/A。**底座(harness 的判断力)复用、随上游零成本增强;
> 这层薄绑定是你自建的"操作平面"。**

## 三层架构(读这一段就懂全局)

```
上层 数据  : roster.yaml(角色+description) · team-ops/routing/(混淆矩阵传感器)        ← 原生,你的
中层 操作面 : ★binding.md(本文,字典)+ STEWARDSHIP.md(照着走的纪律)+ checkup.py(机械脊柱)  ← 自建,薄
底层 复用  : team/reference/harness/skills/harness/{SKILL.md, references/*.md}            ← 复用,submodule
```

**升级机制**:`git submodule update --remote team/reference/harness` → harness 的 markdown 变好 → 你下次走
STEWARDSHIP 时自动用上更好的判断,**因为你从不拷贝它,只引用它**。绑定只在 harness **重命名/重构概念**时才需小修。

## 复用类别(每个 harness 件三选一)

| harness 件(`team/reference/harness/skills/harness/references/`) | 类别 | 原因 |
|---|---|---|
| `skill-writing-guide.md` | ★**原样复用**(0 CC 关键词) | 写作原则(pushy description / 渐进披露)运行时无关 → 用来写**角色 description** |
| `skill-testing-guide.md` | ★**原样复用**(0) | 测试/迭代方法论运行时无关 |
| `qa-agent-guide.md` | ★**原样复用**(0) | QA 角色设计运行时无关 |
| `agent-design-patterns.md` | **复用 + 少量重定向**(9) | 6 模式 + 4 轴分离判据通用;CC 的 TeamCreate 提及由下表重定向 |
| `orchestrator-template.md` | **多 N/A**(15) | 多是 CC 的 TeamCreate/SendMessage 编排模板；OC 只借方法，结构经 Brain `team_commit` 落 Backlog |
| `team-examples.md` | **基本 N/A**(23) | CC `.claude/agents` 文件实例 → 与原生无关 |
| `SKILL.md`(7 阶段流程) | **选择性重定向** | Phase 0/1-2/3-0/7 重定向可用;Phase 3/4/5 文件生成 N/A |

## 概念重定向表(harness 说 X = 你这边做 Y)

| harness 概念 | 类别 | OC 这边 = |
|---|---|---|
| agent definition / `.claude/agents/<r>.md` | 重定向 | `roster.yaml` 的一个角色 + 它的 `description`(原生路由面) |
| description / 触发 | 原样 | 角色 `description`同时投影进 profile.yaml 与 Brain `team_surface`；路由以后者为准 |
| skill / `.claude/skills/` | 重定向 | Team capability catalog 中的 skill，再按 Hand 投影 |
| **6 协作模式** | 重定向 | Role 边界 + Brain 规划产生的 Backlog DAG → 详见 [`patterns.md`](patterns.md) |
| **4 轴分离判据** | 原样 | 直接用 `agent-design-patterns.md` 的表(该不该拆成独立角色) |
| Phase 0 现状审计/漂移 | 重定向 | `checkup.py`:roster↔profile↔description 一致 + 覆盖/空描述 |
| Phase 3-0/4-0 去重 | 重定向 | **读描述查重叠 + `routing/` 混淆矩阵确认**(语义,**非 owns**——owns 已退役) |
| Phase 6 触发验证(should/near-miss) | 重定向 | `score_native` 探针 + 混淆矩阵(`checkup.py`) |
| with/without 对照 | 重定向 | 改前/改后各跑一次 `score_native --repeat`,比均值(过噪声) |
| Phase 7 演化反馈表 | 重定向 + ★**改造** | 见下"反馈路由表";**本会话教训:路由混淆→先想合并,后 sharpen(措辞是噪声)** |
| orchestrator(Phase 5)/ TeamCreate / SendMessage / TaskCreate | 重定向 | 规划 Role 读 Brain `team_surface`，确认后经 `team_commit` 创建 WorkItem/Card DAG；`kanban-orchestrator` 只是历史兼容 skill slug |
| CLAUDE.md harness 指针 | 重定向 | `roster.yaml` 是真相源;本 binding 是指针 |
| "一句话生成一支队"(Phase 1-3 生成器) | **N/A** | 你明确不要;24 角色手写,~75 人 super-team 再议 team-architect |

## 反馈路由表(Phase 7 改造版 —— 症状 → 改哪)

| 症状(从 `checkup.py` 看到) | 先改哪(改造后的优先级) |
|---|---|
| 两角色路由**稳定**互混(过噪声) | **先想合并/重切**(4 轴重判);措辞 sharpen 是次选(实测在噪声内) |
| 某执行型 leaf 角色 description 空/太薄 | 补写 description(用 `skill-writing-guide` 原则) |
| 能力缺口(没人接某类任务) | 加角色(走 STEWARDSHIP 的"加角色"纪律,过 4 轴) |
| 协作断(该交接没交接) | 改 `spawn` 或在描述里写明交接(producer 写"产出给谁",reviewer 写"独立审") |
| 声明↔实际漂移(roster vs profile) | `agent-profile/ops/compile.py` 对齐;若反复 → 查 Distribution reconcile |

## 怎么"跑"这套方法论(给 LLM / 你自己的配方)

做团队治理时(加/改/合角色、体检),把这些喂进上下文,按 [`STEWARDSHIP.md`](STEWARDSHIP.md) 走:
1. 复用底座:按上表"原样复用/重定向"挑出相关的 harness reference(如加角色→读 `agent-design-patterns.md` 的 4 轴 + `skill-writing-guide.md`)。
2. 本绑定:用上面两张表把 harness 的术语翻成 OC Role/Brain/Backlog。
3. 原生数据:`roster.yaml` + `checkup.py` 最新报告。
4. 判断步骤由 LLM/你做;机械步骤(编译 release、跑混淆)由 `checkup.py`/Agent Profile compiler 做。

> 维护提醒:这是"**引用而非吞并**"。别把 harness 的内容抄进本文件——抄了就发散、就不再零成本跟上游。本文件只放**映射与取舍**。
