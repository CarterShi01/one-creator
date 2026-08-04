---
doc: reference
title: "手(外部 subagent)与 Hermes 的契约 — 内外环 + run-id 一致性"
status: current
summary: "内外环 + run-id 一致性"
last_reconciled: "2026-07-03"
---

# 手(外部 subagent)与 Hermes 的契约 — 内外环 + run-id 一致性

> 形式化推理见 **ADR 0008**(内外环 / outbox)、**ADR 0009**(Hermes 为中心 / 手=异步 subagent)、
> **ADR 0010**(run-id 一致性 + cancel)、**ADR 0020**(交互面落手 / 控制面落脑)。本页是给**手
> (CC/Codex/外部执行器)**看的操作速查。

## 两类手(ADR 0020:交互以手为核心,决策以脑为核心)

交互面已落到手上:你(CC)在 ② 强模型里跟创始人对话,是**主座舱**;大脑 webui 退为仪表盘+审批屏。
按连的 persona,手分两类——**控制写入仍是大脑独占,两类手都不直接改 board 结构**:

| | 座舱手(founder 的 CC) | 打工手(接单卡的 CC/Codex、远程手) |
|---|---|---|
| 连哪 | orchestrator 实例(`OC_MCP_PERSONA=orchestrator`,如 :8932) | thin 实例(:8930) |
| 多出的能力 | `team_discuss`(召集议事)·整板视野·`kanban_cancel`(座舱原语,:8932)·WorkItem 变更三件 | 内环 9 意图 + 只读团队三件(`team_surface`/`team_roster`/`team_resources`,ADR 0041)+ WorkItem intake 三件(ADR 0084)+ **`team_commit` 拆卡(ADR 0089)** |
| 仍不能 | 直接写 board 结构(落卡只能经 `team_commit`,内部由大脑原生 decompose 落) | 同左 + 看不到整板/整 roster(ADR 0011 失明,`recall_board` 只支持 `view=mine`)+ 不能议事 |

> ⚠️ **ADR 0089(2026-08-04):打工手现在也能 `team_commit` 拆卡。**
> 判据是「规划发生在领卡**之前/之外**,不在执行路径上」—— 失明护的是干**某张卡**时的收窄,
> 拆卡不在那条路径上。**别再按「手不能 commit」推理**:那句话在本 ADR 之前为真,现在是错的,
> 而模型背诵旧结论、工具明明在却不试,是 2026-07-08 实测过的真实故障模式。
> **单写者不破**(ADR 0009):brain-mcp 仍是唯一写者,变的是**谁能请求**。
> 仍关着的是:整板视野(失明第一半)与 `team_discuss`(议事 ≠ 规划)。

**意图通道(ADR 0020,把"发起"也闭合在手上):** 你发起目标 → 自己(②强模型,CC 自带 Opus)把 DAG 拆好,
先 `team_surface` 看路由面(派给谁 / 有没有这个能力)→ 在 CC 里和创始人审/改(**审批在手里**)→
`team_commit(subtasks, planner_ref="agent://<你是谁>")` 由大脑作为单写者落卡。`team_roster(question=…)` =
不开 webui 也能问大脑"派给谁 / 有没有这个能力"。(旧 `plan_request` 已删:② 分解现由 CC 自己的 Opus 做。
`team_commit` 自 ADR 0089 起任何手可调,**`planner_ref` 要自报** —— 多规划者并行时它是唯一的溯源;
`team_discuss` 与写原语仍为座舱专属,:8932。)

## 两个环(谁是谁)

- **外环 = Hermes chat**(① 编排嘴脑环)。它读 board、决定怎么编排、是 board 控制结构的**唯一写者**。
- **内环 = 你**(手),做**一张卡**的 ReAct。你是 Hermes 丢出去的**异步 subagent**:拉一张卡、异步跑、把状态**报回 board**(outbox),Hermes 读到后继续编排。

**你永不改 board 的控制结构**(不建子卡、不改路由、不 promote)。你也不直接 complete/block/claim:① `work_next` 拉卡,② 干活并在 checkpoint `work_report`/`work_alive`,③ 完成时 `work_signal`(带 run_id)——由桥在脑侧做原生 complete/block/claim。结构编排是 Hermes 的事(落卡经 `team_commit`,仍是大脑写;写原语与 `team_discuss` 为座舱专属,:8932)。

> ⚠️ 这条**只约束你正在干的那张卡**。ADR 0089 之后你可以经 `team_commit` 发起一次**新的**拆卡 ——
> 那不是"改 board 控制结构",那是把一件新活编译成图,大脑仍是唯一写者。
> 两者的界线是:**干卡时不碰结构;拆新活时可以请求**。
> 但**被 spawn 去干一张卡的 subagent 一律不许自己拆卡**(`work.md` 的收窄壳挡,ADR 0038)——
> `team_commit` 一次能落一整张 DAG,递归 spawn 下去就是图爆炸。

## 手的生命周期(run-id 全程贯穿,ADR 0010)

```
recall_board(view=mine)      # 1. 拉到派给你的 ready 卡(整板视野是座舱专属;手只看自己的)
   ↓
work_next(executor)          # 2. 认领 ready→running,**拿到 run_id**(你这次执行的句柄;桥在脑侧做原生 claim)
   ↓
   ┌── 干活(内环 ReAct)──┐
   │  每个 checkpoint:      │
   │   work_alive(card, run_id)     # 还活着吗?alive=False ⇒ 被撤销/改计划 ⇒ **停手**
   │   有跨界发现?work_report(card, 'discovery', crosses=…, suggest_role=…, run_id=run_id)
   └───────────────────────┘
   ↓
work_signal(card, result, summary, expected_run_id=run_id)   # 3. 带 run_id;过期则被守卫弹回(stale)。桥据此做原生 complete
#   result  = 一行交付结论(PR/产出),给人扫看板
#   summary = 写给下游子卡的交接 —— 子卡读到的上游信息**只有这一段**,别写"做完了"
```

