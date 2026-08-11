---
doc: design
title: "执行模型 — Backlog 卡 + oc.db 定序 · profile worker · 拉模型外部手"
status: current
adrs: ["0009", "0010", "0081", "0089", "0094", "0110", "0111", "0112"]
last_reconciled: "2026-08-11"
---

# 执行模型

> **current 边界(ADR 0081 → 0110 → 0112):**本地 Task/DAG/Run 的 authority 是
> **Backlog markdown(卡)+ `oc.db`(定序与事件)**;Brain Task Store、A2A Task Plane
> 与 backend port 已删除。**Hermes Kanban 于 2026-08-11 彻底退役**(ADR 0112)——
> 它不再是回滚路径,`OC_CARD_BACKEND` 开关已拆。
>
> ⚠️ **Hermes 不是整体退役,两件仍在**:`hermes_native.cron_jobs()`(cron 真相源,
> webui 与 OC 是平级消费者)与 `domains/agent/gateway_client`(agent run,独立耦合线)。
> 本文里凡提「Hermes 板 / dispatcher / bridge」的地方,除非明确标着「已退役」,
> 都是**历史机械**,不是现状。
>
> ⚠️ **`plan_tools`(WorkItem 拆卡那条路)是唯一还挂在 Hermes kanban 上的件** ——
> 它直调 `kb.decompose_triage_task` / `create_task` / `link_tasks`,尚未迁。
> 因此 `execution_adapter.py` 与 `hermes_native.kb()` 也还在。见 `docs/TODO.md`。
>
> WorkItem 业务边界见 [`workitem-execution.md`](workitem-execution.md)。
> 决策史见 ADR 0009/0010/0110/0112;实际行为以代码为准(本文引 file:line,vendor = `one-creator/vendor/hermes-agent`;vendor 不入仓——gitignored,按 pinned commit 由 infra/build 重建)。

## Hermes 的两种 worker lane(取决于所选 Role/Profile)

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
>   (`scope="division ~ engineering"`)。规模化路由走②,**两阶段**(选部门 → 部门内路由)把 1-of-100 降成 1-of-12 + 1-of-7,纯 OC、零原生。当前用户入口见 [`command-surface.md`](command-surface.md) 的 `/do` 配队流程。
> - 组织树(division 路径标签)+ 子树 selector `~` 见 `team-meta-model.md §3`;`scope_resources`/`scoped_roster` 是落地。

## 规划者可插拔(ADR 0089)

**规划(谁把目标编译成 Card DAG)与写图(谁把 DAG 原子落库)在两层,可以分别替换。**

Hermes 侧本来就是切开的:

```
decompose_task()                    ← LLM 调用(aux 模型 auxiliary.kanban_decomposer)
   └─ kb.decompose_triage_task()    ← 纯结构原语,不含 LLM
                                      吃 [{title, body, assignee, parents(索引)}]
                                      原子建子卡 + 连边 + root triage→todo
```

→ **任何能产出 children 列表的规划者都走同一条写图路径,Hermes 侧零改动。**

brain-mcp 侧把这个可替换性做成了注入参数 —— `brain-mcp/domains/execution/plan_tools.py`:

```python
def prepare_goal(goal, *, board=None, ..., decompose_fn=None, ...):
    decompose_fn = decompose_fn or _default_decompose      # :95
```

**两个规划器已在生产并行跑:**

| 入口 | 规划器 | 场景 |
|---|---|---|
| `prepare_goal` 默认 | `_default_decompose` → 原生 aux LLM | 便宜,人不在时 |
| `stage_plan`(`:236` 的 `_structural`) | CC/Opus 拆好的图,**不调 LLM** | 人在场 |

`stage_plan:191-206` 做 **profile-landing parity**:用与原生**同一套**
`_build_roster` / `_normalize_assignee_choice` / `default_assignee` 校验改写 assignee,
并把改写明告调用方(`reassigned`),避免落下 dispatcher 判 `nonspawnable` 的僵尸卡。

