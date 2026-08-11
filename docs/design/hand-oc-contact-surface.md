---
doc: design
title: "手 ↔ OC 接触面 —— 渐进式暴露"
status: current
summary: "OC 对手的接触面按渐进式暴露组织:常驻只留入口,内容在需要时进入 context,给人看的状态走 statusline 而不塞进 agent context;MCP 薄面是清单收窄不是权限收窄"
adrs: ["0111", "0095", "0091", "0092", "0050", "0038", "0013"]
last_reconciled: "2026-08-08"
---

# 手 ↔ OC 接触面 —— 渐进式暴露

> **一句话**:OC 对手的全部接触面按**渐进式暴露**组织 —— 常驻只留**入口**,
> 一切内容在**被需要的那一刻**才进 context;给人看的东西**根本不进 agent 的 context**。
>
> 取代 [`docs/briefs/hand-materialization-surface-audit.md`](../briefs/hand-materialization-surface-audit.md) §9 的打补丁式提案。
> 审视过程、考古与实测证据仍见该 brief §1–§8。

**前置条件**(创始人 2026-08-07 设定):**用户已了解 OC 并会主动使用**。
故不需要在上下文里"引导"手或用户 —— OC 可以做到**被调用才存在**。

---

## 1. 两条规则

### 规则一:能问的,就别推

一样东西必须**推**,只有两种理由:

1. **手不知道去问**(不知道有张卡在等)
2. **问就晚了**(动作已经发生)

举不出这两条 → **pull**。

> 这是既有轴的另一半:**声明期的不推,运行期的才推。**
> roster / resources / 项目声明 / 纪律 = 声明期 = 手要用时自己查;
> 卡的状态 / 漂移 / 待裁决 = 运行期 = 有变化才推。

### 规则二:通道按接收者切,不按内容切

`CLAUDE.md` 第一性写着**两种分辨率**(人要"少"、agent 要"意图保真"),
但旧实现把**给人看的东西塞进了 agent 的 context** —— 「3 张卡等你 YES」是写给**人**的,
却挤在模型的上下文窗口里:既污染 agent,又逼人从 agent 的输出里偷听
(正是 [ADR 0095](../adr/0095-context-compiler-ask-result-front-and-back-end.md) 说的
"人在 agent-to-agent 信道上偷听")。

| 接收者 | 通道 | context 成本 |
|---|---|---:|
| **人** | **statusline**(当前完全空置,OC 从未使用) | **0** |
| **agent · 按需** | **command** | 仅调用那一刻 |
| **agent · 须先拦** | **PreToolUse 闸** | **0**(只 deny,不注入) |

---

## 2. 四层暴露

| 层 | 何时进 context | 放什么 | 预算 |
|---|---|---|---:|
| **L0 常驻** | 每会话 | **只有入口**:6 个 command 的 description + 极简 agent 名录 + 薄 MCP 面 + 项目一行 | **~1800 字** |
| **L1 命令体** | `/xxx` 被调用 | command 正文、**完整角色目录**(【交付物】/【不做】)、项目声明、纪律 | 按需 |
| **L2 任务体** | 真正干活 | 卡正文、执行史、相关记忆、WorkItem context | 按需 |
| **L3 人** | 随时 | statusline:待你 YES 的卡数、漂移告警 | **0** |

**L0 是唯一常驻的,它只回答"能问什么",不回答"答案是什么"。**

---

## 3. command 是唯一暴露口 —— 结构自带预算

若 command 是唯一入口,那 **6 行 description 就是 OC 的全部 API**。于是:

> **每加一个 command,常驻成本 +~50 字;不加,该能力等于不存在。**

成本与收益绑死在同一个决策上 —— 这比外挂的"字数硬闸"更可靠,因为它是**结构自带的**。

现有 6 个动词已覆盖 [ADR 0095](../adr/0095-context-compiler-ask-result-front-and-back-end.md) 的 2×2 加两个横切:

