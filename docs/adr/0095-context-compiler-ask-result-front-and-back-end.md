---
id: "0095"
title: "上下文编译器补齐编译列 —— /ask(人→agent 意图保真)与 /result(agent→人 理解翻译),关注点台账落 WorkItem"
status: accepted
date: 2026-08-06
deciders: [founder, architect]
tags: [architecture, command-surface, context, workitem, intent, comprehension, unknowns]
decision: "在 `/do` `/next` `/learn` `/brain` 之外新增两个用户命令,并把它们的产物落进 WorkItem 这一个 authority。① **`/ask <一句话>`** —— `/do` 之前的编译前端:对主线(area/goal/推进次序/board)做**可查的**冲突比对、枚举被当成理所当然的**前提**、按返工代价排出**分歧点**、给出**天花板**,最终产出两样东西:一屏给人过目的判断,以及一份**给 agent 的结构化 prompt**(丰富放大人的原始输入)。交互形状借 Matt Pocock `grilling`:**一次只问一个问题、每个问题自带推荐答案、能查到的一律不问**。② **`/result <card|workitem>`** —— `/do`/`/next` 之后的编译后端:以**人当初写下的关注点为轴**(不以 agent 做了什么为轴)汇报一张卡的结果,四态闭集 `met/shifted/broken/new`,其余一律黑盒。③ 两个命令的产物落 WorkItem 的两个新字段:`ask{verbatim,premises,not_this}`(原话与前提,`/do` 落卡时写)与 `ledger[]`(四态台账,`/result` 写)。④ `/next` 新增第 5 类注意力:**未 ack 的 `broken` 台账条目** —— 「你当初的一条判断被现实推翻了」。⑤ 台账条目必须 `ref` 引用意图里的既有条目,`verdict=new` 是唯一允许无锚的一档;孤儿条目 = 校验红。"
why: "OC 自称上下文编译器,但两个方向上真正的『编译』动作都不存在,只有落地与压缩:人→agent 只有 `/do`(把已定的意图落成结构),agent→人 只有 `/next`(把无界状态压成可决项)。缺的整整一列是**保真/翻译**。① 人→agent 侧:agent 能在任何节点满足任何要求,于是『这事能被做出来』不再是任何信号 —— 过去过滤坏点子靠的是摩擦,agent 把摩擦清零了,那道摩擦必须被显式重建。而『重建摩擦』与 `/do` 的『服从并放大』是**对立姿态**,塞进同一命令必然互相污染(要么每次都拦一下,要么让模型自己判断该不该拦=靠自觉=必漏),故必须独立。② agent→人 侧:链路上每一份摘要的接收者都是 agent(`work_signal.result` 给 bridge、Hermes `handoff_summary` 给下一张卡的 worker、board-feedback 给模型的下一轮 prompt),**一份都不是写给人的** —— 人现在是从 agent-to-agent 信道上偷听,听不懂是结构性的。MCP `annotations.audience` 早已登记在 context-plane §5 的『不自造清单』里,但从没用在回写上。③ 理解不是靠更好的摘要产生的,是靠**同一张表被反复更新**产生的:现在每张卡都在讲一个新故事,而不是在更新同一个故事。④ 关注点不能靠模型猜、不能靠人每次填、也不能用全局偏好档 —— 它在开工时人已经说过了,所以 `/ask` 与 `/result` 是同一根管子的两端:前者列出的关注点,就是后者逐条汇报的那张表。⑤ 意图是 OC 里唯一一份『被抄了第二遍却连第一份都不存在』的真相(一份在人脑里从未落盘,一份在 WorkItem 元数据里),这正是 verification-plane §1 那类『不产生任何信号的失效』,只能被结构消灭。context-plane §3.2 步①『意图 ─▶ spec 写下来(人审)』在设计里有、在 `/do` 里不存在,本 ADR 补上它 —— 且不新开存储:落 WorkItem store,一个 authority。"
design_refs: ["command-surface", "ask-command", "result-command", "context-plane", "workitem-execution"]
project: "one-creator"
superseded_by: null
depends_on: ["0081", "0084", "0085", "0086", "0093", "0094"]
related_to: ["0011", "0062", "0069", "0080", "0089", "0091", "0051", "0046"]
kanban: ""
---

