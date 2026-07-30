---
doc: design
title: "控制面 — Brain MCP 业务入口 + Hermes Task 单写者 + Context/Command/Event"
status: current
adrs: ["0011", "0008", "0009", "0020", "0034", "0041", "0077", "0079", "0081"]
last_reconciled: "2026-07-30"
---

# 控制面

> **ADR 0081 迁移边界:**Brain MCP 不再持有本地 Task Store/Task runtime；它保留身份、能力面、
> WorkItem 业务操作、Context/Command/Event、Hermes 薄适配与投影。本地 Task/DAG/Run 单写者是
> Hermes Kanban。下文 Task runtime/A2A capability/backend binding 是 W6 待删除现状，不得扩建。
>
> **目标边界(P0 已冻结,代码待实施):Brain MCP 是中央控制内核,但不是中央智能。**
> 它统一 identity/policy/Task/Context/Command/Event;Hermes、CC、Codex 都是平级 client/Agent。
> “唯一写者”只在具体 authority 内成立:Task Store 由 Task runtime 写,Hermes board 结构由 Hermes
> adapter 单写。现行代码仍只有后者,故下文“现行”段继续如实描述生产。
>
> **ADR 0034 演进中**:"部分可见"从按实例绑 `OC_MCP_PERSONA` env-var,改为按连接 `(principal, role)` 解析能力清单(`brain-mcp/gate/surface.py`,fail-closed)——能力 scope=role / 强制=hand / 审计=principal 三分。失明不变式(ADR 0011)保留,**边界按 ADR 0041 收正**:失明只护**执行路径**(干卡的窄能力 / 一卡一作用域 / 不能写),worker manifest 缺 **team 写/编排(commit/discuss)+ 写原语**;**只读团队咨询(team_surface/roster/resources)在手面**(读团队真相不在执行路径,不违反失明 —— HAND_SURFACE = 9 执行 + 3 只读团队咨询 = 12)。server.py 接线 + role-in-URL 寻址属部署步骤;模型见 [`team-meta-model.md`](team-meta-model.md) §6。
> 历史上的自造推理层(think_tools)+ HITL 治理层**已整体移除**,本章只述现行形态。
> 决策史:ADR 0011(手失明/persona)、0008(单写者 OUTBOX)、0009(控制结构单写者)、0020(交互/控制面拆,superseded)。

## 1. 冻结后的控制面分层

| 层 | 拥有什么 | 不拥有什么 |
|---|---|---|
| Brain MCP | 身份、能力面、Task/Context/Command/Event API、adapter 调用、投影 | 规划智能、领域正文 |
| Task runtime | A2A Task 生命周期、幂等、终态不变、backend bindings | Agent 能力声明、Infra provider 配置 |
| Team | AgentCard/能力/执行器声明 | Task 状态 |
| Infra | backend/surface provider 与健康容量 | Task spec/state |
| Hermes coordinator | 被显式选择时拆解、路由、重规划 | 全局永久主权 |

### 1.1 Task 权限不是 cockpit/worker 二分

Task capability 分 `create-self / delegate / orchestrate`;worker 可获 create-self,但不能因此获得
`team_commit` 或整板写权。Brain surface 必须按 effective principal+Agent 强制这些能力。

### 1.2 Cockpit Bot 是独立能力面

Panel 不连接 Founder 全控制面。`cockpit-bot` surface 只注册可供 Function Orchestrator 使用的高层读写工具；
模型每轮仍只能看到其中与 principal、当前页面/对象和语义相关的 3–8 个 Function。浏览器不持 MCP 凭据，
Brain 继续做最终 validator/authority，Panel 只做上下文编译与路由(ADR 0079)。

## 2. 现行 Hermes backend 三件(brain-mcp)

