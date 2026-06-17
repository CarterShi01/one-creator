---
doc: design
title: "workflow — 声明式确定性卡源(骑 kanban、FK roster、cron 触发、webui 即 UI)"
adrs: ["0019", "0031"]
last_reconciled: "2026-06-18"
---

# workflow(声明式编排层)

> 当前状态。workflow = 一个**极薄的声明式 DAG 层**:把"可重复的多步流程"写成 yaml,实例化成 kanban 卡的依赖图,由 dispatcher 按 role 自动叫起 profile 执行。**它复用 Hermes kanban 当执行底座、复用 webui 看板当 UI——不自带引擎、不自带界面。**
> 决策史:ADR-0019(定义层落地)· ADR-0031(选型:留薄声明层、不上 n8n/外部引擎)。操作细节见 [`../../workflows/SCHEMA.md`](../../workflows/SCHEMA.md)。

## 它在系统里的位置

```
触发(cron / 手动)
   │
   ▼  workflow.py instantiate <yaml> --board <slug>
声明式 DAG(workflows/*.yaml:tasks[{id,role,prompt,parents,gate}])
   │  节点 → kanban 卡(assignee = roster 角色)、步骤序 = 原生 parents(task_links)
   ▼
kanban 看板(单底座 / 单写者,ADR-0009/0010)
   │  dispatcher 扫板 → 按 role spawn 对应 profile(team)
   ▼
profile 执行 → 完成回写 → parents 满足 → 下游卡 ready
```

- **与 team 正交、单向 FK**:workflow task 的 `role` 字段是**指向 roster 的外键**(`workflow.py:165` 校验 `role ∈ roster`,SCHEMA `role==profile==路由键 必须∈roster`;`workflow.py:41` 把 `team/roster.yaml` 当"外键引用 team 域真相源")。**workflow 引用 team,team 不知 workflow**;漂移(role 不在 roster)→ validate 红。概念关系详见 [`team-roster.md`](team-roster.md)。
- **与 cto 动态编排是兄弟卡源**:workflow = **预声明的确定性** DAG;cto = **LLM 动态拆**的 DAG。两者都坐在 team 之上、都喂同一 kanban(卡的多源头见 [`card-sources.md`](card-sources.md))。team 是被编排对象,不是编排者。
- **webui 即其 UI**:实例化出的卡 = webui 看板 DAG(`kanban-graph` 从 `board.edges` 渲染,节点外环叠实时 run/ready/blocked 态)——**workflow 的可视化零新增 UI**。

## 关键不变量 / 边界

- **不自造调度器**:步骤顺序骑原生 `parents`(`workflow.py:214` instantiate → `create_task(..., assignee=role, parents=...)` :264/:292/:296);`create_task` 只发 `created` 事件不 sticky,故 instantiate 补 blocked→ready 放行(:313)。
- **触发 ⊥ workflow**:`trigger:`(cron)是触发层(`workflow.py:423`),与 profile/卡正交;cron 实例化必须显式 `--board <slug>`(:344),否则污染当前看板。
- **role 必 ∈ roster**:FK 漂移即 validate 失败(CI 门);新角色先进 roster 再被 workflow 引用。
- **glue-only 边界**:workflow 不持有执行引擎/状态库/UI——执行=kanban+dispatcher,状态=task_events,UI=webui。**外部 workflow 引擎(n8n/Temporal/…)不进来当编排器**(理由与 tripwire 见 ADR-0031):n8n 仅可作 headless 边缘 SaaS 集成适配器(webhook→建卡,UI 不 surface);Temporal 类 durable 引擎留作"长跑/有状态/saga 需求"出现时的复查 tripwire。

---
*维护:workflow 的触发/绑定/可视化有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;选型变化(若真上外部引擎)→ 新 ADR supersede ADR-0031 并更新本章。*
