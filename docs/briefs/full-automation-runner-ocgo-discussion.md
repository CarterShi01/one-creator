# 全自动化 runner(`ocgo`)—— 讨论稿

> **状态:** discussion-only —— **本文不含实施计划,不要照它动手。**
> 它记录一次架构讨论的中间结论与未决问题,供继续推敲。定稿后再拆实施计划与 ADR。
> **2026-08-06 收口:** 本文的 CLI-first/四级阶梯讨论已被
> [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md) 与
> [`ocgo-runner-spec-and-plan.md`](ocgo-runner-spec-and-plan.md) 取代。新的裁定是
> ACP-first、Hermes 先行、OC 只做 ACP live run ↔ Kanban Task glue;不要再按本文旧方向实现。
>
> **⏸ 排期:本轮不做**(创始人裁定 2026-08-04)。理由是使用形态尚未稳定,现在推等于
> 提前固化机制;与 `docs/TODO.md` 里「per-project token 探头」那条同性质 ——
> 是以后要考虑的事,不是今天。台账入口见
> [`docs/TODO.md`](../TODO.md) §完全自动化的架构机制。
>
> **本文讨论的是【架构自动化机制】,不是【执行体/hand 分布】。** 后者(`hand: hermes` 14 个
> vs `claude-code` 23 个)只是表象;真问题是整条链路怎么在无人干预下自我推进 ——
> 谁触发下一步、失败怎么退、人在哪几个点必须介入。
>
> **目标形态:** 整个流程无人值守跑完,**期间只需要创始人做关键决策**。
> 这是使用层面的终极目标,不可能一蹴而就 —— 本文的核心贡献是把它拆成**四个可以各自停下来用**
> 的阶段,以及指出第一步根本不需要碰任何厂商条款。

---

## 1. 先把约束搞清楚:执行体与计费通道

> **这一节放在最前面,因为它决定后面所有讨论的难度等级。**

### 1.1 仓库内两处说法冲突,必须核实

| 来源 | 说法 |
|---|---|
| `docs/design/1-citizens/workitem.md:51` | headless `claude -p` 被 `cc.sh lock` —— **「封号红线」** |
| `team/materialize/compile/cc/cc.sh:2-15` | 「headless `claude -p`, **which bills the capped Agent-SDK credit pool**」;`lock` 是 **compliance-independent**,作用是「**no credential => no spend, period**」 |

`cc.sh` 本体通篇讲的是 **spend / credit pool**,它是一把**预算闸**。
而设计文档把它描述成**合规红线**。

**这个差别对决策关系极大:** 如果真正的约束是**成本**而不是**封禁**,
L3 就从"不敢做"降级为"要算预算" —— 完全是两个难度。

**待办:以厂商当前条款为准核实一次,并把结论回灌进 `execution-model.md`。**
(撰写本文时的知识有截止日期,条款会变动,**不应把本文的任何表述当作合规结论**。)

### 1.2 风险不在 `ocgo`,在它调什么

`ocgo` 本身是**用户自己的进程**,通过 MCP 跟 brain-mcp 说话,与 `buildkite-agent` 同类。
单看它:轮询队列、认领卡、回报状态 —— **不牵涉任何厂商。**

真正的分岔在**它用什么执行 LLM 工作**:

| 执行方式 | 计费通道 | 判断 |
|---|---|---|
| 驱动交互式 CC 的 TUI(模拟按键/终端) | 订阅 | ❌ **最危险** —— 自动化一个给人用的客户端 |
| `claude -p` headless | Agent-SDK 额度池(按 `cc.sh`) | ⚠️ 是**花钱**问题,见 §1.1 |
| **Claude Agent SDK + API key** | API 计费 | ✅ 厂商为程序化场景提供的入口 |
| `codex exec` | 按 OpenAI 对应条款 | 需自行核对 |

> **通则(既是合规答案也是工程答案):不要自动化"给人用的交互客户端",
> 要用厂商为程序化场景提供的入口。**
> 交互式 TUI 本来也不是稳定接口 —— 拿它当 API,条款风险之外还有天天被 UI 变更打断的工程风险。

### 1.3 最实际的结论:第一步根本不碰 CC/Codex

roster 实际分布(2026-08-04 核实,40 个角色):

```
claude-code 23  ·  hermes 14  ·  codex 3
```

`hand: hermes` 的 14 个是:
team-consult · team-discuss · cto · oc-cockpit · oc-revolution · info-interaction-officer ·
ambient-officer · personal-assistant · team-builder · workflow-builder · infra-manager ·
project-learner · notebook-gardener · notebook-synthesizer

