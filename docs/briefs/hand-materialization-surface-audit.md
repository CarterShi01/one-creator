# 手侧物化面审视 —— 纯净 CC vs apply 过 OC 的 CC，逐条考古与批判

> **状态**:审视中，**未下结论**。本文只做三件事:清点差异、考古出身、标出疑点。
> 每条给「当初为什么」+「今天的判据」,判决留给创始人。
> 起因:2026-08-07 会话中发现 hook 注入污染上下文,追查后发现问题远不止 hook。

---

## 0. 方法:对每条差异问同一组四问

| # | 问题 | 为什么这么问 |
|---|---|---|
| **Q1** | 它当初解决的问题**今天还在吗** | 前提消失了,机制会作为遗迹留下来,还在收租 |
| **Q2** | 它用的**机制对吗** | 恒定纪律该进 CLAUDE.md,不该每轮 hook 喷 |
| **Q3** | 成本**落在谁头上** | 上下文税 / 延迟 / 认知负担,三种账不同 |
| **Q4** | 有没有**更便宜的等价实现** | glue-only 的自我约束 |

**判据状态取值**:`理由已消失` · `机制错位` · `待实测` · `成立` · `存疑`

---

## 1. 全景:15 条差异

### A. Context 侧 —— 每轮常驻,开场烧掉 **20072 字**

| # | 差异 | 量(字) | 占比 | 出身 | ADR 状态 |
|---|---|---:|---:|---|---|
| A1 | 项目 `CLAUDE.md` | **14432** | 72% | 项目自带,无闸 | — |
| A2 | brain-mcp **87 个工具** | 2704 | 13% | ADR 0004/0007;P1 用户级注册 | 0007 **superseded→0016** |
| A3 | 23 个 subagent 的 description | 1611 | 8% | ADR 0038/0039 全加载 | **proposed(从未 accepted)** |
| A4 | SessionStart hook 注入 | 1008 | 5% | ADR 0008/0013 + capability-projection | 0013 accepted |
| A5 | 6 个 `/command` description | 317 | 2% | flat-artifact-kinds | — |
| A6 | UserPromptSubmit 注入 | ≤152/15min | — | capability-projection Phase D | — |

> `/command` 正文合计 22814 字**懒加载**(仅调用时读)——**这是全套里唯一做对了分层的**。
> 对照 A1 的 14432 字无条件常驻。

### B. 环境侧 —— 不进 context,但改行为

| # | 差异 | 出身 | ADR 状态 |
|---|---|---|---|
| B1 | `agents/`(可见位) + `agents-library/`(权威清单) 双写 | ADR 0038 全加载 | **proposed** |
| B2 | PreToolUse `squad-gate`,matcher `Agent\|Task\|Skill\|mcp__.*` | ADR 0038 选 B | **proposed** |
| B3 | PreToolUse `project-gate` | 2026-08-06,无 ADR | 自述"非安全边界" |
| B4 | agent `tools:` 白名单,默认 `read_only` | ADR 0012 + 0013 | 0012 **superseded→0016** |
| B5 | brain-mcp 用户级常驻注册 | P1 | — |
| B6 | `~/.oc/runner/` 无条件铺 | ADR 0094 | **proposed** |
| B7 | 版本戳 + 开场漂移自检 | ADR 0013 | accepted |
| B8 | squad 缓存 + SessionStart 刷新 | ADR 0038 | **proposed** |
| B9 | `cc-headless-guard.sh` headless 默认关 | ADR 0092 | **superseded→0094** |

---

## 2. 硬发现:三条「理由已消失」

### ❶ A4 的【面身份】注入,注的是 ADR 0091 两天前刚退役的模型

`session-start.sh` 仍在注入:

```
【面身份】本会话 brain-mcp = thin 打工面(:8930):无 team_commit/squad 权威;
落卡/入脑类诉求如实告知用户去座舱或交 founder。
```

而 **ADR 0091(accepted, 2026-08-05)** 的决定②原文:

> 退役 `OC_MCP_PERSONA` 的 hand/orchestrator 双面:两个 brain-mcp 实例合并为一个、
> `gate/persona.py` 的 **32 个面闭集塌成一份工具清单**

0091 supersedes 0011,而 0011 正是这条注入的立论。**这不是"过时了",是"被正式判死后仍在注入"**——
且它注入的是**能力分级的错误信息**。`oc-cc.sh worker` 的 :8930 thin 面同源。

