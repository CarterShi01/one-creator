# 手(外部 subagent)与 Hermes 的契约 — 内外环 + run-id 一致性

> 形式化推理见 **ADR 0008**(内外环 / outbox)、**ADR 0009**(Hermes 为中心 / 手=异步 subagent)、
> **ADR 0010**(run-id 一致性 + cancel)。本页是给**手(CC/Codex/外部执行器)**看的操作速查。

## 两个环(谁是谁)

- **外环 = Hermes chat**(① 编排嘴脑环)。它读 board、决定怎么编排、是 board 控制结构的**唯一写者**。
- **内环 = 你**(手),做**一张卡**的 ReAct。你是 Hermes 丢出去的**异步 subagent**:拉一张卡、异步跑、把状态**报回 board**(outbox),Hermes 读到后继续编排。

**你永不改 board 的控制结构**(不建子卡、不改路由、不 promote)。你只:① `claim` 一张卡,② 干活并在 checkpoint `report`/`check_run`,③ `complete`(带 run_id)。结构编排是 Hermes 的事。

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