**全是治理 / 思考 / 编排 / 内容角色,几乎都不写代码,爆炸半径天然小。**
它们跑在 Hermes 自己的模型配置上(按 `cc.sh` 的说法是 LKEAP,`~free`)。

> **`ocgo` 的第一版只执行 `hand: hermes` 的卡:零厂商条款暴露、近零成本、无需沙箱。**

这条路径能在**完全没有风险**的前提下把整个 runner 循环跑通 ——
轮询、认领、执行、心跳、回报、取消全部真实验证。等这套稳了,再决定要不要放进写代码的角色;
那时面对的只剩沙箱和预算两个问题,而不是四个问题一起上。

⚠️ 顺带:`execution-model.md:51` 说「roster 叶子角色全 `hand: claude-code`,
只 cto/team-consult/team-discuss 是 `hand: none`」—— **这条也是陈的**
(实际 14 个 `hand: hermes`,且字段值不叫 `none`)。它会让人严重低估 L3 的可达性,建议一并修。

---

## 2. 一处需要更正的判断:`spawn_fn` 不触达手侧

讨论中一度认为「给 `spawn_fn` 加第三个分支」就能让 CC/Codex 自动干活。**这是错的**,记录在此免得后来者再走一遍。

`bridge.py` 头注释写得很清楚:

> It is **NOT an LLM agent** — it's a cheap, non-LLM process that holds the card's NATIVE run open
> **while a human does the work in interactive ②**, then completes it natively.

而 `spawn_bridge`(`bridge.py:197`)做的是:

```python
subprocess.Popen([sys.executable, os.path.abspath(__file__)], env=env, ...)
```

**它起的是 bridge.py 自己,在 dispatcher 所在的那台机器(核心机)上。**
干三件事:占住 run、每 120s 心跳、发一条飞书叫人,然后轮询 OUTBOX 等人干完。

| 判断 | 结论 |
|---|---|
| 可以给 `spawn_fn` 加分支,在**核心机上**起无人值守进程,协议全复用 | ✅ 仍然成立 |
| 那会让"你的 CC/Codex"跑起来 | ❌ **错** —— 那是核心机上的**新执行体**,与你手上的交互式会话无关(不同机器、不同登录态、不同 cwd) |

**所以"我的 CC/Codex 怎么常驻并检测有没有新 work"是另一个架构问题,`spawn_fn` 不解决它。**

---

## 3. 拓扑:pull(已定)

| | A. Push(核心机起进程) | **B. Pull(手侧常驻轮询)** |
|---|---|---|
| 谁发起 | dispatcher `spawn_fn` | 手侧 daemon 主动轮询 |
| 跑在哪 | 核心机 | **用户自己的机器** |
| 登录态 / cwd / MCP | 要在核心机重建 | **本来就对** |
| 跨机 | 做不到 | **天然支持**(Windows 开发机也能领) |
| 新增件 | 一个分支 | 一个常驻件 |

**已定:走 B。**

业界几乎所有任务系统都是这个形状:

- **GitHub Actions self-hosted runner** —— daemon 注册 → long-poll → 领取 → 执行 → 回报;可 ephemeral(干一单就退)
- **Buildkite agent** —— `buildkite-agent start`,最简形态,一个二进制
- **Temporal worker** —— 最贴的一个:**worker 是无状态轮询器,全部状态在 server**,正是 OC 的形状(Hermes 持状态,手无状态)
- **Celery worker** —— 经典款

---

## 4. 关键洞察:runner 协议已经有了,而且**人就是现在的 runner**

看当前执行环(`/next`)的动作序列:

| 人在 CC 里做的 | runner 语义 |
|---|---|
| `work_next` → 拿卡 + `run_id` | poll & claim |
| 起 subagent 干活 | execute |
| `work_signal(run_id, done)` | report |
| `work_alive(run_id)` 轮询 | heartbeat / cancel check |

**这是一个标准 runner 循环,只不过驱动它的是人的手。**

所以全自动化**不需要新协议**,只需要三样:① 一个循环 ② 一个无头 agent 干第 2 步 ③ 一个沙箱。

### 4.1 `ocgo` 的定位:不是第五个 slash 命令

姊妹篇确立的四命令封顶法(`team/core/commands/README.md`)针对的是 **CC 内的 slash 命令面**。
而 `ocgo` 按它要干的事看,**是跑在用户机器上的常驻 runner CLI**:

```bash
ocgo start --project one-creator --role dev   # 同 buildkite-agent start
ocgo status
ocgo stop
```

它不进 CC 命令面,**因此不破封顶法**。