> 0091 §4 还给了正解:「手默认只看自己领的卡而非整板」应从 `denied` **降级为投影的默认视图**——
> 是上下文裁剪,不是权限。这恰好是本次重设计要的形状。

**Q1: 理由已消失。**

### ❷ B9 的计费前提被它自己的 header 推翻,ADR 也已 superseded

`cc-headless-guard.sh` 立论 = "`claude -p` 走独立限额池,故默认关"。
同目录 `cc.sh` 头部 **2026-08-05 自己更正**:

> BILLING NOTE CORRECTED 2026-08-05. … That change WAS announced (2026-05-14)
> but Anthropic **REVERSED it on 2026-06-15** … still draw from your subscription.

同时 ADR 0092 已 **superseded_by 0094**。**前提没了、ADR 死了、闸还在且默认关。**

**Q1: 理由已消失(双重)。**

### ❸ B4 的立论 ADR 0012 已被 0016 判为"自造抽象"

ADR **0016(accepted)** supersedes `["0007","0012","0014"]`,主旨是
*"删自造 team/eval 抽象,角色 = 原生 Hermes profile distribution"*。
`tool-policy.yaml` 的 header 同时引 0012(死)与 0013(活)。

⚠️ **但不能据此判死 B4**:ADR 0013 accepted 且独立承载"非对称最小授权"
(over-restrict 廉价可逆 / over-permission 有真损害)。**这条是引用陈旧,不是理由消失。**

**Q1: 成立(引用需更正)。**

---

## 3. 逐条四问

### A1 — 项目 CLAUDE.md(14432 字,72%)

- **Q1** 成立。项目常驻原则确实需要。
- **Q2** ⚠️ **机制错位**。它把四类内容压在一份无闸文件里:①使命/第一性(真常驻)②ADR 0081/0097 执行摘要(仅执行类任务需要)③跨机协作纪律(仅跨机任务需要)④用户维度规格(仅碰身份时需要)。
- **Q3** 上下文税,且是最大的一块——**比全部 hook 注入加起来大 14 倍**。
- **Q4** 待设计:常驻只留第一性 + 指针,其余走 skill/按需读。
- **判据**:`机制错位`。**优化优先级第一,却是唯一没人给它修闸的。**

> **本次审视最刺眼的错位**:团队给 1008 字的 hook 修了精巧的 gate-B(锚判据 · TTL 缓存 ·
> 板可达性 · 冷启动 baseline · fixture 测试),而 14432 字的 CLAUDE.md 一道闸都没有。

### A2 — brain-mcp 87 个工具

- **Q1** 成立(脑侧能力面必须在)。
- **Q2** 存疑。CRUD 同构簇密集:`cron_*` 9 · `team_*` 9 · `user_*` 8 · `workitem_*` 8 · `session_*` 5。
- **Q3** 名单态 2704 字 + **模型的选择负担**(87 选 1)。
- **Q4** 待实测:能否收成更少的动词面。这与 CLAUDE.md 自己写的"裁到核心意图最显著"是同一问题。
- **判据**:`存疑 · 待实测`。

### A3 / B1 / B2 / B8 — 全加载 + 运行期门(ADR 0038,**proposed**)

- **Q1** ⚠️ **待实测**。立论是"CC 不热重载 → 物理全装"。ADR 0038 定稿 2026-06-22,**该前提今天是否成立未复验**。
- **Q2** 存疑。先付 23 份 description 常驻税(1611 字),运行期再把不在 squad 的 **deny 掉**——**全付费,再拒绝大部分**。
- **Q3** 上下文税 1611 字 **+ 延迟**:B2 的 matcher 是 `Agent|Task|Skill|mcp__.*`,**每次 MCP 调用 fork 一个 python**。
- **Q4** 若 CC 已支持按会话物化 agents 目录,则 A3 可归零。
- **判据**:`待实测`。**这是全套里最贵的一条,而它的 ADR 从未 accepted。**

### A4 / A6 — hook 注入

