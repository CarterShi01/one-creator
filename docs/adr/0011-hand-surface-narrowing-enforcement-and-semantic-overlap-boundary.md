---
id: "0011"
title: "在 CC/外部手上重建 Hermes 的三道执行收窄(窄能力·失明·一卡一作用域)= 把 0009 薄手从政策落成机制;及语义重叠不可机制根治的边界"
status: superseded
date: 2026-06-11
design_refs: ["control-plane"]
deciders: [founder, architect]
consulted: [security, dev]
informed: [qa, pm]
tags: [architecture, mcp, concurrency, single-writer, capability, hand, brain-mcp, deep-research]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 执行者收窄讨论 + deep-research(110 agents)语义重叠调研"
trigger: "追问:通用 CC 手会不会吞掉本不属于它卡片的其它卡的活 / 并行手会不会重叠;广泛调研业界有无机制解"
supersedes: null
superseded_by: "0091"
superseded_note: "被 0091『认证是唯一的权限边界』取代:③失明与①窄能力作为**安全闸**退役(失明的上下文那一半降级为投影默认视图),隔离改由 ownership 行级过滤承担。**②一卡一作用域(claim/租约/幂等)与两条研究定论(问题①不可机制阻止、问题②无银弹)不受影响,继续有效** —— 详见 0091 §5。"
depends_on: ["0007", "0009", "0010"]
related_to: ["0002", "0006", "0008"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0091](0091-authentication-as-the-only-authorization-boundary.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 🔧 **工具名注(2026-06-18)**:本 ADR 的"失明"已在 brain-mcp 三层纵切里**机制落地**——thin 手 persona 只注册 9 个执行意图(work_*/learn_deposit/recall_*),整板视野/写原语/team_* 移出手面(条件注册,不只是 denied)。`recall_board` persona-aware 守失明。映射见 [`docs/design/interaction-alignment.md` §9](../design/interaction-alignment.md)。

# 0011. 在 CC/外部手上重建 Hermes 的三道执行收窄(把 0009 薄手从政策落成机制)

> **Y-statement**:在"深挖后发现 —— Hermes 原生之所以没有『一个手凭自身能力吞掉本不属于它的多张卡』这个病,
> 是因为 dispatcher 在 **spawn worker 时做了三道结构收窄**:① **窄能力**(worker 用卡的 profile 起,只加载
> 该 role 的 skill/tool)② **一卡一进程、即生即弃**(只喂一个 task id)③ **失明**(board 钉死,看不到别的卡);
> 而**通用 CC 手把这三道全打破**(常驻 + 能自加载任意 skill + 经 brain-mcp 看到整板/全 roster/还能建卡)"的
> 背景下,面对"手会不会吞并多卡(①)、并行手会不会语义重叠(②)"的担忧,我们(经 110-agent deep-research
> 对抗式核验)决定:**核心 = 在 brain-mcp 的手面上『把 Hermes 这三道收窄重建出来』,从而把 ADR 0009 的
> 『手=report-only 薄 MCP』从政策落成机制** —— **hand 面**(失明:`my_card` 只回本卡+父卡 / 不写结构 /
> card-scoped claim 一卡一作用域)对 **单写者面**(Hermes 原生 / orchestrator 独占:整板视野 + 建卡 + 路由);
> 能力收窄(profile config)当辅助、不承重。并钉死研究定论:**问题① 不可在手边界机制阻止**(capability/
> 最小权限被实证驳回),只能靠『单写者 + report-only + 后置态判完成』让其**无害**;**问题② 无银弹**,靠
> 『锁资源(非锁任务)+ 租约 + 幂等』兜八九成、5–10% 语义残留只能事后 reconcile/review 抓。放弃"靠收紧
> 能力机制性防吞并""把 git worktree 当并行隔离";接受"语义重叠不可消、能力收窄不彻底"。
>
> **一句话:学 Hermes 的做法,在 CC/外部手上把它那三道执行收窄重建出来。**

## Context and Problem Statement

### 问题场景(先把担忧讲清楚)
OC 规划时默认"一张卡 = 一个角色 profile 该做的一块活",据此**按 profile 边界切卡**。例:目标「给 notebook 加全文搜索」
→ `card-A` 设计搜索接口(**architect** profile)/ `card-B` 实现后端(**dev**)/ `card-C` 写测试(**qa**),预期 3 个
profile 各做各的、各自回写。但**实际执行的 CC 是个通用手**——它内循环里能自行加载 architect+dev+qa 的 skill。于是:
- **问题①(吞并 / 脑裂)**:一个 CC 窗口领了 `card-A`,觉得"顺手一起做完最快",把设计+实现+测试**一口气全做了**。
  `card-A` 标 done,但 `card-B`/`card-C` 的活其实被它做了、**藏在 card-A 内部**,board 上 B、C 还显示待做 →
  **OC 的计划与现实脱节**。
- **问题②(并行重叠 / 冲突)**:若 OC 已把 `card-B` 并行派给另一个 dev 窗口,那窗口**又把后端实现做一遍** → 重复/冲突。

**根问题:OC 按 profile 边界切卡,而通用 CC 不受 profile 边界约束。** 我们要的是:用**机制**(不是靠"规划切得更好"
这种自觉)兜住①②。下面的关键观察是 —— 这病在纯 Hermes 内部根本不犯,值得照搬它的做法。

**Hermes 原生为什么没有这个病:** dispatcher spawn worker 时三道结构收窄(`kanban_db.py:6446–6460` 实证)——
① 一卡一进程、即生即死(`prompt="work kanban task <id>"`);② profile 收窄能力(`HERMES_HOME=resolve_profile_env(assignee)`,
只加载该 role 的 skill/tool);③ 视野收窄(只给一个 task id,board 钉死,"workers cannot accidentally see other boards")。
**通用 CC 手把三道全打破**:常驻 + 能自加载任意 profile skill + 经 brain-mcp 看到整板/全 roster/还能建卡。

ADR 0009 用"手=report-only、Hermes 单写者"在**角色层**补回了大部分(手不编排、不写结构);但 **brain-mcp 工具层没落实**:
当前 `server.py` 把 21 个工具(含 `kanban_list` 整板、`roster_query` 全量、`think_decompose`、`plan_stage`)无差别发给每个连接。
→ 一个 report-only 手**仍看得到整盘、仍能调建卡/规划工具**,0009 的"薄"形同虚设。本 ADR 补这层 enforce,并记录调研定论。

### 已核实事实(deep-research,110 agents / 对抗式核验,详见 Links)
- **语义重叠无银弹**:无成熟机制防止自治 worker 间"语义级"重叠;冲突无关合并/OCC 只兜结构冲突(CodeCRDT:结构 100% 收敛,**语义残留 5–10%**)。业界一致**退回**:单写者 + 锁资源 + 声明式 reconcile + 限并行。
- **问题①不可在手边界机制阻止**:capability/least-privilege scoping 被 0-3 驳回——手能内部加载 skill 后,收工具不构成保证;成熟做法要么把"重新拆解"当 feature 用竞价暴露(Contract Net / task-tree 拍卖),要么**用后置态/幂等判'完成',让谁做的不重要**。
- **问题②兜法**:文件/artifact 级 OCC(Hudi:碰不同文件都过、碰同组文件只一个过)+ 租约 claim(并发互斥)+ **幂等键**(Temporal:at-least-once,Workflow Id 当幂等键去重)。
- **git worktree ≠ 隔离**:共享父 `.git`,并发 commit/ref 撞锁,**13 并发实测 61% 失败**(anthropics/claude-code #55724)。

## Decision Outcome

### 一、brain-mcp 按 persona 发工具面(把 0009 的"薄"变机制)

| persona | 工具面 | 能不能写结构 |
|---|---|---|
| **hand(report-only 外部手)** | `my_work`(列我被派的 ready,只读)· `claim`(领一张→card-scoped 租约,回 `run_id`)· `my_card`(**只回本卡+父卡结果**)· `comment` · `complete`(带 `expected_run_id`)· `block` · `check_run` · `emit_discovery`(建议别的角色,**不落地**) | ❌ 否 |
| **单写者(Hermes 原生 / orchestrator)** | 全套:整板 `kanban_list` · 全量 `roster_query`/`team_manifest` · `think_*` · `plan_stage`/建卡 · promote · route · reconcile | ✅ 唯一 |

- **移出 hand 面**(当前误开给所有连接的):整板 `kanban_list`、全量 `roster_query`/`team_manifest`、`think_decompose`、`plan_stage`/建卡/promote/route。这些是"看全局 + 写结构",归单写者。
- 承重的是**视野(②)+ 不写结构(③)**:手看不见别的卡、建不了卡 → 就算手痒用裸 Bash 多做了点,**也无法在 board 上动别的卡**,板级一致性保住。
- Hermes 是 board 原生单写者(ADR 0009),**它不需要 MCP 面**;"单写者面"主要指"非 hand 的工具集",由 Hermes 原生 + 你直接用的 orchestrator CC 持有。

### 二、card-scoped claim(补 0010 run-id 一致性之外的"作用域")
- 一个 hand 会话**同时只持一个 claim**;`comment/complete/block` 校验"你是不是这张卡的持有者",否则拒。
- 等价于 Hermes 的"一卡一进程、即生即弃":做完才能领下一张。与 ADR 0010 的 run-id 守卫**正交**(那管"计划变了 vs 活在飞";这管"你只能动你领的那张")。
- `my_work` 自治 pull(ADR 0008/0009)保留 —— 它是只读;`claim` 是降权动作,锁死作用域到该卡。

### 三、capability 收窄(#1)= 辅助,不承重(诚实)
> ⚠️ **本节 §#1 已被 ADR 0013 部分纠正**:下述"核心工具收不掉"只对 CC **主会话/CLAUDE_CONFIG_DIR profile** 成立;
> 对 CC **subagent**,`tools:` 白名单**含内置工具**(Bash/Edit 也能收),故 **#1 在 subagent 上可硬 enforce**(只读角色可锁死)。见 ADR 0013。
- 启手用 role-profile config(`CLAUDE_CONFIG_DIR`,ADR 0007 projector 物化的那套)只加载该 role 的 skill/MCP。
- **诚实边界(主会话)**:核心工具(Bash/Edit)收不掉 → least-privilege 不是吞并的保证(研究实证)。故主会话的 #1 仅"给对工具、少诱惑",**承重在 视野 + 不写结构 + 一卡租约**。(subagent 不受此限,见 ADR 0013。)

### 四、问题②(语义重叠)= 无机制根治,只能围堵 + 事后
- **锁资源不锁任务**:卡声明它要碰的资源(文件/模块/分支);**OC 编排时不让两张碰同一资源的非依赖卡同时 ready**(连依赖或串行)。把语义重叠降级成"编排时避开"。
- **事后 reconcile/review** 抓 5–10% 残留。
- **worktree 不当隔离**:并行手别共享 `.git`(用独立 clone,或 git 写经单写者串行)。

## Consequences

- **好**:ADR 0009 的"薄手面"从政策变成工具层机制(手机制性地看不见全局、写不了结构);板级"吞并/裂脑"被挡死;对不可解的部分(语义重叠、能力收窄)诚实标界,不自欺。
- **坏 / 代价**:问题②的语义残留**不可机制消除**,永远要靠编排避让 + 事后兜;#1 能力收窄不彻底(核心工具在);persona-gate + card-scoped claim 是 brain-mcp 净新工程。
- **后续动作**:
  1. brain-mcp 实现 persona-gated 工具面(hand vs 单写者),把当前 21 工具按上表切;`plan_stage`/建卡/promote 移出 hand 面。
  2. 实现 card-scoped claim(一会话一活跃 claim + ownership 校验),与 0010 run-id 合用。
  3. 卡 schema 加 `touched_resources`;OC 编排时按资源所有权避免并行碰撞。
  4. 更正记忆 `concurrency-kanban-worktree-first`:worktree 非真隔离(共享 .git,61% 失败),并行写需独立 clone / 串行。
  5. capability:启手走 role-profile config(辅助层),不当作吞并防线。

## Links

- 依赖 ADR:**0009**(Hermes 中心 + 手=report-only + 薄 MCP 的政策,本 ADR 是其 enforce 层)、**0010**(run-id 一致性,与 card-scoped claim 正交互补)、**0007**(role.hand/capability projector,供 #1)。相关 **0002/0006**(被 0009 重定位的 CC-中心/杠杆环)、**0008**(单写者概念;其自动外环已被 0009 退役)。
- Hermes 原生收窄实证:`vendor/hermes-agent/hermes_cli/kanban_db.py:6446–6460`(spawn:一卡一进程/profile env/board 钉死)。
- deep-research(110 agents,对抗式核验)来源:
  - 并行 agent 冲突=未解、退回单线程:[Cognition «Don't Build Multi-Agents»](https://cognition.ai/blog/dont-build-multi-agents) · [«Multi-agents that work»](https://cognition.ai/blog/multi-agents-working)
  - 结构收敛但语义残留 5–10%:[CodeCRDT, arXiv 2510.18893](https://arxiv.org/abs/2510.18893)
  - 锁资源(文件级 OCC):[Apache Hudi concurrency control](https://hudi.apache.org/docs/concurrency_control/) · [OCC 原理 (Princeton COS418)](https://www.cs.princeton.edu/courses/archive/fall19/cos418/docs/L16-occ.pdf)
  - 幂等=承重保证(非 exactly-once):[Temporal idempotency / Workflow Id](https://docs.temporal.io/)
  - 把"重新拆解"当 feature(竞价):Contract Net / CMU Zlot 2006 task-tree markets
  - 集中分派 > 自治 pull:blackboard MAS(Han & Zhang 2025)
  - worktree 非隔离:[anthropics/claude-code #55724](https://github.com/anthropics/claude-code/issues/55724)
- Kanban:(本决策在讨论中直接拍板,无对应卡)
