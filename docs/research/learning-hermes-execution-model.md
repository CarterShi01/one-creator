> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 Hermes 执行模型学习回顾;「组织图≠指挥链」现状已写进 team-roster。

# 学习篇 · Hermes 工作原理(一个脑 · 成本路由 · ReAct 默认 · 看板是 opt-in 委派层)

> 读 `vendor/hermes-agent` 源码得到的权威结论(2026-06-11),用来**纠正几个常见误解**,并锚定
> **OC 在它之上怎么做**(结论:小侵入、最大复用原生)。每条都带 file:line,可自行核。

---

## 一、Hermes 的设计初衷:**无人值守的自动 agent 工厂**

Hermes 不是"一个聊天大脑",它的本设计野心是 **autonomous agent OS**——**你丢一个粗目标,系统自己跑完,全程不用你盯每一步**。那条自动流水线:

```
你丢一句话想法 → [Triage 列]
   ↓ specify(辅助 LLM 自动填成 spec:目标/方案/验收)   hermes_cli/kanban_specify.py
   ↓ decompose(辅助 LLM 自动拆成子卡 + 按 roster 路由)  hermes_cli/kanban_decompose.py
   ↓ dispatcher 自动 promote → 自动 spawn worker 执行     gateway/run.py(watcher)
   ↓ 完成 → notifier 推回你                              gateway/run.py:5105
```

**Triage 列 = 捕获入口**:不用想清楚就先扔进来,辅助 LLM 自动 specify/decompose。整条**全自动、可无人值守**——这是它的灵魂。

---

## 二、**一个推理主脑 + 把副任务按成本路由**(不是"一群独立大脑")

`agent/auxiliary_client.py:1` 一句定调:**"Shared auxiliary client router for side tasks."**

- **默认(auto)**:副任务(压缩 / 视觉 / 网页抽取 / 会话搜索 / 拆解 / specify / 标题 / curator …)**用的就是主模型本身**(解析链第 1 步 = "User's main provider + main model",`auxiliary_client.py:8`)。
- **可选**:在 `config.yaml` 的 `auxiliary.<task>.provider/model` 显式钉某个副任务到**更便宜的模型**(`auxiliary_client.py:32`)→ 这就是**按拓扑节点做成本路由**。

> **澄清一个误解**:那 ~11 个 `auxiliary` 角色(vision/compression/decompose/specify/curator/approval…)**不是 11 个独立的大脑**;它们是**无状态、一次性的窄调用**,经一个**共享路由器**按成本分流。**只有一个推理主脑**;副任务默认也走它,配了才分到便宜模型。

**OC 现状**:`auxiliary` 全是 `provider: auto, model: ''` → 现在主脑和所有副任务**实际是同一个 ① 模型**(经 cli-proxy-api),还没做成本分层(留着以后按需钉)。

---

## 三、执行模型:**ReAct 是默认,看板/dispatcher 是 opt-in 的委派层**

`tools/kanban_tools.py:65-76` 写死:看板工具**只在**①`HERMES_KANBAN_TASK` 已设(dispatcher spawn 的 worker)**或** ② 当前 profile 的 `toolsets` 开了 `kanban` 时才出现。原话:**"Humans running `hermes chat` WITHOUT the kanban toolset see ZERO [kanban tools]."**

| | 默认:纯 ReAct(绝大多数对话) | opt-in:看板委派 |
|---|---|---|
| 触发 | 任何普通对话 | profile 开了 `kanban` toolset(如 cto)**且主动建卡** |
| 形态 | 一个脑 → 用 tool、边做边定下一步 → 回你 | `kanban_create`/`decompose` 把活铺成卡 → dispatcher 给 ready 卡 spawn 独立 worker |
| tool 调用 | **是 ReAct 的一步,≠ work** | 卡 = work(只有 `kanban_create` 才生成) |
| 看板 | **碰都不碰** | 才生成/使用 |

**什么时候编排脑才建卡(而不是自己 ReAct 做掉)?** 当活**需要委派**:拆成多角色并行 / 派给特定角色或手(尤其跨机、交互式人手)/ 寄存无人值守 / 多步带依赖要追踪。**能当场做完的,它直接 ReAct 做掉,不建卡。**

