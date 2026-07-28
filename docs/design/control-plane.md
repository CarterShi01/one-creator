---
doc: design
title: "控制面 — persona 两实例 + team_commit 单写者(交互落手/控制落脑)"
status: current
adrs: ["0011", "0008", "0009", "0020", "0034", "0041"]
last_reconciled: "2026-07-04"
---

# 控制面

> 当前状态。"控制面落脑 / 交互面落手":大脑是 board 控制结构的**唯一写者**,CC 是主座舱。
>
> **ADR 0034 演进中**:"部分可见"从按实例绑 `OC_MCP_PERSONA` env-var,改为按连接 `(principal, role)` 解析能力清单(`brain-mcp/gate/surface.py`,fail-closed)——能力 scope=role / 强制=hand / 审计=principal 三分。失明不变式(ADR 0011)保留,**边界按 ADR 0041 收正**:失明只护**执行路径**(干卡的窄能力 / 一卡一作用域 / 不能写),worker manifest 缺 **team 写/编排(commit/discuss)+ 写原语**;**只读团队咨询(team_surface/roster/resources)在手面**(读团队真相不在执行路径,不违反失明 —— HAND_SURFACE = 9 执行 + 3 只读团队咨询 = 12)。server.py 接线 + role-in-URL 寻址属部署步骤;模型见 [`team-meta-model.md`](team-meta-model.md) §6。
> 历史上的自造推理层(think_tools)+ HITL 治理层**已整体移除**,本章只述现行形态。
> 决策史:ADR 0011(手失明/persona)、0008(单写者 OUTBOX)、0009(控制结构单写者)、0020(交互/控制面拆,superseded)。

## 现行三件(brain-mcp)

| 件 | 干什么 |
|---|---|
| **`brain-mcp/gate/persona.py`** | MCP 工具面的闸:`HAND_SURFACE`(手能用)vs `COCKPIT_ONLY`(只座舱),靠 `OC_MCP_PERSONA` env 切。**手失明的执行机制**(ADR 0011)。`team_commit` ∈ COCKPIT_ONLY |
| **`brain-mcp/native/kanban/plan_tools.py` · `stage_plan`** | **全系统唯一写 board 结构处**:把(你+Opus 拆好的)subtasks 经原生 `decompose_triage_task` 落成卡 graph;复用原生 valid-set 校验 assignee(见 [`card-sources.md`](card-sources.md))。留 engine-① 软警告(非阻断) |
| **`intent/control/dispatch.py` · `team_commit` / `consult`(`native/team/team_tools.py`)** | `team_commit` = 单写者落卡工具(cockpit-only,内部仍调 `stage_plan`);`consult` = 只读决策信息(roster 相关度 + 缺口,不落卡) |

## 两实例部署

| 实例 | 端口 | 谁连 | 面 |
|---|---|---|---|
| `brain-mcp-orchestrator` | `:8932` | **founder 自己的 CC**(座舱) | 胖面:能 `team_commit` / 整板视野 / cancel |
| `brain-mcp` | `:8930` | 打工手 / 远程手 | 瘦面:`consult` + 接单干活,**不能 commit、看不到整板**(ADR 0011 失明) |

`docker-compose.yml` 两个 brain-mcp 服务块(`:8930`/`:8932`);日常入口 `team/materialize/compile/cc/oc-cc.sh founder|worker`。

## 五条铁律(不变量)
1. **board 控制结构唯一写者 = 大脑**(`team_commit` 经脑进程内落;手永不直接写 board 结构)。
2. **三层成本**:规划①(LKEAP 便宜)/ 执行②(交互式 CC flat)/ **永不 ③**(headless `claude -p`,封号红线,`cc.sh lock`)。
3. **run-id / 在飞不可变 / board 真相源**(ADR 0009/0010)。
4. **手失明**:打工手 :8930 不能编排、不能 commit(ADR 0011)。
5. **手完成经 OUTBOX**:signal → `task_events`,不直接改卡(ADR 0008)。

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