# 0095. 上下文编译器补齐编译列 —— `/ask` 与 `/result`

> **一句话(Y-statement)**:在「OC 自称上下文编译器,却只有落地(`/do`)与压缩(`/next`)、没有任何
> 保真/翻译动作」的 context 下,面对「人→agent 会问错问题、agent→人 看得懂却理解不了」这两个
> 对称缺口,我们决定**补齐编译列:`/ask` 编译人的输入给 agent、`/result` 编译卡的结果给人,
> 两者共用一张落在 WorkItem 里的关注点表**;放弃「把质询塞进 `/do`」与「另建一套 decision map
> 状态机」,以达成两个方向的裁剪同时变成可判定的,接受用户命令从 4 个增加到 6 个。

---

## 1. 缺的是哪一格

|  | **编译**(保真 · 翻译) | **收敛**(压缩 · 落地) |
|---|---|---|
| **人 → agent** | **`/ask`** 放大原始输入,意图保真 | `/do` 落成 WorkItem + DAG |
| **agent → 人** | **`/result`** 翻译成人听得懂的边界 | `/next` 压成可决项 |

这不是命令从 4 涨到 6,是**这张 2×2 原来只填了收敛那一列**。`/learn`(回流)与 `/brain`(问脑)
是横切,不进本表。

**四个问题的账**(创始人 2026-08-06 的原始拆分):

| 方向 | 问题 | 解 | 状态 |
|---|---|---|---|
| agent→人 | 2.1 人的带宽有限 | `/next` · cockpit · exception-first | 已满 |
| agent→人 | **2.2 人的理解力/知识面有限** | **`/result`** | 本 ADR |
| 人→agent | **1.1 落点/顺序/视角错(问错了问题)** | **`/ask`** | 本 ADR |
| 人→agent | 1.2 输入到理解的信息熵 | team 切细 + 严格 instruction | 已较满 |

## 2. 为什么 `/ask` 必须独立于 `/do`

**agent 无所不能,能在任何节点满足任何要求 —— 于是「这事能被做出来」不再是任何信号。**
过去坏点子被过滤靠摩擦(工程师会说"这跟上个月定的冲突"、"你确定要这个吗"),摩擦是免费的
合理性检验,agent 把它清零了。那道摩擦必须人工重建。