被 spawn 的 worker(`HERMES_KANBAN_TASK` 已设)只有 `complete/block/heartbeat` 生命周期工具,**没有**建卡/列板工具(`_check_kanban_orchestrator_mode`,`kanban_tools.py:79`)——它不该动别的卡。

---

## 四、系统里其实有**几条时序流**(不止"从 chat 一条")

- **交互 chat 流**:你 ↔ 一个脑的 ReAct 循环(+ 副任务按成本路由)。**这条确实从 chat 出发、是一个脑。**
- **dispatcher 流**:gateway 里一个**非-LLM 的轮询循环**,独立触发 decompose/specify + spawn worker。它不是脑,是个 Python loop。
- **worker 流**:每个被 spawn 的 worker = **另一个 agent 实例**(又一个一脑 ReAct 循环)。

→ "一个脑 + 成本路由副任务"在**单个 agent 实例内** 100% 成立;"只有一条时序流"在**交互路径**成立,但系统另有 dispatcher + worker 的**自治流**。

---

## 五、这对 OC 意味着什么(为什么"小侵入、复用原生"成立)

1. **OC 在把自治流收敛掉**:关 `dispatch_in_gateway`(后又为 bridge 受控重开)、no auto-spawn ③、③ 焊死(`cc.sh lock`)、执行改**人触发 bridge**。**一旦自治机器停掉,系统收敛成"单一 chat 流 + 人在环执行"**——正是 OC 想要的终态。

2. **OC 只侵入了"执行器"这一处**:把"自动 spawn ③ headless worker"换成"人触发的 ② 交互手(bridge,`hermes-patches/0001`)"。其余(看板生命周期 / run-id / 心跳 / notifier / 辅助 LLM 路由)**全照搬原生**。

3. **杂活层也基本复用,不自研**:
   - **memory 归纳**:`agent/background_review.py`(`run_agent.py:1334`)每轮自动 fork 辅助归纳 memory/skill → **OC 已在用,别造**。
   - **OC 专属杂活(proportionality 闸等)**:骑在 `agent/auxiliary_client.py` 上发一次性 ① 调用(就是被删的 think_tools 用过的那套基础设施),**不从零造 client**。
   - **governance**:`team_tools.governance_check` 是确定性规则(7 硬门,无 LLM);要语义细筛再叠 `approval` aux。

4. **执行分层的开关 = `handoff_roles`**:哪些 profile 上 bridge(人驱动)、哪些走 ① 自治 worker,是 team 建设要定的(`team/scripts/gen-handoff-roles.py` 从 roster `hand≠none` 派生,可裁剪)。**③ 焊死的只是订阅 CC headless;① 自治 worker 没被禁**,例行活可留给它。

---

# Part 2 — 团队/组织抽象,怎么落在 Hermes 上(2026-06-11 续)

> 前半是"Hermes 一个实例内部怎么跑";这半是"OC 的 team(组织架构)怎么映射到 Hermes 的轴上"。
> 结论一句话先放这:**一切执行者都抽象成一个 profile(职业);跨执行器的活 = 跨职业的交接 = 看板上的卡依赖。**

## 六、唯一抽象:一切执行者 = 一个 profile(职业 / soul)

人类组织几千年就这么分工:**任何事、任何技能集,都抽象到"一类专业工人"身上**。OC 直接套这个被历史压测过的模式:

- **profile = 一个职业 / 一个 soul**(前端、测试、安全开发……)。CC、Codex、① 原生 worker、你本人,都只是**这个职业坐的那张"椅子"(执行器)**。
- **物化(materialize)= 让这个职业"学会"它的技能包**:叶子职业学的是**手艺(skills)**;编排职业学的是**"拆解 + 手下花名册"**。学完就能接活。
- profile 是**状态隔离(身份/记忆/session),不是文件沙箱**(同 CLAUDE.md;真隔离靠 sandbox / cwd 纪律)。

## 七、Hermes 的四根**稠密正交**轴 + OC 的稀疏从哪来

Hermes 原生正交就四根:**profile(WHO)× 项目/workspace(操作对象)× 模型(按节点成本路由)× skill/tool(能力)**。