**面边界(ADR 0089):** `team_commit` 已进手面(`HAND_SURFACE` 15 → 16;此后再开到 **20**,见 `command-surface.md` §3.5 的补注),
任意手都能发起规划。`team_discuss`(议事)**2026-08-11 起也进手面**(ADR 0111):
它从异步建卡改成同步返回纪要,座舱专属的判据(「是否在本次对话之外占用注意力」)不再指向它;
它现在是 `/ask` 视角维的「召集」档,不是独立命令。「议事与规划不是一回事」仍然成立 ——
只是两者**现在同面**,不再靠面来区分。
整板失明(ADR 0011 第一半)不受影响:`recall_board` 的整板拦截由
`brain-mcp/app/recall_api.py:103` 的 `PERSONA.is_orchestrator()` **独立运行时判定**,
不依赖面成员关系。

**溯源:** WorkItem manifest 带 `planner_ref`,区分是哪个规划器拆的;
它与 `created_by_ref`(归属,租户不变式)**不是一回事**,故意分开 ——
合并了就无法表达「A 帮 B 拆 B 的活」。

**契约:** 子任务列表非法(非 dict / 空 title / 越界 `depends_on` / 自环)一律
**带 index 与字段显式报错**,不再静默丢弃。单规划者时静默丢弃叫宽容,
多规划者时它叫**不可诊断** —— 分不清是 planner 拆得少还是被悄悄吃了。

## Card 落板之后:本地执行机械

Card 一旦在板上(= 某个 `<project>/<unit>` 的 Backlog 里),**与它从哪个源头来无关**,
走同一个本地执行内核:

```
卡(assignee=role,在 <project>/<unit> 板上)
  → ready 由 DAG **现算**(依赖全终态的 To Do)——不是被谁"促"出来的状态
  → assignee 的 hand 字段决定执行体:
       hand = hermes    ⟹ 内部 LLM worker:hermes -p <profile> chat   ← 2.a(原生)
       hand = cc/codex  ⟹ 人在 CC/Codex 里 `/work` **拉租约**         ← 2.b(OC 自加)
  → 执行 → work_signal(手自己两段式落终态:先 verify 租约,再写卡)
  → 依赖满足的下一张自动进 ready …… 走完 DAG
```

> ⛔ **`dispatcher` 与 `bridge` 都已退役**(ADR 0110/0111/0112)。旧版这里写的是
> 「dispatcher(60s)促 ready」+「bridge 占位进程」+「kanban_complete(run-id 守卫)」。
> 三件在新执行面上各自消失或换了落点:
> **没有 dispatcher**(`ready` 是现算的派生量,没有状态可促)、
> **没有 bridge**(手自己领租约、自己收卡)、
> **run-id 守卫换成租约**(`work_lease.verify`,守卫对象从卡上的列变成独立的定序点)。

### 2.a — 内部 profile 消费(执行体 = Hermes 自己)
`_default_spawn` 起 `hermes -p <profile> chat`(原生自治 LLM worker)。
**这条路比本文旧版描述的宽得多**(2026-08-04 核实 `team/core/roster.yaml`,逐条数过):

| `labels.hand` | 数量 | 执行体 |
|---|---|---|
| `claude-code` | 23 | 人驱动的交互式 CC |
| **`hermes`** | **14** | **原生自治 LLM worker(本节这条路)** |
| `codex` | 3 | 人驱动的 Codex |

> ⚠️ 旧版此处写「roster 叶子角色全 `hand: claude-code`,只 cto/team-consult/team-discuss 是
> `hand: none`」—— **两处都错**:实际有 **14** 个 `hand: hermes`(不是 3 个),且字段值叫
> `hermes`,**没有 `none` 这个值**。这条错述会让人严重低估自治执行的可达性。

那 14 个是:team-consult · team-discuss · cto · oc-cockpit · oc-revolution ·
info-interaction-officer · ambient-officer · personal-assistant · team-builder ·
workflow-builder · infra-manager · project-learner · notebook-gardener · notebook-synthesizer
—— **全是治理/思考/编排/内容角色,几乎都不写代码**;核心开发角色
(architect/dev/frontend/qa/security/code-reviewer)则全在 `claude-code` 一侧。

