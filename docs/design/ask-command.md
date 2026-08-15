---
doc: design
title: "/ask — 人→agent 的编译前端:重建摩擦 · 四维可判定 · 产物是一份 agent prompt"
status: current
summary: "落地之前推敲一个想法：先读 Project Intent 判断是否符合项目内部 larger picture，再以业务 Goal、WorkItem、Memory、repo 补证据；枚举隐含前提并按返工代价排分歧点。主产物是 agent prompt，只有会改变决策的内容才进入；Ask 零存储。视角维分自己换/召集两档，议事面 `/ask discuss` 同步跑、不落卡。"
canon: ask-command
adrs: ["0111", "0109", "0095", "0093", "0032"]
last_reconciled: "2026-08-11"
---

# `/ask`

> **本章 = `/ask` 这条命令的单一真相源。** 它在命令面里的位置(2×2)见
> [`command-surface.md`](command-surface.md);它的产物落哪见
> [`workitem-execution.md`](workitem-execution.md) §2.5;决策档在
> [ADR 0095](../adr/0095-context-compiler-ask-result-front-and-back-end.md)。

## 0. 它解决什么

**agent 无所不能,能在任何节点满足任何要求 —— 于是「这事能被做出来」不再是任何信号。**

过去坏点子被过滤靠**摩擦**:工程师会说"这跟上个月定的冲突"、"你确定要这个吗"。
摩擦是免费的合理性检验,而 agent 把它清零了。`/ask` 是把那道摩擦显式装回来。

它治的是四个问题里的 **1.1:落点 / 顺序 / 视角错 —— 也就是问错了问题。**

## 1. 为什么必须独立于 `/do`