四轴**全稠密**的前提是:**执行器同质**——在原生 Hermes 里**没有第 5 根"执行器"轴**,因为 **执行器 ≡ profile × 模型**(一个 worker 就是"某 profile 跑某模型在某 workspace")。每个执行器都同一种东西,**永远物化、永远支持**。

→ OC 引入**异质执行器**(① 原生 worker / ② 外部交互 CC·Codex / 人驱动 bridge)后,才冒出"装没装、支不支持"的**稀疏矩阵**。**这是把 Hermes 内部 ReAct 环切断、插入人/外部手的必然代价**,不是抽象的 bug。

## 八、能力两类:tool(不挑椅子)vs skill(绑椅子);**正交性 = 标准化**

| | 是什么 | 谁能用 |
|---|---|---|
| **tool(MCP)** | 打电话叫的**外部服务台**(GitHub/飞书…),暗号全行业统一 | **谁都能打**——① worker / CC / Codex / 脑自己。执行器正交。 |
| **skill(SKILL.md)** | **长在某执行器脑子里的手艺**(会调浏览器、会编 iOS 包) | 只有装了的那个执行器会。**绑那张椅子**(标准未统一前)。 |

**关键原理:一个能力轴对执行器是否正交 = 它有没有骑在通用标准上。** MCP 已正交;skill 随 `SKILL.md`/agentskills 收敛后才正交。所以"skill 绑执行器"是**暂时**的,不是天性。

## 九、安装**以 profile 为单位** → 卡天然原子;跨执行器 = 跨职业交接

把一个 profile 的**全套 skill 整包装到一张椅子上** → 这张椅子就**完整长成这个职业、能独自干完它的卡**。于是:

- **"执行器"这根轴塌成"profile 坐哪张椅子"**;稀疏退化成一个简单函数 `profile → 它的椅子`。
- **唯一规矩(装机时查一次)**:椅子 E 能坐某 profile ⟺ E 装得下它的**全套手艺**;装不下的手艺 → 那门手艺不属于这个职业,该分给坐别处的另一个职业。
- **卡的原子性**:一张卡需要的所有 **skill 必须落在同一执行器**;否则**沿执行器的缝拆开**(= Hermes 原生 decompose + 依赖图)。**tool(MCP)不参与这道检查**(随便哪张卡都能打电话)。
- 所以**跨执行器的活 ≠ 被迫机械拆卡**,而是**天然的跨职业交接**(像"发版" = iOS 构建工程师@Codex → 测试工程师@CC,两张卡 + 一次交接)。

## 十、组织 = **两张图**(分层 + 运行拓扑都在看板里)

| | 是什么 | 在哪 | 反映 |
|---|---|---|---|
| **组织架构图** | 静态职业层级(CTO→安全 leader→安全开发) | team 声明 | **分层**(谁能拆给谁) |
| **执行依赖图** | 运行时真生成的卡 + 依赖 | 看板卡依赖图 | **运行拓扑**(谁交接谁、谁并行) |

分层体现在**卡树有多深**;拓扑体现在**依赖箭头**。

## 十一、编排门控:kanban 工具只给"编排脑";叶子被**硬性**锁成纯执行

`tools/kanban_tools.py:62-90` 两道门:
- **lifecycle 工具**(complete/block/heartbeat,`_check_kanban_mode`:62):`HERMES_KANBAN_TASK` 已设 **或** profile 开了 `kanban` toolset。
- **orchestrator 工具**(拆卡/分派/列板,`_check_kanban_orchestrator_mode`:79):**`if HERMES_KANBAN_TASK: return False`** —— **被 spawn 下去的工人一律拿不到拆卡权,哪怕它 profile 挂了 kanban。**

推论(直接关系到团队树):
- **整个组织真正在"拆"的脑只有一个 = 顶上那个没被 spawn 的 chat 编排脑**(配 decompose 辅助 LLM)。
- **团队树深度**:卡树**可任意深**(顶上脑反复拆,能铺 CTO→安全 leader→安全开发的三层卡树);**但默认没有"活的中层经理 agent 链"**——中层 = 组织图上的**子树标签 / 一段 scope**,它的拆解判断由 decompose 在那段 scope 下完成,**不是一个常驻的活 agent 在运行时再派**。
- 真要"活的递归中层"= 撬开 `HERMES_KANBAN_TASK→return False` 那道门 = **把多写者并发复杂度请回来**(违背"单一写者"转向),**非必要不做**。

