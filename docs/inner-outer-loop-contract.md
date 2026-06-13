# 手(外部 subagent)与 Hermes 的契约 — 内外环 + run-id 一致性

> 形式化推理见 **ADR 0008**(内外环 / outbox)、**ADR 0009**(Hermes 为中心 / 手=异步 subagent)、
> **ADR 0010**(run-id 一致性 + cancel)、**ADR 0017**(交互面落手 / 控制面落脑)。本页是给**手
> (CC/Codex/外部执行器)**看的操作速查。

## 两类手(ADR 0017:交互以手为核心,决策以脑为核心)

交互面已落到手上:你(CC)在 ② 强模型里跟创始人对话,是**主座舱**;大脑 webui 退为仪表盘+审批屏。
按连的 persona,手分两类——**控制写入仍是大脑独占,两类手都不直接改 board 结构**:

| | 座舱手(founder 的 CC) | 打工手(接单卡的 CC/Codex、远程手) |
|---|---|---|
| 连哪 | orchestrator 实例(`OC_MCP_PERSONA=orchestrator`,如 :8932) | thin 实例(:8930) |
| 多出的能力 | `plan_request`(出草案)·`plan_commit`(审过定稿→落卡)·`consult`·整板视野·`kanban_cancel` | 只 `plan_request`/`consult`(出草案/咨询,**不能 commit**)+ 下面的内环全套 |
| 仍不能 | 直接写 board 结构(落卡只能经 `plan_commit`,内部由大脑原生 decompose 落) | 同左 + 看不到整板/整 roster(ADR 0011 失明) |

**意图通道(ADR 0017,把"发起"也闭合在手上):** 你发起目标 → `plan_request(goal)` 让大脑①草拆出
DAG(**写 NOTHING**,board 上还没卡)→ 在 CC 里和创始人审/改(**审批在手里**)→ `plan_commit(subtasks)`
由大脑作为单写者落卡。不想麻烦大脑就自己(②强模型)拆好,直接 `plan_commit`。`consult(question)` =
不开 webui 也能问大脑"派给谁 / 撞不撞门 / 有没有这个能力"。

## 两个环(谁是谁)

- **外环 = Hermes chat**(① 编排嘴脑环)。它读 board、决定怎么编排、是 board 控制结构的**唯一写者**。
- **内环 = 你**(手),做**一张卡**的 ReAct。你是 Hermes 丢出去的**异步 subagent**:拉一张卡、异步跑、把状态**报回 board**(outbox),Hermes 读到后继续编排。

**你永不改 board 的控制结构**(不建子卡、不改路由、不 promote)。你只:① `claim` 一张卡,② 干活并在 checkpoint `report`/`check_run`,③ `complete`(带 run_id)。结构编排是 Hermes 的事(落卡经 `plan_commit`,仍是大脑写)。

## 手的生命周期(run-id 全程贯穿,ADR 0010)

```
my_work(executor)            # 1. 拉到派给你的 ready 卡
   ↓
kanban_claim(card)           # 2. ready→running,**拿到 run_id**(你这次执行的句柄)
   ↓
   ┌── 干活(内环 ReAct)──┐
   │  每个 checkpoint:      │
   │   kanban_check(card, run_id)   # 还活着吗?alive=False ⇒ 被撤销/改计划 ⇒ **停手**
   │   有跨界发现?report(card, 'discovery', crosses=…, suggest_role=…, run_id=run_id)
   └───────────────────────┘
   ↓
kanban_complete(card, result, expected_run_id=run_id)   # 3. 带 run_id;过期则被守卫弹回(stale)
```

**为什么带 run_id**:计划在飞时会变。你 claim 拿到的 `run_id`,在 `complete`/`report`/`check_run` 全程带着。一旦这张卡被 **cancel/改计划/reclaim**,run 关闭——你的完成会被 Hermes 的 run-id 守卫**原子弹回**(board 不会记入过期工作),你的 `check_run` 会返回 `alive=False`(该停手了)。**这就是异步外包的一致性,接的是 Hermes 已解的机制。**

## 表 A — 你每个状态变化 → 去哪(内环侧契约)

