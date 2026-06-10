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

---

**一句话**:Hermes = **一个推理主脑 + 一个把副任务按成本路由的共享客户端**;默认就是**纯 ReAct**,**看板/dispatcher 是 opt-in 的委派层**(开了 kanban toolset 的编排 profile 主动建卡才启动),系统另有 dispatcher/worker 自治流。**OC 复用它的骨架与成本哲学,只把"执行器"从自治 ③ 换成人触发 ②(bridge),并在把自治流收敛成单一 chat 流 + 人在环。**