|  | 编译(保真·翻译) | 收敛(压缩·落地) |
|---|---|---|
| 人 → agent | `/ask` | `/do` |
| agent → 人 | `/result` | `/next` |

横切:`/learn`(回流)· `/brain`(问脑)。**大概率不需要第 7 个。**

---

## 4. 关键设计决定:agent 全装,但 description 压到最短

### 实测前提(2026-08-07,CC v2.1.223)

直接读本会话 claude 进程(pid 3256250)的 inotify 表:仅 **1 个 fd、6 个 inode**,
监视 `~/.claude`、`~/.claude/settings.json`、`<repo>/.claude`、`<repo>/.claude/settings.local.json` 等;
**`~/.claude/agents`(inode 1754604)与 `commands`(1754606)均不在其中**,且 inotify **不递归**。

> **→ watcher 未建立在 agents 目录上。官方文档描述的热重载在本环境未兑现。**
> 该测法绕开了"`Agent` 工具枚举是会话快照"这一干扰层,故结论可采信。

**推论**:[ADR 0038](../adr/0038-team-work-command-split-hire-expose-profile-local-squad.md) 的前提
(CC 不热重载)**成立**;[ADR 0050](../adr/0050-enable-unification-two-stage-materialize-and-runtime-gate.md)
的**阶段二运行期门对 profile 仍然必要** —— 它才是"改 squad 即时生效、零重启"的实现手段。

### 因此:不是"少装",而是"少描述"

早先"只装本项目 squad"的提案**会把阶段二的判据挪进阶段一**,正是 0050 修掉的错误的镜像 ——
后果是改 squad 就得重新物化 + 重启,丢掉零重启。**不采纳。**

真正的浪费在别处。官方文档:

> When Claude encounters a task that matches a subagent's **description**, it delegates to that subagent.

**description 是给「自动委派」用的。而 OC 从不用自动委派** —— 用户打 `/do`,`/do` 决定派谁。

> **这 1611 字买的是一个 OC 从不使用的功能。**

**方案**:

| | 现在 | 改后 |
|---|---|---|
| agent 文件 | 全装(23,重物化后 40) | **全装不变**(保零重启 + `tools:` 白名单) |
| `description` | 平均 70 字,含【交付物】/【不做】 | **压到 ~12 字**(`"OC 角色:后端实现"`) |
| 角色边界目录 | 常驻 | **移进 `/do` 正文**(L1) |
| 合计 | **1611** | **~280** |

**零功能损失。** 这就是渐进式暴露的范式:不砍功能,把信息挪到需要它的那一刻。

---

## 4a. A2 的判据:引用既有声明,不自造清单(2026-08-08 定稿)

### 走过的三条弯路(留下来当反面教材)

| 方法 | 结果 |
|---|---|
| ① 按**调用次数**定薄面 | ❌ `workitem_create` 在 753 条审计里**零调用**,但它是新活入口、`/ask` 产物的落点。频次分不出"确实不需要"与"这个窗口没触发";且调用数本身受限于"当初可不可见",用它决定未来可见性是**循环论证** |
| ② 按 **docstring 自我声明**推导 | ❌ 87 个里只有 **29** 个带标记。且规则有假阳性(`workitem_abandon` 里的"座舱专属"是在描述 `workitem_cancel`)、标记错位(`workitem_cancel` 自己零标记)、**粒度不对**(见下 `recall_board`) |
| ③ **去找已有的权威声明** | ✅ `brain-mcp/kernel/boundary/persona.py` `HAND_SURFACE` |

**教训**:问题从来不是"用哪个标准推导",是**没先找现成的权威源就开始自己造** —— 与 glue-only 同一条纪律。
凭判断猜出的 24 个 vs 权威 32 个,**错了 14 个(44% 偏差)**:漏掉整个 `agent_run_*`(7,`/brain` 起临时 Hermes run 要它)、
`kanban_unblock`、`team_roster`、`workitem_abandon`、`workitem_accept`;多给了 `kanban_card`/`squad_get`/`workitem_update`。