**姿态对立。** `/ask` 是**拒绝服从、先质询**;`/do` 是**服从并放大**(spec 明写"不要低置信度
就先反问")。塞进同一命令只能二选一:要么每次 `/do` 都被拦一下(摩擦),要么让模型自己判断
该不该拦(= 靠自觉 = 必漏,与 ADR 0021 对 reflux 的判断同源)。

**触发时机也是两个:**「我有个想法但不确定它对不对」 ≠ 「我决定要做这个了」。

> 封顶法则不破:ADR 0093 守的是「不为**系统内部结构**开命令」(旧 `/team`/`/work` 暴露的
> `new/plan/items/enable` 才是反例)。`/ask` 是人的真实动作。

## 2. 四维,每一维都可判定

| 维 | **不**问什么 | 问 / 查什么 | 为什么 |
|---|---|---|---|
| **合理性** | "这想法好不好" | **在什么前提下成立** | 前者答案是意见(可敷衍),后者是命题(可查证、可被一句话打叉) |
| **时机** | 模型的观点 | **四张表的一次检索** | 这一维在 OC 是**可查的**,别人做不到 |
| **视角** | "请你唱反调" | **给不同约束、要求产出根本不同的方案**(§2.2 两档:自己换 / 召集) | 借 Ousterhout「Design It Twice」:第一个想法不太可能最好。约束差异是**结构性对抗**,不是表演性对抗 |
| **天花板** | "有什么风险" | **完美做成也解决不了什么** | 风险清单是通用废话;天花板具体,且直接决定值不值得做 —— 这是"搞错主次"最常见的现形方式 |

### 2.1 时机维的四张表(这一维不是意见,是检索)

| 查什么 | 从哪 |
|---|---|
| **Project 内部 larger picture**：accepted 意图/约束/决定、未决假设、冲突 | `project_intent_ask_context(project)` / `project-intent://{project}` |
| 落哪个领域、那个领域的注意力配额多少 | `goal/core/areas.yaml` |
| 挂哪个目标、horizon 还剩多久 | `goal/core/goals.yaml` |
| 属于推进次序的哪一阶段、现在第几阶段 | `docs/TODO.md` §推进次序 |
| 跟板上正在跑的什么撞车 | `recall_board` / `workitem_list` |
| 跟已定的设计冲突吗 | `docs/design/` 相关 canon |

**有冲突带出处说,没有就一个字不说。** `docs/TODO.md` 里「阶段 2 与配额错配相撞」那条,
就是本探针该自动喊的话 —— 而它当时是人肉发现的。

读取顺序固定为 **Project Intent（项目内部规范）→ Goal（业务上游）→ TODO / WorkItem /
design canon**。两层不能互相替代：Goal 回答为什么投入这个 Project；Project Intent 回答项目
内部当前往哪逼近。若图为空或存储端口未接，必须明说“Project Intent 尚未建立/不可用”再降级；
**缺失不是对当前 idea 的默许**。协议与生命周期见 [`project-intent.md`](project-intent.md)。

### 2.2 视角维的两档 —— 议事面收归 `/ask`([ADR 0111](../adr/0111-deliberation-synchronous-and-folded-into-ask.md))

视角维此前**只在文档里存在**:`ask.md` 的自我描述写着"视角对不对",六个步骤里却没有一步在做它,
Design It Twice 被压缩成文末出处里的一句"要有立场"。这一节补上,并给它一个执行面。

| 档 | 什么时候 | 怎么做 |
|---|---|---|
| **自己换** | 多数情况 | agent 自己再出 1–2 个换了约束的方案,对比后给推荐并表明立场 |
| **召集** | 返工代价高、或本来就是多方权衡 | **`/ask discuss`**:多个真 profile 就它辩一轮,产「共识 · 分歧 · 建议」 |

**`team_discuss` 由此收归 `/ask` 的一个面,不再是独立命令。** 判据(ADR 0093 封顶法则):
召集几个角色辩一个题是**人的真实动作**,不是系统内部结构 —— 与 `/learn` 一个入口分管多个落点
同一形状。因此它也不要求用户背:自然语言("让架构和安全辩一辩")进同一个面。

**为什么召集档不被"并行独立提案"取代**:并行提案就是"自己换"那一档。召集的增量在
**互相看得见** —— 一个角色的理由能被另一个当场反驳,产出的是**被检验过的分歧**,
而不是两份互不相干的意见。两档因此不是冗余,是深度不同。

#### 同步化:循环留下,卡退役

议事历史上是**异步**的(建 `skills=[discuss]` 议事卡 → dispatcher → bridge → driver)。
**那个异步不是议事需要的**,是当年借 Hermes worker 生命周期(claim/heartbeat/reclaim)的代价。
`oc-discuss.py --question` 本来就是一条独立同步路径,`--card-worker` 只是 bridge 那条分支。

所以收归时**循环一轮没少,少的只是那张卡**:议事同步跑完、纪要回屏幕,
`/ask` 的**零存储不变式对议事面同样成立**。纪要要留下来走 `/learn` 或 `/do`。

> 连带后果:议事不再需要 bridge,而那是 bridge 最后一个非 Hermes-shim 的职责
> (`bridge.py` 的 skill 分流)。**`bridge.py` 已于 2026-08-11 删除**,见 [`execution-model.md`](execution-model.md) §2.b。

## 3. 四象限:补的是后两个

`team/core/skills/finding-unknowns.md`(源:Anthropic《Finding Your Unknowns》)已建立四象限,
但它自我限定为「参照型速查表,不是流程,不产生任何等待点」—— 等于靠人记得,**必漏**。
`/ask` 把后两象限提成固定环节:

| 象限 | 为什么现有方法无效 | 探针 |
|---|---|---|
| known knowns | — | `verbatim` 原样带走 |
| known unknowns | — | 逐个问,**只问会改变拆法的** |
| **unknown knowns**(说不出来,见了才认得) | 问等于白问 | 对最要紧的分歧点给 **2–4 个具体到能反应的落点** |
| **unknown unknowns**(没意识到的盲区) | 不可询问 | ① 枚举**被当成理所当然的前提**;② **对主线** |

**「对主线」是 unknown unknowns 最强的单一探针**:人在提出一个要求的那一刻,脑子里装的是
这个要求、不是整条主线,所以「我的要求跟我自己一直在建的东西矛盾」**在结构上就在视野之外**。
而这条主线在 OC 是可查的(§2.1)。

## 4. 交互纪律(借 Matt Pocock,MIT)

镜像在 `team/reference/mattpocock-skills/`。`learn-from-mattpocock-skills.md` 的沉淀日志
早把 `grilling` 标为 tier:0 候选却从未 promote —— 这里吸收它的**纪律**,不把 skill 装进货架
(它的价值在流程里,不在一张卡上)。

1. **一次只问一个问题,等回答再问下一个**(*"Asking multiple questions at once is bewildering"*)——
   直接治"人的带宽有限"。
2. **每个问题自带推荐答案**(*"For each question, provide your recommended answer"*)——
   与 `/do`「先给判断,判断错了用户一句话能推翻」同源。
3. **能查到的一律不问**(*"If a question can be answered by exploring the codebase, explore
   the codebase instead"*)—— 推广成:**能查声明层 / board / repo 的,不许问人**。
4. **分歧点带类型**(借 `decision-mapping`):**查 / 原型 / 追问 / 干活** —— 不只说"选 A 还是 B",
   还要说该用什么手段解。
5. **fog of war**:前沿之外故意留白,不一次画完整棵树(对抗 over-planning)。
6. **要有立场**(*"Be opinionated — the user wants a strong read, not a menu"*)。

**明确不借** `decision-mapping` 的 **map 文件 + 状态机 + 认领 + handoff** —— 那是一套完整的
   第二 Task authority,与 ADR 0112「Backlog Card/DAG + `oc.db` Run 是本地执行唯一 authority」正面冲突。
边界:分歧点多到一次解不完 → 那就是一件活,`/do` 落 WorkItem 用 Backlog DAG 跑,**不另起 map**。

> `/ask` 与 `/do` 的交互形状**故意相反**:`/ask` 是 N 轮一问一答(它在收敛未知,每个答案都改变
> 下一个问题);`/do` 是一屏一点头(它在落地已定的东西)。这不是不一致。

## 5. 主产物 = 给 agent 的 prompt

**不是一份质询报告。** 骨架固定:

```
主线定位      它服务哪条判据 · 遇到岔路往哪偏
原话          <verbatim,一字不改,定界>
关注点        done-when / not-this / 前提
已定 vs 待定   哪些已拍板(别自作主张改)· 哪些你有裁量权
黑盒边界      明确不做什么 · 不用报什么
指针          主线正文不内联,给 repo:// / work:// / MCP Resource
```

**「已定 vs 待定」是防"埋头实现"的关键件**:agent 跑偏通常不是在你交代过的点上,
而是在**你自己都没意识到已经隐含决定了的点**上,它自己选了别的。

### 5.1 硬判准:放大 ≠ 变长

> **只有会改变这次某个决策的内容才进 prompt。** 相关但不改变任何决策的一律不进 ——
> 哪怕它是背景、是好知识、是"多知道点没坏处"。

这是 exception-first(给人:按"需不需要你动手"筛)在 agent 侧的**对偶算子 decision-first**。
它能执行的前提是决策先被枚举出来 —— 所以 `/ask` 的内部顺序是**先定出这次要定哪几件事,
再据此裁 context**,不是反过来。

给太多,agent 会在海量信息里捞不到最核心的意图(CLAUDE.md 原话)。长尾不内联,给指针。

## 6. 零存储

`/ask` **不建文件、不建决策地图、不建状态机、不落卡**。产物就在屏幕上。

需要活下去的只有**关注点三件**,由 `/do` 写进 WorkItem 的
`ask{verbatim, premises, not_this}` —— 那是 [`/result`](result-command.md) 后面逐条汇报的锚。
收尾恒为一行:`要继续吗?/do <改写后的一句话>`。

Project Intent 自身可以由独立治理流程持久存在，但 `/ask` **只读它**：不调用
`project_intent_*` mutation，不触发 Dream，不因本轮对话自动建节点。它最多输出一条待人工复核的
Intent proposal 建议；真正写入仍走 Brain MCP 的确认与 CAS。

## 关键不变量

- **零存储** —— 只有关注点三件经 `/do` 落 WorkItem;绝不建第二套任务地图。
  **议事面同样零存储**:同步跑、纪要回屏幕、不建议事卡。
- **`verbatim` 一字不改,且永不参与控制** —— 只作为文本进定界块,不参与路由/权限/拼路径。
- **一次一个问题,每问自带推荐答案。**
- **能查的不问。**
- **只有会改变某个决策的内容才进 agent prompt。**
- **不落卡、不建 WorkItem、不拆图** —— 那是 `/do`;用户说"直接做"就立刻转 `/do`,不坚持走完。
- **Project Intent 只读** —— Ask 不维护图；图缺失要显式降级，不能当成批准。

---
*维护:`/ask` 有新取舍就**就地更新本章 + 刷 `last_reconciled`**;命令 prompt 本体在
`distribution/entrypoints/specs/ask.md`，本章是它的设计依据，两者不许各说各的。*