## 十二、webui 切 profile = **开新对话**:上下文不带,看板/项目带 → 交接走看板

`static/panels.js:5353 / 5448` `switchToProfile()`:
```
sessionInProgress = 当前会话有消息 / 有活跃流 / 有 pending
if (sessionInProgress) { newSession(); toast("已切换,新对话") }  // 免得两 profile 串味
```
- **CTO 聊了一半,你切到安全 leader → 直接开一段全新会话**;session 按 profile 隔离(`sessions.js:56-57`,每个 profile 只看自己的 session)。**CTO 的聊天/推理过程,安全 leader 看不到。**
- **带过去的**:项目/workspace + **项目级看板**(板挂在项目上,不挂在聊天上)——CTO 拆的卡都在板上。**不带**:聊天上下文。

**→ 硬性纪律:CTO 拆活时,接手方需要知道的一切(为什么这么拆 / 验收 / 约束)必须写进卡里(描述/comment/metadata);留在聊天里的 = 一换帽子就丢。看板是 profile 之间唯一的交接总线。**
(手动切 profile = 你亲手当 profile 间路由器;自动 dispatch = dispatcher 当;两者都以看板为交接面。)

---

## 关键代码索引

| 主题 | 位置 |
|---|---|
| 副任务成本路由器(一个脑、可分流) | `agent/auxiliary_client.py:1-40` |
| 看板工具 gating(opt-in,普通 chat 零看板) | `tools/kanban_tools.py:65-76`、`:79`(orchestrator vs worker) |
| dispatcher 自治循环 + auto_decompose | `gateway/run.py`(watcher;`dispatch_in_gateway` 门控) |
| triage specify / decompose(辅助 LLM) | `hermes_cli/kanban_specify.py`、`hermes_cli/kanban_decompose.py` |
| memory 每轮自动归纳 | `agent/background_review.py`(`run_agent.py:1334`) |
| notifier(完成推回 chat,auto-subscribe on create) | `gateway/run.py:5105`、`:10171` |
| OC 的执行器侵入(handoff worker) | `hermes-patches/0001-kanban-handoff-worker.patch` |
| 编排 vs 叶子门控(spawn 工人硬性拿不到拆卡权) | `tools/kanban_tools.py:62`(lifecycle)、`:79-90`(orchestrator,`HERMES_KANBAN_TASK→return False`) |
| 切 profile = 开新对话(上下文不带) | `static/panels.js:5353`(sessionInProgress)、`:5448`(newSession) |
| session 按 profile 隔离 | `static/sessions.js:56-57` |

---

**一句话(Part 1)**:Hermes = **一个推理主脑 + 一个把副任务按成本路由的共享客户端**;默认就是**纯 ReAct**,**看板/dispatcher 是 opt-in 的委派层**(开了 kanban toolset 的编排 profile 主动建卡才启动),系统另有 dispatcher/worker 自治流。**OC 复用它的骨架与成本哲学,只把"执行器"从自治 ③ 换成人触发 ②(bridge),并在把自治流收敛成单一 chat 流 + 人在环。**

**一句话(Part 2)**:**一切执行者 = 一个 profile(职业);技能包以 profile 为单位整包物化到一张椅子(执行器)上,于是椅子完整长成这个职业、能独自干完它的卡**——"执行器"塌成"profile 坐哪张椅子"。**tool(MCP)不挑椅子、skill 绑椅子(正交=标准化);卡的所有 skill 必须同椅子,否则沿执行器缝拆开 = 跨职业交接 = 卡依赖。** 组织 = 静态组织架构图 + 看板执行依赖图两张图;**拆解集中在顶上一个编排脑(门控硬性禁止 spawn 工人再拆),树可任意深但无活的中层 agent 链;切 profile = 开新对话,交接只能走看板。**
