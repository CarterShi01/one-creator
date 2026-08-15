---
doc: design
title: "执行模型 — Backlog 卡 + oc.db 定序 · profile worker · 拉模型外部手"
status: current
adrs: ["0009", "0010", "0081", "0089", "0094", "0110", "0111", "0112"]
last_reconciled: "2026-08-12"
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
> **2026-08-12 收口完成：**`plan_tools` 与 Workflow 已复用
> `backlog_graph_writer.write_graph`；`execution_adapter.py`、`hermes_native.kb()` 与最后的
> Hermes `kanban_db` import 已删除。WorkItem/Context/board 共享二段式 `<project>/<unit>` 身份。
>
> WorkItem 业务边界见 [`workitem-execution.md`](workitem-execution.md)。
> 决策史见 ADR 0009/0010/0110/0112;实际行为以代码为准(本文引 file:line,vendor = `one-creator/vendor/hermes-agent`;vendor 不入仓——gitignored,按 pinned commit 由 infra/build 重建)。

## Hermes 在执行面的位置

Hermes 只有两个身份：与 Claude Code/Codex 平级的 Hand，以及提供 Gateway、cron、
session/profile continuity 的 Resident Agent Provider。它不是 Brain，也不再拥有 OC
Card/DAG/dispatcher。

`hand: hermes` 只表示 Role 由 Hermes runtime 执行，不表示卡一出现就会自动跑。
Gateway chat、外部事件或 cron 必须明确选择 Role 并启动 run。如果 run 要处理
OC WorkItem/Card，它须经 Brain 取 context/lease，并经 `work_signal` 回写；如果是无卡的
外部交互或定时任务，则直接运行该 Role，但凡涉及 OC 业务持久化仍只能调
Brain MCP。

规划/路由也不在 Hermes 原生 Kanban 中进行。规划 Role 读 `team_surface(project,
scope)` 获取 Role 描述与组织树子树，生成 DAG 草案；创始人确认后由 Brain
`team_commit` 写入唯一 WorkItem/Card authority。Hermes profile 中的原生 `kanban`
toolset 对所有 OC Hermes Role 统一禁用。

## 规划与写图分离(ADR 0089)

**规划(谁把目标编译成 Card DAG)与写图(谁把 DAG 持久化)仍是两层。** 当前唯一生产入口是
`team_commit`：用例先创建或解析 WorkItem/root，再调用 `plan_for_root`。无 WorkItem 的
`prepare_goal` 已退役；`stage_plan` 只保留为要求显式 `board + root_id` 的兼容别名，避免重开无主 Card authority。

所有规划者最终给出 `[{title, body, assignee, depends_on(索引)}]`，统一写入：

```text
plan_for_root
  ├─ root=Triage             → write_graph(mode=decompose)
  └─ root=To Do/Ready/…      → write_graph(mode=append)
                                  │
                                  ├─ Backlog drafts 建图并回填兄弟依赖
                                  └─ root.dependencies += 所有新卡
```

root 是整件 WorkItem 的完成汇点；独立子卡绝不反向依赖 root。Workflow 也走同一 writer，并用持久
`oc:workflow_step` marker 幂等恢复；发现半张标记图时 fail closed，不重复造卡。assignee 仍经 OC roster
端口校验，default 改派与 unresolved 都在响应中明告。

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
       hand = hermes    ⟹ Gateway/cron/外部事件明确启动 Role run,或已启用的 `oc run` 拉租约
       hand = cc/codex  ⟹ 人在 CC/Codex 里 `/work` 拉租约，或显式配置的ACP Runner消费mode-a卡
  → 执行 → work_signal(手自己两段式落终态:先 verify 租约,再写卡)
  → 依赖满足的下一张自动进 ready …… 走完 DAG
```

> ⛔ **`dispatcher` 与 `bridge` 都已退役**(ADR 0110/0111/0112)。旧版这里写的是
> 「dispatcher(60s)促 ready」+「bridge 占位进程」+「kanban_complete(run-id 守卫)」。
> 三件在新执行面上各自消失或换了落点:
> **没有 dispatcher**(`ready` 是现算的派生量,没有状态可促)、
> **没有 bridge**(手自己领租约、自己收卡)、
> **run-id 守卫换成租约**(`work_lease.verify`,守卫对象从卡上的列变成独立的定序点)。

### 2.a — Hermes resident-triggered Role

当前 Roster 分布为：

| `labels.hand` | 数量 | 执行体 |
|---|---|---|
| `claude-code` | 23 | 人驱动的交互式 CC |
| **`hermes`** | **20** | **可被 Gateway/cron/外部事件明确启动的 resident Role** |
| `codex` | 3 | 人驱动的 Codex |

`hand:none` 已退役。这 20 个 Hermes Role 包括团队咨询/议事、CTO、Cockpit、
信息交互、ambient/personal assistant、团队/流程/基础设施/项目/目标/上下文/
WorkItem 管理与 notebook 类 Role。数量由 roster 机械验证，不再以手写名单作真相源。

这些 Role 的 `autonomy` 只是运行中的行为界限，不是 scheduler。“看见卡就启动”只能由显式启用的
`oc run` 链路完成，且Brain只放行`mode-a`；未启用Runner时仍不存在隐式调度。

### 2.c — runner 消费(执行体 = 手侧 pull runner)✅ **离线实现完成，生产默认关闭**

顶层 `runner/` 是实现 authority，并发布独立 component；Distribution 的 `oc runner install` 将它安装到
`~/.oc/runner/`，基础 `oc join` 不偷装。Brain 的 `work_next(automated=true, limit=空闲slot)` 在发 lease 前只放行
active `mode-a`且满足execution policy的Card。Runner默认global=2、per-project=1，
Supervisor统一`work_alive/work_renew`与取消，Core统一终态/HITL回写。

每次外部Agent执行在`oc.db.runner_execution`保存execution id、handle、cursor、attempt与人工答复；
Runner重启先reconcile，同节点重新领卡后优先attach live Gateway，明确404才以已进入Card context的答复
冷启动。代码任务默认进入每Card detached worktree；脏source/shared workspace均fail-closed。

Hermes Driver可直接使用。`claude-code-acp`/`codex-acp`共用可配置Gateway-v1 adapter，只有所在机器
显式启用并配置程序化ACP端点才ready；OC不读取、搬运或保存该机CLI登录凭证。Compose已有独立
`oc-runner-hermes`服务，systemd/Windows入口仍兼容，但`enabled:false`保持默认。生产启用前仍要完成
真实Gateway长跑、kill/restart、HITL live/dead与超过45分钟续租演练。当前机制与演练矩阵见
[`automation-runner.md`](automation-runner.md)。决策史见
[ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md),已有基线的机械见
[`ocgo-runner-spec-and-plan.md`](../briefs/ocgo-runner-spec-and-plan.md)。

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
