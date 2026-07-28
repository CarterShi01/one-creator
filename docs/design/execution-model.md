---
doc: design
title: "执行模型 — Task 三模式 + Hermes Kanban backend 现行机械"
status: current
adrs: ["0009", "0010", "0077"]
last_reconciled: "2026-07-28"
---

# 执行模型

> **边界更正(ADR 0077):**系统级执行对象是 A2A Task,默认不要求 Hermes。本文原有的
> profile/dispatcher/bridge/run-id 机械全部保留,但作用域收窄为 **Hermes Kanban backend**。
> Task Plane 当前只有 P0 架构,生产仍按本文的 Hermes 路径运行。
> 决策史见 ADR 0009/0010;实际行为以代码为准(本文引 file:line,vendor = `one-creator/vendor/hermes-agent`;vendor 不入仓——gitignored,按 pinned commit 由 infra/build 重建)。

## 系统级三种执行模式(P0 目标)

| 模式 | 关系 | Hermes 是否参与 |
|---|---|---|
| self | Agent 创建 assigned=self 的单 Task并执行 | 否 |
| peer-delegated | 一个 Agent 向另一个 Agent 发 Task,coordinator 为空 | 否 |
| orchestrated | Task/Context 显式选择 coordinator,可拆内部图或子 Task | 可选;Hermes 只是候选之一 |

三种模式共享 Brain MCP Task Store 与 A2A 生命周期。只有 execution binding 选
`infra://hermes-kanban` 时,才进入下文两种 Hermes profile 行为。

## Hermes backend 的两种运行模式(取决于所选 profile)

不是全局开关,而是 **profile 的角色 + prompt** 决定行为(orchestrator prompt:`vendor .../agent/prompt_builder.py:238` "your job is routing")。

### 模式 1 — 非派卡 profile(如 default):自主 LLM loop
独立的 LLM loop,自带 skill/mcp,自己 tool-call、调 skill 处理本地事务,原生学习闭环(memory + background_review 造 skill)。skill 以 `<available_skills>` 注入运行中的 agent 系统提示(`prompt_builder.py:1270`)。= 日常 Hermes,不建 kanban。**原生。**

### 模式 2 — 派卡 profile(如 cto):编排
拆卡 → kanban DAG。拆卡路由面 = profile 的 `name+description`(`vendor .../kanban_decompose.py:227` `_build_roster`);OC 用 `gen-profiles` 把 roster 角色描述物化进 `profile.yaml`。卡怎么产生见 [`card-sources.md`](card-sources.md)。

> **规模化路由(奔 100+ profile)—— 两条源头不一样(2026-06-20 核实容器源码):**
> - **源头①(webui 原生 Hermes)**:stock `_build_roster()` 调 `profiles_mod.list_profiles()` 枚举【全部已装 profile】,
>   **无参、无 scope 钩子**(上游 main 现状)。**hermes-patch 0002** 给它加可选 `allowed` 过滤 + 在 `decompose_task`
>   按【该卡 owner 编排者的 `kanban.routing_scope`】解析名单(锚 `assignee`,纯函数,无存储/无深度计数;递归仍由原生
>   triage 门兜)。组织树语义不进 Hermes —— OC `gen-profiles` 把角色的 `routes: <selector>` 物化成名字数组写进
>   该编排者 profile config,Hermes 只读名单。no-op unless `routing_scope` set = 老行为不变,且可上游 PR。
> - **源头②(CC/Opus 读 `team_surface`)**:路由在 OC 侧,`team_surface(project, scope)` 支持**组织树子树收窄**
>   (`scope="division ~ engineering"`)。规模化路由走②,**两阶段**(选部门 → 部门内路由)把 1-of-100 降成 1-of-12 + 1-of-7,纯 OC、零原生。详见 `team/core/commands/team.md` 路由契约段。
> - 组织树(division 路径标签)+ 子树 selector `~` 见 `team-meta-model.md §3`;`scope_resources`/`scoped_roster` 是落地。

## Card 上 Hermes 板之后:backend 内部执行机械

Card 一旦在 Hermes 板上,**与它从哪个源头来无关**,走同一条后端。这里的
`source-agnostic` 只指 Card source,不再声称 Hermes 是所有 OC Task 的唯一 backend:

```
卡(assignee=role,在板上)
  → dispatcher(60s)促 ready(parents done)
  → assignee 的 hand 字段决定执行体:
       hand = none  ⟹ 内部 LLM worker:hermes -p <profile> chat   ← 2.a(原生)
       hand ≠ none  ⟹ bridge 占位进程(非 LLM)                    ← 2.b(OC 自加)
  → 执行 → kanban_complete(run-id 守卫)→ dispatcher 促下一张 …… 走完 DAG
```

### 2.a — 内部 profile 消费(执行体 = Hermes 自己)
`_default_spawn` 起 `hermes -p <profile> chat`(原生自治 LLM worker)。
**OC 当前几乎休眠**:roster 叶子角色全 `hand: claude-code`(只 cto/team-consult/team-discuss 是 `hand: none`),且 headless `claude -p` 被 `cc.sh lock`(封号红线)。在、是备用,非主路。

### 2.b — 外部手 profile 消费(执行体 = 人驱动的 CC)= OC 自加
`hand ≠ none` 的卡 → dispatcher 起 **`brain-mcp/bridge/dispatch/bridge.py`**(非 LLM 占位进程):
- **CLAIM** 卡、持住 `run_id`;每 120s 心跳撑开 run(`bridge.py:105`);7 天沉默兜底 auto-block 交回 review(`bridge.py:47-51`)。
- spawn 时发**零 token 飞书**:"🔔 有卡,去 CC @\<role\> 处理"(`bridge.py:215-221` → `brain-mcp/bridge/housekeeping/lark_notify.py:96` `notify_card`)。
- 人在 CC 里 `/work` 拉卡 → 起收窄 subagent 干 → 经 MCP `signal(done/blocked/failed)` 写 `task_events`(OUTBOX,ADR 0008)→ bridge 读到后**由 bridge 原生 complete/block**(run-id 守卫)。**手不直接改卡。**
- bridge 选型深挖(为什么占位而非自拉):机制选型史见 git/ADR。

> "双层大脑":2.b 下,第一层=思维/调度(脑 + 控制面,见 [`control-plane.md`](control-plane.md)),第二层=执行(CC)。

## 取消(两半,复用原生生命周期)
- **脑侧**:`kanban_cancel` → `archive` → dispatcher SIGKILL 本地 bridge 子进程。
- **手侧(远程手)**:`kanban_check(run_id)` 轮询,`alive=False` → 手自停(SIGKILL 够不到远程)。
- 一致性 = run-id 守卫 + 在飞不可变(ADR 0010)。

## 关联
- ADR 0009(Hermes 为中心 / 外部手 = 人触发异步 subagent)· ADR 0010(run-id 一致性 + cancel 通道)。
- bridge / 占位 vs 自拉:机制选型史见 git/ADR。
- 系统级 Task/Agent/backend 边界:[`task-plane.md`](task-plane.md)(ADR 0077)。
