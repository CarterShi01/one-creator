---
doc: design
title: "workflow — 声明式确定性卡源(骑 kanban、FK roster、cron 触发、webui 即 UI)"
status: current
summary: "Workflow 是可复用的 Card DAG 模板:声明式 yaml 骑在 Hermes 看板上,角色引用外键约束到 roster,由 cron 或人触发,webui 直接当 UI;它只生成卡,不持第二套运行状态"
canon_ref: workitem-execution
adrs: ["0019", "0031", "0081"]
last_reconciled: "2026-08-04"
---

# workflow(声明式编排层)

> **ADR 0081 当前边界:**Workflow 是 Hermes Task DAG 的可复用模板。一次实例化先创建 WorkItem/root
> Card，再经原生 `decompose_triage_task` 把 `tasks/parents` 落为同一 dependency closure；Workflow
> 不拥有运行状态。旧 v2 state/checkpoint runtime 已退役。
>
> 当前状态。workflow = 一个**极薄的声明式 DAG 层**:把"可重复的多步流程"写成 yaml,实例化成 kanban 卡的依赖图,由 dispatcher 按 role 自动叫起 profile 执行。**它复用 Hermes kanban 当执行底座、复用 webui 看板当 UI——不自带引擎、不自带界面。**
> 决策史:ADR-0019(定义层落地)· ADR-0031(选型:留薄声明层、不上 n8n/外部引擎)。操作细节见 [`../../workflows/SCHEMA.md`](../../workflows/SCHEMA.md)。

## 它在系统里的位置

```
触发(cron / 手动 / event)
   │
   ▼  workflow.py instantiate <yaml> --project-ref project://<slug>
WorkItem manifest + Hermes root Card(业务/Context/整体验收边界)
   │
声明式 DAG(workflows/*.yaml:tasks[{id,role,prompt,parents,gate}])
   │  原生 decompose:节点 → Card、步骤序 → task_links、全图结果 → root
   ▼
kanban 看板(单底座 / 单写者,ADR-0009/0010)
   │  dispatcher 扫板 → 按 role spawn 对应 profile(team)
   ▼
profile 执行 → 完成回写 → parents 满足 → 下游卡 ready
```

- **与 team 正交、单向 FK**:workflow task 的 `role` 字段是**指向 roster 的外键**(`workflow.py:188` 校验 `role ∈ roster`,SCHEMA `role==profile==路由键 必须∈roster`;`workflow.py:41` 把 `team/core/roster.yaml` 当"外键引用 team 域真相源")。**workflow 引用 team,team 不知 workflow**;漂移(role 不在 roster)→ validate 红。概念关系详见 [`team-roster.md`](team-roster.md)。
- **与 cto 动态编排是兄弟卡源**:workflow = **预声明的确定性** DAG;cto = **LLM 动态拆**的 DAG。两者都坐在 team 之上、都喂同一 kanban(卡的多源头见 [`card-sources.md`](card-sources.md))。team 是被编排对象,不是编排者。
- **webui 即其 UI**:实例化出的卡 = webui 看板 DAG(`kanban-graph` 从 `board.edges` 渲染,节点外环叠实时 run/ready/blocked 态)——**workflow 的可视化零新增 UI**。

## workflow vs skill — 本质判据:控制流在 LLM 内还是外(Anthropic 切分)

**权威判据(采 Anthropic《Building Effective Agents》的 workflow-vs-agent 切分)**:

- **skill / agent-loop** = 控制流活在**一个 agent 的 loop 内**:agent 在自己的上下文里自主走完一段程序(skill = 那段可自进化的程序性记忆)。
- **workflow** = 控制流活在 **LLM 之外**:预定义代码路径,跨多个 agent、确定地编排。