| 你遇到 | crosses | 撞 7 硬门? | 怎么做 | 调什么 |
|---|---|---|---|---|
| 卡内推进(第 k 步) | none | 否 | 内环私有,别写 | —(过程,可丢) |
| 卡级 checkpoint | none | 否 | 留痕 + 查存活 | `kanban_comment` / `kanban_check` |
| 新需求·**本卡 scope 内** | none | 否 | **直接做** | —(别上报) |
| 新需求·**需别的角色/手** | role | 否 | 报给 Hermes 编排 | `report 'discovery' suggest_role=… run_id=…` |
| 新需求·**跨项目/repo** | project | 否 | 报给 Hermes 编排 | `report 'discovery' target_project=… run_id=…` |
| 撞 blocker(缺凭证/等他卡) | * | 否 | 上报 | `report 'blocked' run_id=…` |
| 任意动作**撞 7 硬门** | * | **是** | **停,问创始人** | `kanban_block`(永远 HITL) |
| `check_run` 返回 alive=False | — | — | **立即停手**(被撤销/改计划) | —(你的完成反正会被弹) |
| 完成 | — | — | 收尾 | `kanban_complete(expected_run_id=run_id)` |
| 失败 | — | — | 上报 | `report 'fail' run_id=…` |

**一句话规则:** 撞硬门→永远 `kanban_block`;`crosses==none` 留内环;`crosses≥role` 才 `report 'discovery'`(交 Hermes 路由,**不是你建卡**);全程带 `run_id`;checkpoint 查 `check_run`。

`crosses` 阶梯:`none`(本卡内)< `scope` < `role`(需别角色)< `project`(跨项目)。

## 门的两分:就地门 vs 升级门(ADR 0017 — 重审批闭合在手)

交互面落手后,**多数审批就地在 CC 解决,别动不动绕大脑 webui**。判据:

| 门类 | 是什么 | 在哪审 | 怎么做 |
|---|---|---|---|
| **就地门** | 改文件 / 跑命令 / 小额、可逆、**本卡 scope 内**的动作 | **CC 原生 permission 提示**(你正坐在手里) | 当场点,不上 board、不 `kanban_block` |
| **升级门** | 跨角色 / 跨项目 / **计划提交**(`plan_commit`) / 需大脑或他人裁决 | board 的 block/审批队列(webui 仪表盘) | `kanban_block` 或 `report 'gate'`,交创始人在仪表盘审 |
| **7 道永久硬门** | 外发·发布 / 花钱 / 删数据 / 改凭证 / 改运行栈·上线 / 不可逆 / 越权(`governance_check`) | **恒升级**,永久人工 | 永远 `kanban_block` 问创始人(ADR 0002,不因"在手里"降级) |

**一句话:** 能在本卡内、用 CC 自己的权限闭合的 → 就地;跨出本卡/撞硬门/要落卡的 → 升级到 board。
`governance_check` 那张粗网照旧兜底,撞了无条件升级。

## 编排归 Hermes(不是某个 headless 环)

你 `report` 的 `discovery` 落进 **outbox**(`task_events`),**Hermes 读 board/digest 后决定**建什么卡、派给谁(它是唯一控制写者)。ADR 0008 那个 headless 自动 reconcile 外环**已退役**(ADR 0009);现在只剩确定性 `kanban_sweep`(reclaim 崩溃卡 + promote 依赖就绪,**零编排零 spawn**),供 Hermes 调用或 cron idle 跑。

## 撤销(cancel 通道,ADR 0010)

- **创始人/Hermes 撤销在飞的活** = `kanban_cancel(card)`(=archive,关 run)。板瞬间一致;你的晚到完成会被弹。
- **你(手)怎么知道被撤了** = 在 checkpoint 调 `kanban_check(card, run_id)`,`alive=False` 就停手。**远程手 Hermes 杀不到进程,靠你自觉轮询自停**(浪费上限=你的 checkpoint 间隔)。

## 不变量
1. **Hermes 是 board 控制结构的唯一写者**;你只投 outbox 自陈事件(run-scoped)。
2. **在飞不可变**:不原地改在跑的卡;要变 = supersede(cancel/archive)+ Hermes 新建。
3. **一致性 = run-id 守卫**:claim 拿 run_id,complete/report/check 全程带它,过期自动弹。
4. **Hermes 每轮从 board 刷新**(`kanban_digest`),不信对话记忆里的旧看板。