- 详见 [§2❶](#-a4-的面身份注入注的是-adr-0091-两天前刚退役的模型) 与本文起因。
- **Q2 机制错位(三处)**:
  1. `report-back`(185 字)与 `equip-init`(206 字)是**恒定文本**,零新信息,却每次开场注入。
  2. `equip-suggest`(152 字)与 `equip-init` **说同一件事**,一个开场一个每 15 分钟——纯重复。
  3. `session-start` 结尾是**祈使句**("本会话开始先调 work_next…然后等我说 /next"),`additionalContext` 拼进用户发言,模型分不出哪句是人说的。**实测后果**:问 git tag 的会话被自动接上"现在看一下派给你的卡"。
- **Q3** 上下文税 + **意图稀释**(最贵的一种)。
- **判据**:`机制错位`。

> **闸的判据本身也错**:gate-B 问的是「板上有没有活卡」,不是「这轮 prompt 跟卡有没有关系」。
> 二者正交。板上 4 张活卡 → 闸全开 → 纯 git 问题照样被灌全套。

### A5 — `/command` 懒加载

- **判据**:`成立`。**全套唯一做对分层的**:description 317 字常驻,正文 22814 字按需读。**重设计的参照系。**

### B3 — project-gate

- **Q1** 成立(跨项目领卡是真事故)。
- **Q3** 自述"防误伤的闸,不是安全边界",却付每次调用一个 python 进程。
- **Q4** 待实测:能否并进 B2 一个门(两门 matcher 有重叠)。
- **判据**:`待实测`。

### B5 / B6 / B7

- **B5** `成立`。P1 让 plain `claude` 自带 OC,是真便利。
- **B6** `存疑`。ADR 0094 **proposed**;"装是无条件的、开不是"是个好原则,但装本身也有维护面。
- **B7** `成立`,**且此刻正在告警**:物化于 `d8949eb`,仓库现 `b32b746`。这条是有效信号的正例——**证明"只报真增量"的注入是有价值的**。

---

## 4. 物化漂移(与设计无关的实现缺陷)

projector 的收敛不完整,**两个方向同时漂移**:

| 现象 | 证据 |
|---|---|
| 手上有、settings 没接 | `~/.claude/hooks/oc-reflux-deposit.sh`(2026-08-06 03:47)是孤儿 |
| 声明层有、手上没装 | `compile/cc/hooks/equip-gap.sh` 未出现在 `~/.claude/hooks/` |

根因:`apply.sh` 的 prune 只清 `settings.json` 里的 `oc-*` 条目(第 148-151 行),**不清 `.sh` 文件本身**。

另有一处判据不一致:`board-feedback.sh` 的 `find_board()` **会上溯父目录**,而
`oc_project.oc_slug()` **不上溯**——两者注释都声称"同一份判据 DRY"。

---

## 5. 重设计的现成框架:ADR 0095(accepted, 2026-08-06)

**不必从零开始。** 0095 的 2×2 正是这次要用的坐标系:

|  | **编译**(保真·翻译) | **收敛**(压缩·落地) |
|---|---|---|
| **人 → agent** | `/ask` | `/do` |
| **agent → 人** | `/result` | `/next` |

更关键的是,**0095 的 `why` 已经把本次的病因写下来了**:

> 链路上每一份摘要的接收者都是 agent(`work_signal.result` 给 bridge、Hermes `handoff_summary`
> 给下一张卡的 worker、**`board-feedback` 给模型的下一轮 prompt**),**一份都不是写给人的**
> —— 人现在是从 agent-to-agent 信道上偷听,听不懂是结构性的。

**你昨天已经诊断过这个问题,只是当时的解落在 `/result`,没有回头改 hook 注入面。**

---

## 6. 待实测清单(下结论前必须验的)

1. ~~**CC 是否仍不热重载 subagent**~~ → **已实测,见 §8**
2. ~~**PreToolUse 门的真实延迟**~~ → **已实测:`squad_gate` 28ms/次、`project_gate` 26ms/次,
   而 python 解释器空启动本身就占 18ms。每次 MCP 调用叠 ~28ms —— **可忽略**。
   **更正**:先前把它列为"延迟成本"属夸大;B2/B3 的真实代价在**上下文税**,不在延迟。**
3. **CLAUDE.md 四类内容的实际命中率** —— 哪几段在真实会话里从未被用到
4. **87 个工具的实际调用分布** —— 哪些簇可以收口

---

## 8. 实测结果(2026-08-07,CC v2.1.223)

### 实测 ① 热重载:**新增 agent 不生效**(与官方文档矛盾)

| 项 | 值 |
|---|---|
| CC 版本 | **2.1.223**(watcher 特性已在:文档提到的 v2.1.198/212/219 均早于此) |
| 前置条件 | `~/.claude/agents/` **会话开始前已存在** → 文档的唯一例外**不适用** |
| 方法 | 会话中途写入合法 frontmatter 的 `oc-hotreload-probe.md`,分别在 **+30s** 与 **+90s** 调用 |
| 结果 | **两次均 `Agent type 'oc-hotreload-probe' not found`** |
| 关键佐证 | 两次报错列出的 `Available agents` **逐字相同**,均不含 probe → **注册表未刷新** |

官方文档([code.claude.com/docs/en/sub-agents](https://code.claude.com/docs/en/sub-agents))明确称应当生效:

> Claude Code watches `~/.claude/agents/` and `.claude/agents/`. When you **add or edit** a subagent
> file on disk … Claude Code detects the change **within a few seconds** and the next delegation uses
> the updated definition, **with no restart needed**.

文档给的两个例外(新建 `agents` 目录 / `--disable-slash-commands`)**本次都不成立**。
社区侧大量 issue 印证行为不一致:[#22050](https://github.com/anthropics/claude-code/issues/22050)、
[#23608](https://github.com/anthropics/claude-code/issues/23608)、
[#5738](https://github.com/anthropics/claude-code/issues/5738)、
[#6497](https://github.com/anthropics/claude-code/issues/6497)、
[#17127](https://github.com/anthropics/claude-code/issues/17127)、
[#28685](https://github.com/anthropics/claude-code/issues/28685)。

> ⚠️ **本实测的效力边界(2026-08-07 修正)**:probe **分辨不了**以下两种可能 ——
> ① watcher 未触发;② `Agent` 工具的 `subagent_type` **枚举是会话开始时的快照**(即使 CC 内部
> 注册表已刷新)。两者报错**完全相同**,且报错里的 `Available agents` 与主 agent 系统提示里的
> 清单**逐字一致** —— 这更像在测②。**故不足以推翻官方文档。**
>
> **裁定(创始人 2026-08-07):以官方文档为准 —— 热重载视为可用。**

**→ ADR 0038 的前提「CC 不热重载」判为 `已失效`。**

**但 A3 的结论在两种读法下都一样**(这是本条最稳的部分):

| 读法 | 推论 |
|---|---|
| 官方文档为准(**采纳**) | 前提已死 → 只装 squad、按需加 → 税直接归到 squad 规模 |
| 本次实测为准 | 前提成立,但项目级 `.claude/agents/` 仍能把税按项目收;且当前装的 23 个与要的 2 个**完全不相交** |

**两条路都判 `机制错位`。**

### 实测 ② 全加载 × squad 门的合成效果:**23 个 agent,0 个可用**

| 项 | 值 |
|---|---|
| `~/.claude/agents/` 已装 | **23** 个(= `agents-library/` 同集) |
| `.oc-squad/one-creator.json` 声明启用 | **2** 个:`oc-revolution`、`team-builder` |
| **交集(真正可用)** | **0** |
| 被 `squad-gate` 拒 | **23 / 23** |

实测证据(调 `mcp-canary`):

```
profile 'mcp-canary' 不在本项目 squad(用什么开什么)。
```

**→ 当前配置下,A3 的 1611 字上下文税换来 0 个可用 agent。**

### 实测 ③(原判断)根因:不是设计失效,是**物化漂移**

- `team/core/roster.yaml` 现有 **40** 个角色,`oc-revolution`(:264)与 `team-builder`(:288)**都在**
- 但 `--apply` 物化于 `d8949eb`,仓库现 `b32b746` → 只落了 23 个,squad 要的那 2 个**从未物化**

**这正是 B7 漂移自检要报的东西 —— 它是对的。**

> ⚠️ **但发现一处结构缺陷**:B7 的漂移告警**挂在 gate-B 后面**,而 gate-B 要求
> 「brain 可达 **且** 板上有活卡」。**brain 当前不可达 → 告警静默。**
> 于是「有价值的信号」与「噪音」共享同一道闸、同生共死 ——
> 系统正在带着一份错误的物化运行,而唯一会告诉你的那条提示被一起关掉了。

> ## ⚠️ 更正(2026-08-08,核心机 + brain-mcp 真连通后复测)
>
> **实测 ②③的"0 交集"结论是误诊,不是 bug。** 原因链:
>
> 1. `oc-revolution`、`team-builder` 在 roster 里的 `labels.hand` 是 **`hermes`**,不是 `claude-code`。
>    `apply.sh` 的物化循环有一行 `if not name or hand == "hermes": continue` —— 这两个角色**从设计上
>    就不该出现在 `agents-library/`**(ADR 0038:Hermes 原生角色天然无 CC agent 形态,同 `cto`/
>    `team-consult`/`team-discuss` 的处理)。它们没被物化 ≠ 漂移,是**正确行为**。
> 2. `squad-gate` 对它们的 `ALLOW` 判决理由是`「非 OC 管辖 → 放行」`(`squad_policy.decide` 第 2 条),
>    不是`「已在 squad → 放行」`。这个理由是**准确的**——CC 的 `Agent`/`Task` 工具压根不会以
>    `subagent_type=oc-revolution` 被调用(那是 Hermes 侧 kanban dispatch 用的),所以门判"不归我管"
>    是对的,不是漏判。
> 3. 真正该核对的是「roster 里 `hand≠hermes` 且 `project ∈ {*, one-creator}` 的角色,是否都物化了」。
>    **在核心机上、brain-mcp 修复连通后重新用改过的 projector 跑 `--apply`(`OC_PROJECT=one-creator`
>    显式指定,绕开 `active_slug` 解析),结果是 23 期望 / 23 已装 / 0 缺 / 0 多余。** 一个漂移都没有。
>
> **当时为什么会诊断错**:那次会话里 brain-mcp 确实不可达(`http://x:8932/mcp` ——`x` 是从未被替换
> 的占位主机名,`apply.sh` 的"尊重既有注册"逻辑把这个坏值原样保留了好几轮 `--apply`),
> 但"brain 不可达"和"squad 里两个角色 0 交集"是**两件不相关的事**被我在同一轮实测里揉到了一起,
> 误把"squad 想要的角色没有 CC 形态"读成了"squad 想要的角色漂移丢失"。
>
> **§9.4 丙10(A3 改按 squad 装、不再全装)这条建议因此撤回**——它是建立在错误诊断上的;
> 全装 + 运行期门(ADR 0050 两阶段)本身没有问题,§8 实测①(热重载)确认的"门仍必要"结论不变。
>
> **B7 漂移告警挂在 gate-B 后面这个结构缺陷判断依然成立**,已在 P4 通过 statusline 解耦
> (`docs/design/3-surfaces/progressive-disclosure.md` §9.4 丙8)—— 这部分修复不受本次更正影响。
>
> **brain-mcp 注册端点本身(占位符 `x`)是本次复测中发现的一个真实、独立的 bug,已修复**
> (重新注册为这台机自己的 tailnet IP `100.80.85.62`,MCP 握手 + `tools/list` 实测 87 个工具连通)。

### 实测 ④ 两道门判据不一致

在**无 `.oc/project` 锚**的 `one-creator-work` 目录:

| 门 | 行为 | 依据 |
|---|---|---|
| `oc-gate.py` | **静默不管**(hook 不注入) | "没锚 = 硬静默" |
| `squad-gate` | **一律拒**(全部 OC 角色) | "就当没 team 时一律不放行" |

同一个「没锚」状态,一个解释成"不关我事",一个解释成"全部拒绝"。**两者都自称共用 `oc_project` 判据。**

### 实测 ⑤ 官方文档给了 A2 的现成解

文档同页:

> To keep an MCP server out of the main conversation entirely and **avoid its tool descriptions
> consuming context there**, define it inline [in the subagent] rather than in `.mcp.json`.
> The subagent gets the tools; the parent conversation doesn't.

**→ A2 的 2704 字(87 个 brain-mcp 工具)有官方支持的下沉路径。** 待评估:哪些工具簇只被 subagent 用。

### 实测结论对 A3 的意义

前提成立 ≠ 推论成立。「不能热重载」推不出「必须全装 23 个」:

1. 官方文档记录 **项目级 `.claude/agents/`(优先级 3)** 与用户级(优先级 4)并存 →
   **每个 repo 只带自己 squad 的角色**,税按项目收而非全 union
2. 当前"全装"甚至没达成目的 —— 装的 23 个和要的 2 个**完全不相交**

**→ A3 判据从 `待实测` 更新为 `机制错位`**(前提真,推论假,且当前实现连推论都没落实)。

---

## 7. 尚未决定的

→ 已随实测收敛,见 **[§9.6 仍未决定的](#96-仍未决定的)**。

---

## 9. 重设计提案(2026-08-07)

> 审视到此结束,以下是**提案**,待创始人裁决。

### 9.1 一条准入规则

> **注入必须携带新信息。恒定文本重复注入 = 纯噪音。**

这不是新原则,是 `CLAUDE.md` 第一性的直接推论(*"给太多会在海量信息里捞不到最核心的意图、
被淹没"*),也是 ADR 0095 已写下的诊断(*"一份都不是写给人的"*)。**本次只是把它执行到注入面上。**

### 9.2 四格分类法:内容性质 → 机制

|  | **无条件适用** | **仅特定任务适用** |
|---|---|---|
| **内容恒定** | ① **常驻** `CLAUDE.md`(必须极简) | ② **懒加载** skill / 按需读 |
| **内容会变** | ③ **只报 delta** 的 hook | ④ **按需查**(工具调用) |

**准入测试**:一条内容进①之前必须先答"它对**每一个**会话都为真吗";
进③之前必须先答"它这一轮和上一轮**不一样**吗"。答不上来 → 降级到②或④。

**当前违规**:`report-back`/`equip-init`/`equip-suggest` 属②却走了③;
`CLAUDE.md` 的四段里有三段属②却全在①。

### 9.3 目标态与账

| # | 现状(字) | 目标(字) | 动作 |
|---|---:|---:|---|
| A1 CLAUDE.md | 14432 | **~2500** | 切四段:第一性+glue-only+**指针**留常驻;ADR 执行摘要 / 跨机纪律 / 用户维度规格 → 转 skill 按需读 |
| A2 MCP 87 工具 | 2704 | 待评估 | 按官方 inline-MCP 路径,把只被 subagent 用的簇下沉 |
| A3 agents | 1611 | **~200** | 改**项目级** `.claude/agents/` + **只装本项目 squad**(现为 2 个) |
| A4 SessionStart | 1008 | **~250** | 只留【项目】身份 + 漂移告警 |
| A5 commands | 317 | 317 | **不动**(唯一做对的,当参照系) |
| A6 每轮注入 | 152/15min | **0** | 删 |
| **合计** | **20072** | **~5300** | **省 ~74%** |

### 9.4 具体动作(分三类)

**甲 · 删 —— 理由已消失**

1. `session-start.sh` 的【面身份】块 —— ADR 0091(accepted)已退役 hand/orchestrator 双面
2. `cc-headless-guard.sh` 的默认关 —— 计费前提被 `cc.sh` 自己更正推翻 + ADR 0092 superseded
3. `~/.claude/hooks/oc-reflux-deposit.sh` —— 孤儿文件,settings 未接

**乙 · 删 —— 恒定文本走错机制(§9.2 ②误入③)**

4. `report-back.sh` 整条(185 字)→ 沉进 `CLAUDE.md` 或 `/do` 流程本身
5. `equip-init.sh` 整条(206 字)→ 同上
6. `equip-suggest.sh` 整条(152 字)→ 与 5 **说同一件事**,纯重复
7. `session-start.sh` 结尾的**祈使句**("先调 work_next…然后等我说 /next")
   —— `additionalContext` 拼进用户发言,模型分不出人话与钩子话

**丙 · 改 —— 机制归位**

8. **漂移告警脱离 gate-B**。它是**纯本地 git 比对**,不需要 brain、不需要板。
   现在挂在 gate-B 后面 → brain 一挂,**唯一有效的信号和噪音一起被关掉**。
   (本次审视正是在这个状态下发现物化错的:装了 23 个、要的 2 个、交集 0。)
9. **gate-B 判据下放**。现在问"板上有没有活卡"——与"这轮 prompt 跟卡有没有关系"**正交**。
   改为:gate-B 只判"是不是 OC 项目"(锚),**delta 判定交给每个 hook 自己**(`board-feedback` 已经这么做了,是正例)。
10. **A3 改项目级 + 只装 squad**(见 §8 实测结论)。
11. **两道门判据统一**:`oc-gate` 判"没锚=静默不管"、`squad-gate` 判"没锚=全拒",
    同一状态两种解释,而两者都自称共用 `oc_project`。
12. **`apply.sh` 的 prune 补全**:现在只清 `settings.json` 条目,不清 `.sh` 文件(第 148-151 行)→ 产生甲3 那种孤儿。

### 9.5 ⚠️ 执行顺序约束(重要)

**不要先重跑 `--apply`。**

当前 roster 有 **40** 个角色、已物化 **23** 个。直接修漂移 → agents 变 40 个 →
**A3 的税从 1611 涨到 ~2800,翻倍**;而真正需要的只有 squad 里那 **2** 个。

> **正确顺序:先定 A3 形态(丙10)→ 改 projector → 再 `--apply`。**

### 9.6 仍未决定的

- A1 那三段转 skill 的**切分边界**(按 ADR 主题切?按任务类型切?)
- A2 哪些工具簇下沉到 subagent(需要待实测 4 的调用分布)
- 甲类三条是**直接删**还是**先降级观察一周**
- 是否借 ADR 0095 的 2×2 把整个注入面重新组织成一份 design doc(而非继续打补丁)
