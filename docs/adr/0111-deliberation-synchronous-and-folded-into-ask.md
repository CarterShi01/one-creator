---
id: "0111"
title: "议事同步化并收归 /ask 的视角维:卡与异步退役,座舱专属边界按「是否占用队外注意力」重划"
status: accepted
date: 2026-08-11
decision: "① `team_discuss` 从**异步建卡**改为**同步跑完返回纪要**——议事循环一轮不少,退役的是那张 `skills=[discuss]` 议事卡、dispatcher 的 handoff 路由与 `oc-discuss --card-worker`。② 它由独立工具收归 **`/ask` 的视角维(⑤)的「召集」档**,与「自己换」档并列;`/ask` 的**零存储不变式对议事面同样成立**。③ 座舱专属边界重划:判据从「借别的 profile 的注意力 = 控制动作」收窄为「**是否在本次对话之外占用注意力**」——同步议事因此放开到手面,`profile_ask` 一并放开;异步、建卡、写 board 结构的一切仍座舱专属。"
why: "视角维(Design It Twice)此前只存在于文档:`ask-command.md` 自述四维含「视角对不对」,六个步骤里却没有一步在做它,Design It Twice 被压缩成文末出处的一句「要有立场」。而 `team_discuss` 恰好就是这一维的重档实现,却因为是独立命令而从不在推敲流程里被想起——两边的缺口是同一个。收归之后视角维有了执行面,议事也从「一条要单独记得的命令」变成推敲的自然一步。同步化不是为了省事:议事的异步**从来不是议事需要的**,是当年借 Hermes worker 生命周期(claim/heartbeat/reclaim)的代价,而 `oc-discuss.py --question` 本就是一条独立同步路径。ADR 0110 让 Hermes 不再是看板 authority 之后,那笔代价没有理由继续付。"
design_refs: ["ask-command", "control-plane", "execution-model", "hand-oc-contact-surface"]
superseded_by: null
deciders: [founder, architect]
tags: [architecture, command-surface, deliberation, persona, ask]
project: "one-creator"
depends_on: ["0032", "0095", "0110"]
related_to: ["0011", "0041", "0075", "0089", "0093"]
---

# 0111. 议事同步化并收归 `/ask` 的视角维

> **一句话(Y-statement)**:在「`/ask` 的视角维只写在文档里没有执行面,而 `team_discuss` 作为独立命令
> 从不在推敲时被想起」的 context 下,面对「两个缺口其实是同一个」,我们决定
> **把议事同步化并收归 `/ask` 的视角维,同时把座舱专属的判据从『借别的 profile 的注意力』
> 收窄成『是否在本次对话之外占用注意力』**;放弃「并行独立提案取代辩论」与「边界不动、手上降级」,
> 以达成视角维第一次真的发生、议事不再需要 bridge,接受一条被专门辩护过的边界被显式改写。

## 1. 收归:两个缺口是同一个

| | 缺口 |
|---|---|
| `/ask` | 设计文档 §2 列了四维,`ask.md` 的六步里**没有视角那一步**。第 8 行自述"视角对不对",步骤不兑现 |
| `team_discuss` | 是视角维的重档实现,但作为独立命令,**只有想起它的人才会用** |

合上之后:视角维分两档 —— **自己换**(agent 自己出 1–2 个换了约束的方案,多数情况够用)与
**召集**(`/ask discuss`,返工代价高或本来就是多方权衡时)。

**为什么召集档不被并行独立提案取代**(即:为什么不干脆退役议事):
并行提案就是"自己换"那一档。召集的增量在**互相看得见** —— 一个角色的理由能被另一个当场反驳,
产出的是**被检验过的分歧**,不是两份互不相干的意见。两档深度不同,不是冗余。

## 2. 同步化:循环留下,卡退役

议事历史上是异步的:`team_discuss` 建一张 `skills=[discuss]` 的卡 → dispatcher 按 `handoff_skill`
路由到 bridge → bridge 见 discuss skill → 起 `oc-discuss.py --card-worker` → 跑完 `K.complete` 回写。

**那个异步不是议事需要的。** 它是当年让外部执行复用 Hermes worker 生命周期
(claim / run-id / heartbeat / crash-detect / SIGKILL-cancel)的代价 —— 而 `discuss()` 本身是个
纯函数,docstring 逐字写着「只产出纪要(memo)+ transcript;**不写任何 board 结构**」,
`oc-discuss.py --question` 一直是一条独立同步路径。

ADR 0110 把看板 authority 从 Hermes 换走之后,这笔代价没有理由继续付。所以:
**循环一轮没少,少的只是那张卡。**