而重建摩擦的姿态是**拒绝服从、先质询**,`/do` 的姿态是**服从并放大**(spec 明写"不要低置信度
就先反问")。两个姿态在同一命令里只能二选一:要么每次 `/do` 都被拦一下(摩擦),要么让模型
自己判断该不该拦(= 靠自觉 = 必漏,与 ADR 0021 对 reflux 的判断同源)。

触发时机也确实是两个:**「我有个想法但不确定它对不对」** ≠ **「我决定要做这个了」**。

> **封顶法则不破**:ADR 0093 的封顶守的是「不为系统内部结构开命令」(旧 `/team`/`/work` 暴露的是
> new/plan/items/enable 这类后台分层)。`/ask` 与 `/result` 都是人的真实动作,不是内部结构。

## 3. `/ask` 的四维,以及为什么它们可判定

| 维 | 不问什么 | 问/查什么 | 为什么 |
|---|---|---|---|
| **合理性** | "这个想法好不好" | **在什么前提下成立** | 前者答案是意见(可敷衍),后者是命题(可查证、可被一句话打叉) |
| **时机** | 模型的观点 | **四张表的一次检索**:`goal/core/areas.yaml`(配额)· `goals.yaml`(horizon)· `docs/TODO.md` §推进次序 · `recall_board`(撞车) | 这一维在 OC 是**可查的**,别人做不了。`docs/TODO.md` 里「阶段 2 与配额错配相撞」那条就是本探针该自动喊的话,而它当时是人肉发现的 |
| **视角** | "请你唱反调" | **给不同约束、要求产出根本不同的方案** | 借 Ousterhout「Design It Twice」:第一个想法不太可能是最好的。约束差异是**结构性对抗**,不是表演性对抗 |
| **天花板** | "有什么风险" | **完美做成也解决不了什么** | 风险清单是通用废话;天花板具体,且直接决定值不值得做 —— 这是「搞错主次」最常见的现形方式 |

### 3.1 四象限:补的是后两个

`team/core/skills/finding-unknowns.md`(源:Anthropic《A Field Guide to Claude Fable —
Finding Your Unknowns》)已建立四象限,但它自我限定为「参照型速查表,不是流程,不产生任何等待点」
—— 等于靠人记得,**必漏**。本 ADR 把其中两条提成 `/ask` 的固定环节:

| 象限 | 为什么现有方法无效 | `/ask` 的探针 |
|---|---|---|
| known knowns | — | `verbatim` 原样带走 |
| known unknowns | — | 逐个问,**只问会改变拆法的** |
| **unknown knowns**(说不出来,见了才认得) | 问等于白问 | 对最要紧的分歧点给 **2–4 个具体到能反应的落点** |
| **unknown unknowns**(没意识到的盲区) | 不可询问 | ① 枚举**被当成理所当然的前提**;② **对主线** |

**「对主线」是 unknown unknowns 最强的单一探针**:人在提出一个要求的那一刻,脑子里装的是这个
要求、不是整条主线,所以「我的要求和我自己一直在建的东西矛盾」在结构上就在视野之外。而这条
主线在 OC 是可查的(§3 时机维那四张表 + `docs/design/` 的 canon)。

### 3.2 借 Matt Pocock,但只借该借的

镜像在 `team/reference/mattpocock-skills/`(MIT)。`learn-from-mattpocock-skills.md` 的沉淀日志
早已把 `grilling`/`grill-me` 标为 tier:0 候选,但从未 promote —— 本 ADR 把它的**纪律**吸收进
`/ask`,而不是把 skill 原样装进货架(它的价值在流程里,不在一张卡上)。

**借**:

1. **一次只问一个问题,等回答再问下一个**(原文:*"Asking multiple questions at once is
   bewildering"*)—— 直接治 2.1 带宽。
2. **每个问题自带推荐答案**(*"For each question, provide your recommended answer"*)——
   与 `/do` 的「先给判断,判断错了用户一句话能推翻」同源,收敛为一条全局纪律。
3. **能查到的一律不问**(*"If a question can be answered by exploring the codebase, explore the
   codebase instead"*)—— 推广成:**能查声明层/board/repo 的,不许问人**。
4. **沿设计树逐枝走,先解依赖** + `decision-mapping` 的**未决点四类型**(Research / Prototype /
   Grilling / Task)—— 分歧点不只说"选 A 还是 B",还要说**该用什么手段解**。
5. **fog of war**:前沿之外故意留空,不一次画完整棵树(对抗 over-planning)。
6. `DESIGN-IT-TWICE`:并行、**给每个方案不同的设计约束**、最后**必须给出自己的推荐且要有立场**
   (*"Be opinionated — the user wants a strong read, not a menu"*)。

**明确不借**:`decision-mapping` 的 **map 文件 + 状态机 + 认领 + handoff**。它是一套完整的
第二 Task authority(`Blocked by` 边、`Status: open/in-progress/resolved`、并发认领),
与 **ADR 0081「Hermes Kanban 是本地 Task/DAG/Run 的唯一 authority」正面冲突**。
边界:分歧点多到一次 `/ask` 解不完 → 那就是 `/do` 落 WorkItem、用 Hermes DAG 跑,**不另起 map**。

> `/ask` 与 `/do` 的交互形状**故意相反**,这不是不一致:`/ask` 是 N 轮一问一答(它在收敛未知,
> 每个答案都改变下一个问题);`/do` 是一屏一点头(它在落地已定的东西)。

### 3.3 主产物 = 给 agent 的 prompt,且放大 ≠ 变长

`/ask` 的**主交付物是一份结构化的 agent prompt**,不是一份质询报告。硬判准:

> **只有会改变这次某个决策的内容才进 prompt。相关但不改变任何决策的一律不进** ——
> 哪怕它是背景、是好知识、是"多知道点没坏处"。

这是 exception-first(给人:按"需不需要你动手"筛)在 agent 侧的对偶算子 **decision-first**。
它能执行的前提是决策先被枚举出来,所以 `/ask` 的内部顺序是**先定出这次要定哪几件事,再据此裁
context**,不是反过来。长尾不内联,给 `repo://` / MCP Resource 指针(短 IR + 可寻址长尾,
与「大脑当索引不是仓库」同一条律)。

## 4. `/result`:理解不是更好的摘要,是同一张表被反复更新

### 4.1 病灶

链路上每一份摘要的**接收者**:

| 摘要 | 接收者 |
|---|---|
| `work_signal(done, result)` | bridge / 下游卡 |
| Hermes `handoff_summary` | 下一张卡的 worker(原话:*"what a fresh worker will read with no other context"*)|
| `work_report(discovery)` | 看板 / 别的活 |
| board-feedback hook | **模型的下一轮 prompt** |

**一份都不是写给人的。** 人现在读到的一切都是从 agent-to-agent 信道上偷听来的。
筛选(2.1)做到极致,输出仍然是**一串互不相关的原子事实**:读完 20 条 done,你知道发生了 20 件事,
但心里那张图没有前进一格。

### 4.2 四态闭集

```
met      ✓  这条成立了(一句人话 + 证据指针)      静默累积
shifted  ⚠  还成立,但代价/形状变了               信息量最高;/next 时展开
broken   ✗  被现实推翻了                          必须打断人 → /next 第 5 类
new      ＋  干活中冒出来、当初没想到的关注点      静默累积;收单时重点看
```

其余一切 = 黑盒,不汇报(要看去 cockpit / Hermes WebUI)。

- **闭集**与 cockpit 放行四动作同纪律:**读第二次就不必再读格式**,全部认知带宽留给内容。
- **`broken` 是 `/next` 目前完全没有的一类注意力**:现有四类都是"要你动手",这一类是
  **"你当初的一条判断被推翻了"** —— 它不要你动手,它要你**改主意**。这是 1.1 那个病(问错问题)
  在执行期唯一的现形机会,也是 `/ask` 与 `/result` 真正闭环的地方。
- **`new` 与 `/ask` 的前提清单成对**:事前列前提必然列漏,漏的那些会在这里浮上来。

### 4.3 "听得懂"靠词汇约束,不靠祈使

> **台账每一条的主语必须是人当初写下的那条的原词;agent 只能在后面补"因为/代价是"。**

```
✗  重构了 auth middleware,抽出 TokenVerifier,新增 3 个测试
✓  「登录不能变慢」 ✓ 仍成立 — 实测多 4ms(你给的上限 50ms)
```

**黑盒授权是靠"只准用你的词"实现的,不是靠"讲简单点"。** 且它**部分可机检**:
台账条目必须 `ref` 引用意图里的既有条目,孤儿条目(既不锚定也没标 `new`)→ 红。

## 5. 落哪 —— 一个 authority,不抄第二份

| 产物 | 落点 | 谁写 |
|---|---|---|
| 人的原话 `verbatim` | `workitem.ask.verbatim` | `/do` 落卡时(`/ask` 自身**零存储**) |
| 前提 `premises` | `workitem.ask.premises[]` | 同上 |
| 反例 `not_this` | `workitem.ask.not_this[]` | 同上 |
| 四态判定 | `workitem.ledger[]` | `/result`,经 `workitem_ledger` |

**`/ask` 不落盘**:给 agent 的 prompt 就在屏幕上,人接着敲 `/do`。需要活下去的只有关注点清单,
由 `/do` 写进 WorkItem。两个新命令都**不新建 store、不新建生命周期**。

**为什么是 WorkItem store 而不是 `docs/work/<unit>/spec.md`**:context-plane §3.2 步①说"写下来",
但没说必须是文件。WorkItem store 已经是这件活元数据的 authority,而大脑对项目 repo
**只读**(`docker-compose.yml` 把工作区以 `/workspace:ro` 挂进 brain-mcp,见
`workitem_service.context_state` 的注释)—— 落文件就必须由手侧另跑一个物化脚本,
且立刻产生两份可漂移的真相。**落 store = 一份。** 文件那份要的时候由 store 生成。

### 5.1 `ref` 的锚定空间

台账条目的 `ref` 是**类型化指针**:`success:<i>` / `constraint:<i>` / `premise:<i>` /
`not_this:<i>` / `new`。校验:索引必须在对应数组范围内;`verdict == "new"` ⟺ `ref == "new"`。

> **已接受的代价**:数组重排会让既有 `ref` 指错。缓解是校验器兜住越界,且重排是一次
> **业务编辑**(`workitem_update`),人做的时候看得见台账。不做稳定 id,因为那要求把
> `success_criteria` 从 `array[string]` 改成 `array[object]`,会打断存量数据、`_root_body()`
> 渲染与 `resolve_plan_target()` 的占位草案 —— 代价远大于收益。

### 5.2 `workitem_ledger` 为什么可以在手面

判据接在既有链后(0011 失明 → 0041 只读咨询 → 0084 intake vs 变更 → 0089 规划在执行路径之外
→ 非顺利路径 W1 的创建/撤销对称):**台账是报告,不是变更**。它不改范围、不改验收标准、
不改执行图,只记录"你当初那条现在怎样了";而 `broken` 只会**提高**人的介入,不会降低。
`ack` 同样在手面,因为人是在 `/next` 里读到它的 —— 让人为了 ack 一条自己刚读到的东西去换面,
正是非顺利路径 W1 要消灭的摩擦。

## 6. 后果

**好**

- 两个方向的裁剪同时变成可判定的:给人的 = 只有需要你定的;给 agent 的 = 只有会改变这些决定的。
- `context-plane` §3.2 步①(意图→写下来)第一次真的发生。
- 顺手补上第⑤步「收单汇总」缺失的输入源:此前模型只能重读全部卡,现在读 `shifted` + `new` 两档。
- `finding-unknowns` 与 `grilling` 从「靠人记得的速查表」变成流程里的固定环节。

**坏 / 代价**

- 用户命令 4 → 6。已按 §2 论证不破封顶,但这是真实增量。
- **`not_this` / `premises` 会被敷衍**(填成"不做无关的事")。无结构解 —— 与 context-plane §3.3
  已承认的同类问题一致(硬门必然逼出敷衍的 `none`)。校验只能查**存在性**,查不了质量;
  质量靠人那一眼。缓解:反例比正例更容易被人一眼看出不对,这正是它有效的原因。
- `/ask` 的多轮一问一答比一屏预演慢。这是刻意的(它在收敛未知),但用户在赶时间时会跳过它。
- `ref` 索引漂移(§5.1)。
- `/next` 第 5 类靠 `workitem_list` 客户端过滤,未新增读端点 —— WorkItem 多到一定量要另建索引。

**后续动作**

- 落 `docs/briefs/context-compiler-ask-result-spec-and-plan.md`(实施规格)。
- 更新 `docs/design/command-surface.md`(2×2 与两命令)、`context-plane.md`(步①落点)、
  `workitem-execution.md`(两个新字段)。
- `/result` v2(随 `work_signal` 自动写台账)与 `/ask` 的 `profile_ask` 白名单扩容,
  按 brief 的分阶段走,不在本 ADR 一次做完。
- **(同日追加,创始人裁定)WorkItem Context 目录改为建活即物化,且从 manifest 生成。**
  判据变了:`spec`/`plan`/`acceptance` 装的是**这件活自身的基本定义**(要做什么/怎么做/什么算做完),
  建 WorkItem 那一刻已经是已知信息 —— 它们**不是**溢出;真正由溢出驱动的只有 `reports/`。
  故 `/do` 第 9 步落卡后直接跑 `create-workitem-context.py --from-json`,
  由 manifest 生成 `OC:GEN` 块(原话 / 成功判据 / 反例 / 前提+约束 / 验收表),人只写推不出来的几节。
  这同时消掉本 ADR §6 承认的**三份验收标准重叠**:spec §4/§5 与 acceptance §2 现在都是
  `success_criteria` / `ask.not_this` 的**派生**,`--check` 守漂移(验证面第①档)。
  存量 104 件 active WorkItem **不回填**(无功能影响;要补时 `--backfill` 是一条命令)。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`。