漂亮的对称:

> **`/next` = 人当 runner,手动跑一圈。`ocgo` = 机器当 runner,自动跑循环。**
> **`/do` 只负责把一句意图变成图与活,不参与这一圈执行协议。**

这也意味着 **`ocgo` 不需要任何新后端** —— 它是现有那几个 MCP 工具的另一个客户端。

---

## 5. 四级阶梯(每级都能独立停下来用)

| 级 | `ocgo` 干什么 | 人干什么 | 新增风险 |
|---|---|---|---|
| **0** | 只轮询 + 桌面通知 | 全部执行 | 零 |
| **1** | 轮询 + **准备好上下文**(拉卡、开 session、注入 context) | 敲回车开始 | 零 |
| **2** | 执行 `hand: hermes` 类的卡(治理/内容/编排) | 只看结果 | 低(不写代码) |
| **3** | 执行写代码的卡,**撞到声明的升级条件就停下来问** | 只做关键决策 | 需要真沙箱 |

**第 1 级被严重低估。** 它零风险,却砍掉了真实使用里最大的摩擦 ——
"我知道有活,但要切窗口、找项目、敲命令、等上下文加载"。
很多人以为要跳到第 3 级才有价值,其实第 1 级就能天天用。

第 1 级还顺手解决了姊妹篇 §6 的停摆问题:常驻 daemon 天然知道"有几张卡在等你、等了多久"。

---

## 6. "只做关键决策"要落成机制

这是第 3 级的核心。业界做法是**声明式升级门**:

- GitHub Actions:`environment: production` → 必须人工 approve
- Temporal:human-in-the-loop activity,workflow 停在那等 signal
- Claude Code 自己:permission mode —— 撞到策略外就问

> **判据:升级条件必须是声明的,不是临场判断的。**

否则 runner 只有两种坏结局:**什么都问**(等于没自动化)或**什么都不问**(危险)。

落点是卡上的字段或 WorkItem 的自治档位 —— 跟姊妹篇 §3 那根档位是**同一个东西**。
**三份文档不是三个项目,是一件事的三个面。**

### 6.1 沙箱是第 3 级的真门槛

CLAUDE.md 已经警告过:

> profile 是**状态隔离,不是文件系统沙箱**(它不阻止 agent 访问目录外;MCP 还可能跨界泄漏),
> 真隔离靠 sandbox / terminal.cwd 纪律或独立实例。

无人值守 runner 会**改代码**。没有真沙箱就让它自治跑,爆炸半径是整个盘。

**OpenHands 的结构值得参考** —— 它把 agent loop 与沙箱 runtime 切开,是这个问题的成熟答案。

---

## 7. 未决问题(继续讨论)

1. **§1.1 的冲突怎么裁?** headless 到底是预算问题还是合规问题?
   核实结论直接决定第 3 级用哪条计费通道。
2. **`ocgo` 装在哪、怎么分发?** 它是 `kind:command` 之外的新资源类型吗?
   还是走 `resources.yaml` 的既有 kind?
3. **多机同时跑 `ocgo` 怎么办?** 一个人两台机器都起了 daemon —— `work_lease`(卡级建议性锁)
   够不够?它自己说过"建议性锁挡不住任何事"。
4. **第 2 级的执行体到底是谁?** `hand: hermes` 的卡本来就该由 Hermes 原生 worker 跑
   (`_default_spawn` 起 `hermes -p <profile> chat`)—— 那 `ocgo` 在第 2 级是不是其实**什么都不用做**,
   只要把原生那条路唤醒?(`execution-model.md:51` 说它"当前几乎休眠"。)
   **这条如果成立,第 2 级的成本会比预估低一个数量级。**
5. **第 3 级的沙箱选型** —— 容器 / devcontainer / 独立实例?与 `oc-hands-workspace` 的挂载关系?
6. **升级门的表达式住在哪** —— WorkItem 字段?卡上的 skill?roster 上的角色属性?

---

## 8. 相关文档

- 姊妹篇:[`usage-depth-and-command-surface-spec-and-plan.md`](usage-depth-and-command-surface-spec-and-plan.md)(自治档位在那里定义)
- 姊妹篇:[`unhappy-path-and-surface-opening-spec-and-plan.md`](unhappy-path-and-surface-opening-spec-and-plan.md)(停摆升级、取消协议)
- 相关既有决策:ADR 0048(严格度随自治度 —— Mode A 的严格要求正是第 3 级的前置)
- 待修的陈述:`docs/design/1-citizens/workitem.md:51`(hand 分布 + 封号/预算定性)