### 为什么 `HAND_SURFACE` 是对的源

它不是一份清单,是**一组带判据的具名常量的并集**(`READ_TEAM | HAND_WORKITEM_INTENTS | PLAN_INTENTS |
UNDO_INTENTS | HAND_ACCEPT_INTENTS | HAND_HITL_INTENTS | BRAIN_ASK_INTENTS`),且自带维护纪律:

> ⚠️ **不往这个字面量里塞裸串**(ADR 0084 ②):每一组放开都先有一个具名常量承载判据,
> 否则半年后没人分得清某个串是按哪条论证进来的。

旁边还有配套的 `DEMOTED`(从手面移出的降级原语)与专门的论证段。
> 其中"`team_discuss` 属议事只归座舱"那句**已于 2026-08-11 被 ADR 0111 改判**:
> 议事同步化(不建卡、不写 board)之后进了手面。`persona.py` 里那段辩护注释同批改写,
> 没有留"注释说 A、代码做 B"。

### ⚠️ 它今天已无强制力 —— 这恰恰说明 P6 补的是第三样东西

实测(2026-08-08,核心机):`kernel/boundary/surface.py::surface_for()` **无条件返回 `FULL_SURFACE`**、
`is_cockpit()` **恒真** —— 这是 [ADR 0091](../adr/0091-authentication-as-the-only-authorization-boundary.md) 的**正确实现**,不是 bug。
于是 `server.py` 里所有 `PERSONA.X <= _surface` 恒真,persona 的 frozenset 退化成**词汇**,闸已拆除。

三件事必须分清:

| 问题 | 谁负责 | 状态 |
|---|---|---|
| **权限**(能不能调) | 认证一道门(ADR 0091) | ✅ 已解决,非本设计范围 |
| **数据隔离**(能碰谁的行) | `brain-mcp/kernel/boundary/scope.py` 行级 fail-closed | ✅ 已解决,非本设计范围 |
| **上下文该列什么**(进不进 context) | **无人负责** | ⬅ **这就是 P6** |

**裁清单 ≠ 裁权限**(与 0091 §4 的 `denied → default` 一致):不列 ≠ 拒绝,手真要用照样调得到。
`HAND_SURFACE` 作为"手的工作循环功能上需要什么"的既有articulation,是 P6 最好的**起点**,
但 P6 要么把它**复活成 listing 声明**,要么明确接受它只是 advisory —— 不能假装它还在生效。

### ⚠️ 粒度问题:门控单位是「工具+参数」,不是「工具」

`recall_board` 一个工具里同时存在两种面(其 docstring 原文):

- `view='mine'`(默认)—— **手/座舱都可**
- `view='list'`/`'boards'`/`'digest'` —— **仅座舱**,且运行期真的 denied

而它是审计里**调用量第一**(167 次 / 22.2%)的工具,必须在薄面里。
**一份扁平的"哪些工具名进薄面"清单在语法上就表达不了这件事** —— 留它进来,
就连带留下 3 个座舱-only view 的描述文本。这是 A2 省不到底的真实原因,**待单独设计**。

---

## 5. 15 条落位