| 件 | 干什么 |
|---|---|
| **`brain-mcp/gate/persona.py`** | MCP 工具面的闸:`HAND_SURFACE`(手能用)vs `COCKPIT_ONLY`(只座舱),靠 `OC_MCP_PERSONA` env 切。**手失明的执行机制**(ADR 0011)。`team_commit` ∈ COCKPIT_ONLY |
| **`brain-mcp/native/kanban/plan_tools.py` · `stage_plan`** | **Hermes board 内唯一写结构处**:把(你+Opus 拆好的)subtasks 经原生 `decompose_triage_task` 落成卡 graph;复用原生 valid-set 校验 assignee(见 [`card-sources.md`](card-sources.md))。留 engine-① 软警告(非阻断) |
| **`intent/control/dispatch.py` · `team_commit` / `consult`(`native/team/team_tools.py`)** | `team_commit` = 单写者落卡工具(cockpit-only,内部仍调 `stage_plan`);`consult` = 只读决策信息(roster 相关度 + 缺口,不落卡) |

## 3. 两实例部署(保持,不是新 Task service)

| 实例 | 端口 | 谁连 | 面 |
|---|---|---|---|
| `brain-mcp-orchestrator` | `:8932` | **founder 自己的 CC**(座舱) | 胖面:能 `team_commit` / 整板视野 / cancel |
| `brain-mcp` | `:8930` | 打工手 / 远程手 | 瘦面:`consult` + 接单干活,**不能 commit、看不到整板**(ADR 0011 失明) |

`docker-compose.yml` 两个 brain-mcp 服务块(`:8930`/`:8932`);日常入口 `team/materialize/compile/cc/oc-cc.sh founder|worker`。

## 4. 当前 + 目标不变量
1. **authority 各有单写者**:Task Store 与 Hermes board 不双写同一状态;Hermes adapter 经 `team_commit` 写 board。
2. **三层成本**:规划①(LKEAP 便宜)/ 执行②(交互式 CC flat)/ **永不 ③**(headless `claude -p`,封号红线,`cc.sh lock`)。
3. **run-id / 在飞不可变 / board 真相源**(ADR 0009/0010)。
4. **手失明**:打工手 :8930 不能编排、不能 commit(ADR 0011)。
5. **手完成经 OUTBOX**:signal → `task_events`,不直接改卡(ADR 0008)。
6. **中央协议不做规划**:Brain MCP 只校验、持久化、路由 adapter;coordinator Agent 才拆解。
7. **Task 终态不可回生**:重试/改向创建新 Task,不复活旧 Task。

## 已移除(历史,别当现行)
- **`think_tools`(整模块)+ `plan_request`**:②的拆解改借 CC 的 Opus(见 [`card-sources.md`](card-sources.md))。系统只剩原生一个拆解器。
- **全部 HITL 治理拦截**:`governance_check` / `HARD_GATES` / `hitl_gate` / `plan_tools` 的 sticky-block overlay / dispatcher "prepare-only" 硬门 / SOUL 7 门注入。
  - **2026-07-28 收尾:注入文本层也一并删完**(CC `gate-discipline` hook、Codex AGENTS 铁律②、各角色 SOUL 条款、`gate` 事件通道)。
    至此**系统里不再有任何风险审批门**;历史设计归档在 [`../research/hitl-governance.md`](../research/hitl-governance.md)。
  - **现状无落卡/dispatch 级业务门**。真闸 = **执行时人在 CC + CC 原生 permission**(对所有卡源头天然统一,因为 4 源头的卡最后都走人驱动 bridge)。
  - **触发再加**:引入自治①执行器(不走 bridge)那天,才把确定性闸前移到 dispatcher/板级。在那之前不加(1.0 未跑通前过早)。

## 保留的"门"(不是 HITL 业务门,是机械/安全)
`cc.sh lock` / `cc-headless-guard`(封号红线)· bridge 的 block / 7 天 max-wait · `kanban_block` 原语(手自愿用)· `tool-policy` 收窄 subagent。

## 关联
- ADR 0011(三道执行收窄:窄能力/失明/一卡一作用域 — persona 现行)· 0008(单写者 OUTBOX)· 0009(控制结构单写者)· 0020(交互/控制面拆的起源,superseded,核心并入本章)。
- HITL 移除 + 借 CC 大脑这两个决策目前只在 git(`9bb68e4` / `b1b2399`),**尚无专属 ADR**(待补)。
- Task Plane 目标模型:[`task-plane.md`](task-plane.md)。在 Task runtime 上线前,现有 `work_*` 行为不变。