连带后果:议事是 `bridge.py` 最后一个**非 Hermes-shim** 的职责(skill 分流)。它没了之后,
bridge 只剩那层已被 ADR 0110 阶段 D 全部重建过的 shim(claim/run-id → `work_lease`;
heartbeat/reclaim → 租约 TTL;信号 → OUTBOX;complete 守卫 → `verify`),可以整体退役。

## 3. ★ 座舱专属边界:改的是判据,不是开个例外

这是本 ADR 唯一有争议的部分,必须写清楚 —— 因为被改的那条边界**被专门辩护过**。

`persona.py` 原话(`TEAM_INTENTS` 定义处):

> ADR 0089 把 `team_commit` 从本集移进了手面 —— **议事与规划不是一回事**:规划产出的是执行结构
> (可被单写者定序、可被 triage 门兜),议事召集的是**全队注意力**,没有任何判据支持顺手放开。
> `TEAM_INTENTS` 因此收缩为单元素集,**不是笔误**。

那条辩护在它成文时是对的。改它的理由不是"现在想放开了",是**被判据指向的那个东西变了**:

| | 旧形态(判据成立) | 新形态 |
|---|---|---|
| 谁承担 | 建卡 → 进板 → 占 dispatcher 与 worker 槽位 | 本次对话内跑完 |
| 何时结束 | 异步,人已经走开 | 同步,人就在等 |
| 留下什么 | 一张卡 + result + 回流 + 通知 | 屏幕上一份纪要 |
| 预算 | 队列外,不可见 | 本次对话的预算,可见可中止 |

**旧判据的实质是「异步占用队外注意力」,不是「借别的 profile 说话」。** 同步形态下,
召集三个角色辩四轮与手自己连着想四轮,对系统的**结构性影响完全相同**:都不写 board、
都不占 worker、都在人眼前花掉可见的预算。

所以判据收窄为一句:

> **是否在本次对话之外占用注意力。** 是 → 座舱专属;否 → 手面。

按这条,`profile_ask`(N=1、同步、不建卡)**一并放开** —— 它此前与 `team_discuss` 同在
`COCKPIT_ONLY`,而按新判据它从来就不该在那里。

**没有变的**:异步、建卡、写 board 结构、跨对话留痕的一切仍座舱专属。
`team_commit`(ADR 0089)的手面归属不变;单写者(ADR 0009)不破 —— 议事**一个字都不写后台**。

### 3.1 明确接受的代价

- **成本从队列挪到对话。** 一次召集 = chair 开场 + N 轮发言 + N 次终止判定 + 综合,
  十几次 profile 调用。它现在花在人眼前,人**看得见也能中止**;但手也因此能自己发起
  一次不便宜的调用。缓解:`/ask` 的 ⑤ 明写「这一步不是必做的」,且默认档是"自己换"。
- **失去异步**。想"扔出去待会儿看"的用法没有了。判据是:议事的产物是**推敲的输入**
  (回到 ⑥ 天花板、⑦ 两份输出),异步拿到纪要时推敲现场已经散了 —— 那正是它以前很少被用的原因。
- **一条被辩护过的边界被改写**。这是真实成本:下一个读 `persona.py` 的人会看到注释与实现不一致。
  故本 ADR 落地的同一次提交必须**改掉那段注释本身**,不留"注释说 A、代码做 B"。

## 4. 后果

**好**

- 视角维第一次真的发生(此前只在文档里)。
- 议事从"要单独记得的命令"变成推敲流程里的一档,**用不用由返工代价决定**,不由记性决定。
- bridge 失去最后一个非 shim 职责 → 可整体退役 → ADR 0110 的开关得以翻默认。
- `/ask` 零存储不变式**不破**:议事同步跑、纪要回屏幕,要留下走 `/learn` 或 `/do`。

**坏 / 代价**

- §3.1 三条。
- `/ask` 的面从 1 个变 2 个。按 ADR 0093 封顶法则**不破**:守的是「不为系统内部结构开命令」,
  而"召集几个角色辩一个题"是人的真实动作 —— 与 `/learn` 一个入口分管多个落点同形。
  且它不要求用户背:自然语言("让架构和安全辩一辩")进同一个面。

**后续动作**

- 改 `persona.py`:`TEAM_INTENTS` 与 `CONSULT` 移出 `COCKPIT_ONLY`,**连同那段辩护注释一起改写**。
- 改 `dispatch.py::team_discuss`:去 orchestrator 闸、改同步调 `discuss()` 返回纪要。
- 退 `oc-discuss.py --card-worker` 与 `bridge.py` 的 `DISCUSS_SKILL` 分流(随 bridge 退役)。
- 同步 `docs/design/`:`ask-command`(已改)· `control-plane` · `execution-model` ·
  `hand-oc-contact-surface`(后三者含"议事只归座舱"的原话)。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`。