→ **workflow 可被 skill 等价替换,仅在退化情形**:DAG 线性、单角色、塞得进一个上下文、无定时、无扇出——这种就**该写成 skill**,别套 workflow 仪式。一旦需要下面任一,skill 表达不了、**必须** workflow:
> 扇出到**上下文隔离的并行 agent** · 跨角色交接 · 确定可复现结构 · 定时触发 · 需要 Hermes 持久追踪跨步执行状态。

**作者纪律(不变量)**:**控制流需不需要在 LLM 外?不需要 → skill;需要 → workflow。** 退化的 DAG 写成 skill。

### workflow 拥有什么、委派什么(四关注点正交)

workflow 不是"全能编排器";它把四件事拆开,只**自有**其中两件薄的:

| 关注点 | 谁拥有 | 说明 |
|---|---|---|
| **结构(DAG)** | 原生 kanban(`task_links`/`parents`) | 已买,不自造 |
| **执行(做每个节点)** | profile + skill | 委派;**学习/进化在这里** |
| **业务/Context 边界** | WorkItem | 一次完整业务改变 + 整体验收 |
| **声明 + 触发** | workflow.py + cron/event adapter | OC 唯一自有的薄 glue |
| **状态 + 可观测** | Hermes Card/Run/event + webui | 已买;Workflow 不复制状态 |

由此两条结论:

- **workflow 没有进化能力,且是刻意的**:yaml 是冻结的人写配方、不自学习——**进化属于节点**(agent+skill;Hermes skill 经 `skill_manage` 从经验自改,见 `interaction-alignment` / Hermes 原生 Skills),**不属于结构**(DAG)。确定可复现是 workflow 的**特性**,不是缺陷。
- **workflow 的独有残值 ≠「只能看进度」**:相对 skill+agent-loop,它独有的是**确定可复现结构 + 跨隔离上下文的扇出 + 人闸 + 定时 + 持久跨步状态**;"看进度"只是"持久状态"这条的下游福利之一。

### 为什么不集成"纯 DAG 管理插件"

"纯 DAG 管理"作为功能**早已从 Hermes kanban 买好**(`task_links`/`parents` = headless、可嵌入、不新增 UI 的 DAG 控制面),且比任何外部 DAG 库/引擎**更整合**:免费 webui 可视化 + dispatcher 自动 spawn profile + 持久态 + 人闸。外部 DAG 库(daglib / Hamilton / Conveyor 等)只给单进程拓扑排序,还得把这些**全桥回 kanban**——更多活、更少整合、多一个底座。**该结论对薄 DAG 库同理(不止平台);理由与 tripwire 见 ADR-0031。**

## 关键不变量 / 边界

- **不自造调度器**:实例化只编译 WorkItem draft/Card briefs，写图统一经反腐层调用 Hermes
   `decompose_triage_task`;技能、追溯列与 sticky gate 只作原生 Card 元数据。
- **root 是唯一收口锚**:Hermes 把 template/dynamic children 作为 root 的依赖；全图完成后 root 才醒给
   coordinator 判断。WorkItem view/cancel 沿 `child_id → parent_id` 读取能流入 root 的闭包。
- **触发 ⊥ workflow**:`trigger:` 只是元数据；cron/event/MCP 都调用同一 `instantiate`，并显式带
   `project_ref`。同 `run_id` 重试复用同一 WorkItem/root graph。
- **role 必 ∈ roster**:FK 漂移即 validate 失败(CI 门);新角色先进 roster 再被 workflow 引用。
- **glue-only 边界**:workflow 不持有执行引擎/状态库/UI(业务边界=WorkItem，执行/状态=Hermes，
   UI=webui)。纯 tool/code/LLM 自动管线若出现，另名 Automation 评估，不恢复 `nodes:` state runner。
- **冻结即特性**:workflow 无自进化——节点(skill/agent)进化、结构(DAG)冻结可复现;详见上节四关注点。

---
*维护:workflow 的触发/绑定/可视化有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;选型变化(若真上外部引擎)→ 新 ADR supersede ADR-0031 并更新本章。*
