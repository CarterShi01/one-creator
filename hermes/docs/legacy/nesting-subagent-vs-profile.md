---
doc: reference
title: "嵌套与层级 — subagent vs profile / delegate vs Kanban"
status: external-package
summary: "subagent vs profile / delegate vs Kanban"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# 嵌套与层级 — subagent vs profile / delegate vs Kanban

> 固化几次讨论:① profile 能否嵌套调用 / 有没有"二级 profile";② subagent 是什么、与 profile 的区别;
> ③ skill 该绑在大脑(Hermes profile)还是执行手(Claude Code)。
> 事实按 **vendored `hermes-agent` 源码核实**(`vendor/hermes-agent/tools/delegate_tool.py`,绑当前钉版)
> + 一轮 deep-research(官方 docs + 社区,见 §6 出处)。
> 配套:[`orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md)(三轴/记忆心智模型)·
> [`role-team.md`](role-team.md)(角色机制调研)。

---

## 0. 一句话定调

> **profile = 持久的"身份本体"**(自己的家、记忆、凭证、账号,跨会话长期存在)。
> **subagent = 这个 profile 临时雇来干一件活的"进程内分身"**——借用本体的身份/资源,但对本体对话一无所知、
> 改不了本体的长期记忆,返回一份 summary 就消失。
> Hermes 有**两种嵌套**:进程内 `delegate_task`(出 subagent)、跨进程 Kanban(出另一个 profile)。

---

## 1. profile 能嵌套调用 profile 吗?有"二级 profile"吗?

**同步"profile 里调 profile"——不能。** 一个进程**只跑一个 profile**(`hermes -p X`),运行中无法在
profile A 的进程里再加载 profile B;profile 是进程启动时定死的身份。

**多级 profile 编排——能,但只能靠 Kanban**(异步、各自独立 OS 进程):

```
orchestrator-A (profile) ──kanban_create(assignee=orchestrator-B)──► orchestrator-B (profile)
   只路由不执行                                                          └─► architect / backend / qa (profile)
```
orchestrator-A 派卡给 orchestrator-B → dispatcher 起 B 的独立进程 → B 再拆卡派给 worker。
这就是"二级/N 级 profile",**但每级是独立进程、异步交接,不是函数调用栈。**

### 两种嵌套机制对照

| | 进程内 `delegate_task`(出 subagent) | 跨进程 Kanban(出另一个 profile) |
|---|---|---|
| 嵌套的是什么 | **subagent**(不是另一个 profile) | **真的另一个 profile** |
| 是不是"二级 profile" | ❌ 否——子共享当前 profile | ✅ 是——独立 home/记忆/凭证 |
| 同步/异步 | 同步(父阻塞等子返回) | 异步(派卡 → 起进程 → 交接) |
| 深度 | **默认 1 级**(父→子);可配到**最多 3**;嵌套要 `role='orchestrator'` | 不限(orchestrator 可派给 orchestrator,成树) |
| 并发 | 默认 **3** 个子 | 受 dispatcher / 资源约束 |

源码:`delegate_tool.py:133` `MAX_DEPTH = 1`(扁平默认:父 0→子 1,孙级被拒)·`:137` `_MAX_SPAWN_DEPTH_CAP = 3`
(可抬上限)·`:119–121` 嵌套委派须 `role='orchestrator'`(它才重新加回 `delegation` 工具)·
`:132` 默认并发 3。

---

## 2. subagent 是什么(源码事实)

`delegate_task` 在**同一个进程里**(线程池 worker)起一个 **child AIAgent 实例**(`delegate_tool.py:5`)。
每个 subagent 拿到:

- **全新对话**(无父历史)——context 隔离(`:10`)
- **自己的 task_id**(独立 terminal session、文件操作缓存)(`:11`)
- **受限工具集**(可配;**`memory` 被剥掉 → 不能写共享 MEMORY.md**)(`:49`)
- **聚焦系统提示**(由父塞进来的 goal + context 拼成)(`:13`)
- 父只看到"调用 + 最终 summary",**看不到中间推理**(`:15`)

而它**没有**自己的家/记忆/凭证——这些**沿用父 profile 的**(从父 agent spawn,用同一份
config.yaml/.env/home;cwd 也继承自父,`:653`)。model 可在单次调用覆盖(`:692`)。

---

## 3. profile vs subagent 逐维对照

| 维度 | **profile** | **subagent** |
|---|---|---|
| 本质 | 持久**身份**(一顶帽子) | 临时**worker**(进程内分身) |
| 生命周期 | 长期存在,跨会话累积 | **用完即焚**(返回 summary 即消失) |
| 进程 | 独立 OS 进程(`hermes -p X`) | **同进程**里的一个线程 |
| 身份/家 | 自带 home:SOUL/config/.env | **无**,借父 profile 的 |
| 记忆 | 自己的 memories/sessions,持久 | **无持久记忆**,且**禁止写 MEMORY.md** |
| 凭证/模型 | 自己的 API key、model 选择 | 沿用父的(model 可单次覆盖) |
| 上下文 | 完整会话历史 | **空白**,只有父显式塞的 goal/context |
| 工具 | profile 配的全套 | **受限子集**(剥掉 memory 等) |
| 怎么被拉起 | CLI 或 Kanban dispatcher 派活 | 父 agent 调 `delegate_task` |
| 协调 | 跨 profile 走 **Kanban**(异步交接) | 父**同步阻塞**等它返回 |

---

## 4. 比喻

- **profile = 一名正式员工**:有工位、自己的文件柜、账号、积累的经验,长期在岗。
- **subagent = 这名员工临时叫来的一个临时工**:用员工的工牌和资源干一件指定的活,但不知道员工脑子里别的事、
  不许动员工的档案,交一份总结就走人。

→ 正因为 subagent **共享父 profile 的身份/家/凭证、且不持久**,它只是"同一身份下的一个失忆并行分身",
不是"第二个身份"。这就是它**不算二级 profile** 的原因。

---

## 5. 怎么选(决策)

| 你要的 | 用什么 | 机制 |
|---|---|---|
| **另一个身份 / 记忆 / 凭证**参与 | **profile** | Kanban(独立进程、异步、可审计、扛重启、人可介入) |
| 同一身份下拆个**临时并行小任务**(调试/检索/分析) | **subagent** | `delegate_task`(进程内、同步、失忆、受限) |

官方分工原话:`delegate_task` 是"你这一轮里的短推理子任务";`kanban_create` 是"跨 agent、跨 API 轮次的持久交接"。
多层 delegate 记得:默认只下探 1 层,要多层须显式 `role='orchestrator'` + 抬 `max_spawn_depth`(最多 3),否则孙级被拒。

---

## 6. skill 绑在大脑还是执行手?

### 先纠认知:你有"两个脑",CC 不是哑手
执行手 Claude Code **本身就是带完整 skill 系统的子脑**(自己的 `.claude/skills`、plugins、subagents、hooks、CLAUDE.md)。
所以"skill 绑脑还是绑手"不是"绑有记忆的 vs 绑哑执行器",而是**绑哪个脑**:Hermes 大脑(持久身份)还是 CC 执行子脑。
现状(`docs/claude-code.md`):Hermes 大脑用 bundled `claude-code` skill 把编码派给 CC,CC 在 `/workspace` 落地。

### 业界分界线(deep-research 综合)
> **怎么执行(方法论/流程/领域知识/工具)→ 绑手。 谁来/何时/要不要(路由、拆任务、选哪只手、排序、全局状态)→ 绑脑。**

最干净的证据 = **superpowers**:它整个是方法论(TDD、systematic-debugging、writing-plans、code-review),
作为可调用 skill 绑在手上,**不含任何路由逻辑**;一个 SessionStart hook("You have Superpowers")只负责强制手去查自己的方法论。
orchestrator-worker 框架同理:"专业化靠 worker 的差异化工具集",编排者只路由。

### 三层划分(落地)
| 层 | 放什么 | 物理位置 | 例 |
|---|---|---|---|
| **大脑(Hermes profile)** | 路由 + 编排 + "怎么驱动 CC" | `hermes-home/skills/` | SOUL 路由、`claude-code`、`kanban-orchestrator` |
| **手-全局(CC user 作用域)** | 可复用执行方法论,跨项目 | `hermes-home/claude-code/`(= CC 的 `CLAUDE_CONFIG_DIR`,agent+webui 共享) | **superpowers**(TDD/debug/plan/review) |
| **手-项目(repo 内 `.claude/`)** | 项目专属执行 skill/配置 | `oc-hands-workspace/<proj>/.claude/` | 项目专属 skill、`.mcp.json`、项目 CLAUDE.md |

CC skill 作用域优先级(官方):**enterprise > 个人(user)> 项目**;plugin skill 带命名空间不冲突(settings 则相反:project > user)。

> ⚠️ 当前 `subagent-driven-development` 放在**大脑** `hermes-home/skills/software-development/`——它是**纯方法论,按原则应下沉到手**
> (或直接被 superpowers plugin 取代,它本就含该 skill)。

### "有状态的手"为什么不爆炸
别造 N 个手变体。**一个 CC,能力 = 作用域解析出的并集**,靠四件事避免组合爆炸:
1. 能力全是**声明式文件**(SKILL.md / plugin.json / .mcp.json),不是预编译变体;
2. **项目能力绑 repo**(committed `.claude/`)→ 能力是 `cwd` 的函数,不是常驻变体;
3. **懒加载**:skill 正文只在调用时加载(描述仅占 ~1% 上下文)→ 一手可挂海量潜伏 skill;
4. **优先级合并**:任一"配置好的手" = (user)⊕(项目)⊕(plugin)的并集 → **M+N 个配置(加法),不是 M×N 个变体**。

→ "同一只手很多状态"是设计本意;关键让状态**声明式 + 作用域化**。与"两层记忆 / profile 只管身份 / 切 workspace 换目录"同构。

### 怎么定义"具备 superpowers 的 CC"
superpowers 是个 **CC plugin**(经 marketplace 装),装进哪个作用域,哪个范围的手就"有 superpowers":
```bash
/plugin marketplace add obra/superpowers-marketplace
/plugin install superpowers@superpowers-marketplace      # 或 claude plugin install 在 headless 容器里
```
- 装到 `hermes-home/claude-code`(user 作用域)→ **两只手(agent+webui)全体获得**(共享该 config 目录)。
- 真正"使能"的是它的 **SessionStart hook**(注入"You have Superpowers" + 指向 `using-superpowers`)→ 逼 CC 默认"先 plan/TDD 再写"。
- ⚠️ 你的坑(`hermes-claude-code-pitfalls.md`):CC 经 Hermes terminal 必须 `--allowedTools`、**别用** `--dangerously-skip-permissions`;装好后**务必验证** hook/skill 在该约束下能跑。

### 决策建议
1. **superpowers → 装到手(CC)user 作用域**(`hermes-home/claude-code`),不塞进 Hermes profile。
2. **现有 `subagent-driven-development` 从大脑下沉到手**(或被 superpowers 取代)。
3. **大脑只留路由 + 编排 + claude-code 驱动 skill**;**项目专属方法论 → repo 的 `.claude/`**(= capability 清单 `skills[]` 的落点)。
4. glue-only:全程"装开源 plugin + 配作用域",零自研。

---

## 附:源码出处

`vendor/hermes-agent/tools/delegate_tool.py` —— `:5`(subagent=child AIAgent,隔离 context/工具/terminal)·
`:10`(fresh conversation)·`:11`(own task_id)·`:13`(focused prompt)·`:15`(父只见 summary)·
`:49`(`memory` 在阻断集,不能写 MEMORY.md)·`:132`(默认并发 3)·`:133`(`MAX_DEPTH=1`)·
`:137`(深度上限 cap=3)·`:119–121`(嵌套委派须 `role='orchestrator'`)·`:653`(cwd 继承父)·`:692`(model 可单次覆盖)。

§6 出处(brain-vs-hand):CC skills/作用域 [code.claude.com/docs/en/skills](https://code.claude.com/docs/en/skills) ·
plugins [.../discover-plugins](https://code.claude.com/docs/en/discover-plugins) · settings 优先级 [.../settings](https://code.claude.com/docs/en/settings) ·
superpowers [github.com/obra/superpowers](https://github.com/obra/superpowers) + [marketplace](https://github.com/obra/superpowers-marketplace) + [作者](https://blog.fsck.com/2025/10/09/superpowers/) ·
orchestrator-worker [Arize](https://arize.com/blog/orchestrator-worker-agents-a-practical-comparison-of-common-agent-frameworks/) ·
反面警示(别过度拆) Cognition [Don't Build Multi-Agents](https://cognition.ai/blog/dont-build-multi-agents)。