| 项 | 现状(字) | 去哪 | 改后 |
|---|---:|---|---:|
| A1 `CLAUDE.md` | 14432 | 常驻只留**托管块种子**(项目一行 + 指针);使命/ADR 摘要/跨机纪律/用户维度 → **L1 skill 按需读** | **~200** |
| A2 MCP 87 工具 | 2704 | **直接引用既有权威声明 `persona.HAND_SURFACE`(32 个)**,不自造第二份清单;其余 55 个管理面 → `/brain` 或 subagent inline。判据见 §4a | **1008** |
| A3 agent description | 1611 | 见 §4 | **~280** |
| A4 SessionStart 注入 | 1008 | 删【面身份】(ADR 0091 已退役)、删祈使句、删纪律;漂移 → **statusline** | **0** |
| A5 6 个 command | 317 | **不动** —— 它就是 L0 入口,本来就对 | **317** |
| A6 每轮注入 | 152 | 删(与 equip-init 重复) | **0** |
| B1 双写 library | — | 保留(门要读权威清单) | 0 |
| B2 squad-gate | — | **保留** —— 它同时管 profile/skill/mcp 三 kind(matcher 精确对应,非过宽) | 0 |
| B3 project-gate | — | 保留,评估与 B2 合一 | 0 |
| B4 `tools:` 白名单 | — | **保留**(ADR 0013,真安全属性);更正陈旧的 0012 引用 | 0 |
| B5 MCP 注册 | — | 保留 | 0 |
| B6 runner | — | 保留(ADR 0094 proposed,另议) | 0 |
| B7 漂移自检 | — | **保留但脱离 gate-B**,改投 statusline | 0 |
| B8 squad 缓存 | — | 保留 | 0 |
| B9 headless guard | — | **删**(计费前提已被 `cc.sh` 自己更正推翻;ADR 0092 superseded) | 0 |
| **合计** | **20224** | | **~1805** |

**省 91%,且无功能损失。**

> 📌 A2 从早期估的 ~310 修正为 **1008**(2026-08-08):那个估值建立在"手面留 ≈10 个工具"的
> 猜测上,而权威声明 `HAND_SURFACE` 是 **32** 个(判据见 §4a)。**按真实声明算比按目标倒推算重要** ——
> 合计因此从 ~1107 修正为 ~1805,省幅 94.5% → 91%。

---

## 6. 执行顺序(有硬约束)

1. **先压 description + 建 `/do` 角色目录**(L1)
2. **再改 projector**,把 §5 的落位写进 `apply.sh`
3. **最后才重跑 `--apply`**

> ⚠️ **不要先重跑 `--apply`**:roster 现有 40 个角色、已物化 23 个。
> 直接修漂移会让 agent 变 40 个,**A3 的税从 1611 涨到 ~2800(翻倍)**。

4. statusline 接线(B7 漂移 + 待 YES 卡数)
5. `CLAUDE.md` 切分 + 建托管块
6. MCP 薄面(需 brain-mcp 侧配合)

---

## 7. 与既有 ADR 的关系

| ADR | 关系 |
|---|---|
| **0050**(accepted) | **完全保留**。阶段一/阶段二不动;本设计只改"阶段一铺下去的东西描述多长" |
| **0038**(proposed) | 前提经实测**成立**;squad 模型保留 |
| **0013**(accepted) | `tools:` 白名单保留 |
| **0091**(accepted) | **兼容**。MCP 薄面是**清单**收窄,**不是权限**收窄 —— 不列 ≠ 拒绝。这正是 0091 §4 的 `denied → default` |
| **0095**(accepted) | 6 个动词即其 2×2 + 两横切;本设计是它在注入面上的执行 |
| **0092**(superseded) | B9 随之删除 |

---

## 8. 明确放弃的

- **开场零信息**,得自己起手 `/next` —— 前置条件(用户懂 OC)已排除此顾虑
- **例外的即时性从 context 移到 statusline** —— 人得瞄一眼状态栏
- **自动委派**(靠 description 匹配自动选 agent)—— OC 本就不用

---

## 9. 未决

- A1 四段转 skill 的**切分边界**(按 ADR 主题切?按任务类型切?)
- A2 薄面的**确切工具清单**(需真实调用分布数据)
- **codex 侧有没有等价于 command 的选择性暴露机制** —— 未验证。
  `team/reference/oh-my-codex/.../hooks.json` 暗示可能有。**这条决定"四层暴露"能否跨手成立。**
- statusline 的信息密度(放几项、多长)