至于 headless `claude -p`:它被 `cc.sh lock` 挡着,但**那是预算闸不是合规闸** ——
`lock` 的作用是 **compliance-independent** 的「no credential => no spend, period」。
旧版把它写成「封号红线」,定性有误。

> **厂商侧口径(2026-08-05 按官方文档核实,三行都带日期是因为它今年变过两次):**
>
> | 日期 | 事件 |
> |---|---|
> | 2026-03 / 04-04 | 订阅 OAuth 被限定为**只能在 Claude Code 与 Claude.ai 内使用**;第三方 agent 拿订阅凭证调模型被切断(OpenClaw) |
> | 2026-05-14 | 宣布 Agent SDK 与 `claude -p` 于 6-15 退出订阅池、改走单独月度额度 |
> | **2026-06-15** | **当天撤回**;两者**继续走订阅** |
>
> 故 `cc.sh:2-15` 那句「bills the capped Agent-SDK credit pool after 2026-06-15」**已经陈了**
> —— 它描述的是那次被撤回的变更。`claude setup-token` 官方定位为
> 「long-lived OAuth token for CI and scripts」且明确**要求订阅而非 API key**。
> 真正的线是第一行:**跑厂商自己的进程 = 线内;让第三方包拿订阅凭证调模型 = 线上。**
>
> **本文仍不作合规结论**,条款以厂商当日文档为准。当前 runner 裁定见 ADR 0094。

### 2.c — runner 消费(执行体 = 手侧 pull runner)🚧 **计划中,尚未实现**

**当前 `hand: claude-code` / `codex` 的卡必须有人在 CC/Codex 里处理 `/next` 队列才会动。**
把可自治 Hermes 卡交给手侧常驻进程(`oc run`,ACP-first、Hermes 先行)的决策见
[ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md),
实施计划见 [`docs/briefs/ocgo-runner-spec-and-plan.md`](../briefs/ocgo-runner-spec-and-plan.md)。
**在它落地之前,本节只是一个指针,别按"已经在跑"来推理**;今天的真实路径仍是下面的 2.b。

### 2.b — 外部手 profile 消费(执行体 = 人驱动的 CC)

> ★ **2026-08-11 重写:`bridge.py` 已删除,推模型换成拉模型。**
> 旧路径是 dispatcher 起一个非 LLM 占位进程 `bridge.py` 代持 Hermes 的 run(心跳撑开 /
> 7 天沉默 auto-block / 读手的信号后由它 complete)。那整层是 **Hermes worker 生命周期的
> shim**;ADR 0110 把看板 authority 换成 Backlog + `oc.db` 之后,它的每条职责都有了新落点,
> 于是随 ADR 0111(议事脱离它)一起退役。

今天的路径**没有中间进程**:

- 人在 CC 里 `/work` 拉卡 → `work_next` 经 `awaiting_hand_multi` 取候选
  (**`ready ∪ running`** —— 没有 dispatcher 会把卡置 running,所以 `ready` 必须在候选里),
  再由 `work_lease.split_and_acquire` **领租约**:领到的是 `fresh`,别人持有的是 `leased`。
- 干完 `work_signal(done/blocked/failed)` → **手自己落终态**
  (`usecases/report_work.signal` 走两段式:先 `work_lease.verify` 再写卡)。
  以前这半是 bridge 做的;bridge 的两件设计行为一并搬了过来 ——
  `failed` 以 `external hand failed: …` 为由 block 交回复核、报 done 却没带交接时写
  **自描述占位符**并记一条可审计事件(否则下游子卡会把占位符当成上游真实产出读)。
- **「谁在飞」由租约回答,不由卡状态回答**:卡被领走后状态不变(仍 `ready`),
  变的是 `oc.db` 上多了一条租约。座舱的 lease 列(holder + 剩余秒数)由此而来(ADR 0110 §⑨)。
  把在飞同时存成卡状态就是第二套真相。