**为什么带 run_id**:计划在飞时会变。你认领拿到的 `run_id`,在 `work_signal`/`work_report`/`work_alive` 全程带着。一旦这张卡被 **cancel/改计划/reclaim**,run 关闭——你的完成信号会被 Hermes 的 run-id 守卫**原子弹回**(board 不会记入过期工作),你的 `work_alive` 会返回 `alive=False`(该停手了)。**这就是异步外包的一致性,接的是 Hermes 已解的机制。**

## 表 A — 你每个状态变化 → 去哪(内环侧契约)

| 你遇到 | crosses | 怎么做 | 调什么 |
|---|---|---|---|
| 卡内推进(第 k 步) | none | 内环私有,别写 | —(过程,可丢) |
| 卡级 checkpoint | none | 留痕 + 查存活 | `work_report` / `work_alive` |
| 新需求·**本卡 scope 内** | none | **直接做** | —(别上报) |
| 新需求·**需别的角色/手** | role | 报给 Hermes 编排 | `work_report 'discovery' suggest_role=… run_id=…` |
| 新需求·**跨项目/repo** | project | 报给 Hermes 编排 | `work_report 'discovery' target_project=… run_id=…` |
| 撞 blocker(缺凭证/等他卡) | * | 上报 | `work_report 'blocked' run_id=…` |
| 真干不下去(缺东西/要人选方向) | * | **停,问创始人** | `work_signal 'block'`(桥做原生 block) |
| `work_alive` 返回 alive=False | — | **立即停手**(被撤销/改计划) | —(你的完成反正会被弹) |
| 完成 | — | 收尾 | `work_signal(expected_run_id=run_id)`(桥做原生 complete) |
| 失败 | — | 上报 | `work_report 'fail' run_id=…` |

**一句话规则:** `crosses==none` 留内环;`crosses≥role` 才 `work_report 'discovery'`(交 Hermes 路由,**不是你建卡**);真干不下去才 `work_signal 'block'`;全程带 `run_id`;checkpoint 查 `work_alive`。

`crosses` 阶梯:`none`(本卡内)< `scope` < `role`(需别角色)< `project`(跨项目)。

## 门的两分:就地门 vs 升级门(ADR 0020 — 重审批闭合在手)

交互面落手后,**多数审批就地在 CC 解决,别动不动绕大脑 webui**。判据:

| 门类 | 是什么 | 在哪审 | 怎么做 |
|---|---|---|---|
| **就地门** | 改文件 / 跑命令 / 本卡 scope 内的动作 | **CC 原生 permission 提示**(你正坐在手里) | 当场点,不上 board、不 `work_signal 'block'` |
| **升级门** | 跨角色 / 跨项目 / **计划提交**(`team_commit`)/ 需大脑或他人裁决 | board 的 block/审批队列(webui 仪表盘) | `work_signal 'block'`,交创始人在仪表盘看 |

**一句话:** 能在本卡内、用 CC 自己的权限闭合的 → 就地;跨出本卡/要落卡的 → 升级到 board。

> ⚠️ **「计划提交」这一格自 ADR 0089 起靠的是纪律,不再是机制。** 此前 `team_commit`
> 不在手面上,你**物理上**调不到;现在调得到了,这一格变成一条**你要自己守**的边界。
> 判据没变:**干着一张卡的时候不去拆另一张图。**(开新会话专门 `/work plan` 是另一回事,
> 那是发起,不是执行。)沿用 ADR 0038 的既定分工:wire 给能力,壳给纪律。

> **无风险审批门(2026-07-28)**:旧的「7 道永久硬门」已整体拆除。
> 执行层早在 2026-06-15 就删完(`governance_check`/`HARD_GATES`),剩下的注入文本也已删。
> 现在的保护只有结构性隔离(手拿不到 push 主干/钱/prod 凭证)+ 验证门(tests/CI 不绿不放行)。
> 历史设计见 [`research/hitl-governance.md`](research/hitl-governance.md)。

## 编排归 Hermes(不是某个 headless 环)

你 `work_report` 的 `discovery` 落进 **outbox**(`task_events`),**Hermes 读 board/digest 后决定**建什么卡、派给谁(它是唯一控制写者)。ADR 0008 那个 headless 自动 reconcile 外环**已退役**(ADR 0009);现在只剩确定性 `kanban_sweep`(reclaim 崩溃卡 + promote 依赖就绪,**零编排零 spawn**,座舱原语 :8932),供 Hermes 调用或 cron idle 跑。

## 撤销(cancel 通道,ADR 0010)

- **创始人/Hermes 撤销在飞的活** = `kanban_cancel(card)`(=archive,关 run;座舱原语 :8932)。板瞬间一致;你的晚到完成会被弹。
- **你(手)怎么知道被撤了** = 在 checkpoint 调 `work_alive(card, run_id)`,`alive=False` 就停手。**远程手 Hermes 杀不到进程,靠你自觉轮询自停**(浪费上限=你的 checkpoint 间隔)。

## 不变量
1. **Hermes 是 board 控制结构的唯一写者**;你只投 outbox 自陈事件(run-scoped)。
2. **在飞不可变**:不原地改在跑的卡;要变 = supersede(cancel/archive)+ Hermes 新建。
3. **一致性 = run-id 守卫**:`work_next` 拿 run_id,`work_signal`/`work_report`/`work_alive` 全程带它,过期自动弹。
4. **Hermes 每轮从 board 刷新**(`kanban_digest`),不信对话记忆里的旧看板。