- 崩溃恢复 = 租约 TTL 到期后别的手可 `acquire`;迟到的 complete 由 `verify` 拒。

### 2.b-1 「有卡等你」的带外推送 —— 触发点从**时刻**换成**周期**

那条零 token 飞书推送("🔔 有卡,去 CC @\<role\> 处理",ADR 0018)原本挂在 **bridge spawn
那一刻**:一卡一进程,**天然去重**。拉模型里没有"spawn"这个时刻,所以照抄触发点是不可能的。

**功能本身没有过时** —— 创始人不可能一直盯着座舱,「有活等你」仍然需要一条带外通道。
所以按架构里同类件的形状重建成**周期扫描**(`offline/housekeeping/notify_awaiting.py`,
native cron `--no_agent`,与 `learning-heartbeat` 同款 —— 原文还举了 `housekeeping_tick`,
那条 cron 已随 ADR 0112 退役):

| | 旧(推模型) | 新(拉模型) |
|---|---|---|
| 触发 | dispatcher spawn 的那一刻 | 周期扫描发现有卡在等 |
| 去重 | 一卡一 bridge 进程,天然 | OUTBOX 的**幂等键**(`<card>:notify`),不新建状态表 |
| 谁不喊 | —— | **已被领走的**(有活租约 = 已经有手在做,再喊是骚扰) |
| 沉默 | —— | 没有在等的卡就**一个字不发**(exception-first,没有"今日无事") |

三条不变量:**候选与 `/work` 取活面同一个函数**(否则会出现"通知说有、点进去没有")·
**零 LLM 零 token**(`capability-map` 的「免费通道」纪律)· **不派活不改卡不碰租约**
(单写者 ADR 0009 不破)。租约层读不到时 **fail-closed:一张都不喊**,不是全喊。

> 推送只说"有新活",人再自己 `/work` 去拉;**催办不归它**,那是 `/next` 的活
> (它本来就按 exception-first 排注意力)。故刻意**不做**"解阻后重新喊"。

> "双层大脑":2.b 下,第一层=思维/调度(脑 + 控制面,见 [`control-plane.md`](control-plane.md)),第二层=执行(CC)。

## 取消(两半)
- **脑侧**:`kanban_cancel` → `archive_card`(归档是**位置**变更,不是状态)+ **释放租约**。
  释放租约就等价于旧模型里的「关掉 run」:原持有者之后的 `verify` 必然失败,写不进来。
  ⚠️ `cancel` **刻意不走写闸** —— 它是**接管**动作(把一张别人在跑的卡撤掉),
  要求"你得先持有这张卡"就等于永远撤不掉一只挂死的手,而那正是 cancel 存在的理由。
  (旧版这里写「dispatcher SIGKILL 本地 bridge 子进程」—— 那两个都不存在了。)
- **手侧(远程手)**:`check_run(run_id)` 轮询,`alive=False` → 手自停。
  判据换了源、语义没换:旧版问卡上的 `current_run_id`,新版问**租约**
  (租约还在我手上、且 run 对得上 → 继续;否则停手)。
- 一致性 = 租约守卫 + 在飞不可变(ADR 0010 的性质,ADR 0110 的落点)。

## 关联
- **ADR 0112(Hermes kanban 彻底退役 + 卡级 priority 退掉)** —— 本文的 current 边界由它划定。
- ADR 0110(卡的真相源换 Backlog + `oc.db`)· ADR 0111(议事同步化)。
- ADR 0009(Hermes 为中心 / 外部手 = 人触发异步 subagent)· ADR 0010(run-id 一致性 + cancel 通道)
  —— 两者的**性质**仍成立,**落点**已换(见上)。
- bridge / 占位 vs 自拉:机制选型史见 git/ADR。
- WorkItem/Task/Run/A2A 边界:[`workitem-execution.md`](workitem-execution.md)(ADR 0081)。
