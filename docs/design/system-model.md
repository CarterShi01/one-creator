---
doc: design
title: "OC 系统模型 — Brain MCP 控制内核 · 平级 Agent · Task/资源双轴"
status: current
adrs: ["0009", "0016", "0021", "0024", "0033", "0035", "0077", "0079"]
last_reconciled: "2026-07-29"
---

# OC 系统模型 · 总览

> **OC 当前状态的设计总览(单一真相源)。** 细节在分章节;本页只给一页心智模型 + 章节地图。
> "为什么这么决定"的历史在 ADR(过期的已标 banner);"实际怎么跑"以代码为准(各章引 file:line)。
> 文档体系 + ADR↔章节机制见 [`README.md`](README.md)。
>
> 🧭 **本章是结构镜头(控制内核 / Agent / Task / 资源)。** 能力主权的 L1/L2/L3
> 是另一根正交轴,见 [`capability-map.md`](capability-map.md)。Task 细节见
> [`task-plane.md`](task-plane.md)。

## OC 是什么(定义 + 远景)

> **OC 是超级个体的上下文操作系统:以 Brain MCP 为中央协议内核,把平级 Agent、五个管理域与原生工作面缝成可移植的协作系统。**

四个结构角色:

- **Brain MCP(Control Kernel)**:身份、权限、Context/Task/Command/Event API 与投影;中央协议,不是中央智能。
- **平级 Agent**:Hermes Agent、Claude Code、Codex 与外部 A2A Agent 都可独立接 Task;协调者按 Task/Context 选择。
- **五个管理域**:Goal / Project / Task / Team / Infra 各持真相,以稳定引用组合。
- **原生工作面与 backend**:CC/Codex TUI、Hermes WebUI、Notebook、Idea Factory 等保留细粒度操作;Cockpit 只指导人去哪里做。
- **Cockpit Bot**:Panel 把 Semantic Projection、Snapshot 与 scoped Function 编译给模型；Brain MCP 持有 Bot
  工具面和最终 authority，Web 只执行 UI Effect。它是 Context 编译路径，不是第六个管理域或第二个规划脑。

组织原则:

- **中央控制不等于中央智能**:Brain MCP 统一协议与一致性,不规划。
- **默认无主,按需协调**:自建自做、平级委派与 Hermes 编排同为一等模式。
- **资源管理与 Task 协调正交**:Hermes 可管理 Context/Capability/Memory,不等于所有 Task 都经 Hermes 编排。
- **铁律 = "能借就借、只缝不造"**:Hermes / CC / Codex 已有的绝不重造 —— **OC 的价值在于拒绝造什么**(不造→不锁死→能力可无限放大而不被具体技术绑架)。

> **实施状态:**现行主路仍是 CC + Hermes Kanban + bridge;Task Plane 目前只有 P0 架构,
> 尚未成为运行态。本文后续凡讲 card/dispatcher 均是 **Hermes backend 现状**,不是全系统不变量。

## 工具层抽象:三层能力栈(能力从哪来 · 开闭源与 ROI 的分层)

> 上面的 **脑/手/缝** 是**运转结构**(活在哪发生);这里的**三层能力栈**是正交的另一镜头 —— **能力从哪来 + 谁掌控它**。两镜头看同一系统,别混。

| 层 | 是什么 | 性质 | 谁能造 | OC 怎么用它 |
|---|---|---|---|---|
| **L1 · OC 开源核心** | Brain MCP + Task/资源协议 + 可选 Hermes 管理能力 | **开源、灵活、可改、可随时集成新东西** | OC 自己(大量复用 Hermes) | **完全掌控** —— 协议与上下文资产不锁进某只手 |
| **L2 · 通用平台(CC · Codex · …)** | 强力**规划 + 细节执行**的外脑;正在**抢"入口"** | **闭源、强、ROI 最高的综合 LLM 能力,但不灵活、适配性差一级** | **只有最强模型提供者**能造 | 经 L1 **同步/异步切入**,最大化借其规划+执行力;**不依赖、随时可换** |
| **L3 · 垂直工具(领域专业软件)** | 各领域专业能力,**以 MCP / A2A 暴露**(无协议时靠四层万能手够到) | 专业、即插即用 | 各领域厂商 | **借而不造**(glue-only),挂在 profile 上当装备 |

**调用拓扑:**
- Task 可直接交 L2 Agent,也可显式选择 Hermes/其它 coordinator 后再分派;没有固定 L1→L2 主从链。
- Agent 用 MCP 调 L3 工具,Agent 间用 A2A 协作;两协议正交。
- 自动化可由 Brain/Hermes/Workflow 直接调工具,但执行事实仍回 Task/Record。
- **每层各有 HITL 操作界面**做调试与控制:L1 = webui/notebook;L2 = CC/Codex 各自 TUI/IDE(+ Happy 手机);L3 = 各工具自带面板 + 桥的可视化。

**与使命对齐(为什么必须这样分层):**
- 使命 = **上下文复利 + 永不锁死**。L2 闭源且在抢入口,所以 Task/Context/Team/Memory 协议与真相留在 OC 开源核心;L2 是可换 Agent。
- L2 **不灵活、适配差一级** → 适配靠 L1 的薄 glue + **profile 的 `hand` 维度**(同一逻辑 agent 可物化到任意 L2 引擎)。谁强用谁、随时换,OC 改一行 roster 的 `hand` 即切。
- L3 借 MCP/A2A 即插即用、绝不自造 —— 正是"能借就借、只缝不造"。

**能力栈不等于工作控制拓扑。** L1/L2/L3 只回答能力从哪来;Task Plane 回答工作如何被创建、委派与跟踪。

**两条脊柱:**Task 连接“为什么/做什么”与执行结果;profile/AgentCard 连接 Agent 身份与能力装备。Team(`roster` → profile)仍是能力栈的关节:
- `description` = **路由面**(L1 大脑据它把活派给哪个角色);
- `hand` = 选 **L1 自跑** 还是 **哪个 L2 引擎**执行(= 脑↔通用平台的铰链);
- `skills` / `mcp` / `plugins` = 角色挂载的 **L3 装备 + L2 生态手艺**。

→ Team 回答“谁能做”,Task 回答“现在做什么”;二者通过 `assignedAgentRef/coordinatorRef` 引用,互不吞并。

## 一页心智模型

```text
创始人 / Cockpit
  │
Brain MCP(Control Kernel:identity · policy · Task/Context/Command/Event)
  │
  ├─ Task 轴:Goal → Project → Task → Artifact/Record/Memory
  └─ 能力轴:Team Agent(profile/AgentCard) × Infra provider
       │
        Hermes / Claude Code / Codex / A2A peers
```

Hermes 在三处分别出现,不能再合成一个框:

| 维度 | Hermes 身份 |
|---|---|
| Agent | 与 CC/Codex 平级的 `agent://hermes` |
| Coordination | 某 Task/Context 可选 coordinator |
| Execution backend | `infra://hermes-kanban`(逻辑 provider)+ Hermes WebUI 原生工作面 |

## 双脊柱:Task(工作)与 profile(能力)

> profile 仍是能力分发第一公民,但不再单独承担工作身份。Task 通过 AgentRef 选择 profile,
> profile 通过 hand/resources 决定在哪只 Agent 引擎、带什么能力执行。

| profile 的属性 | 它是什么 | 体现 |
|---|---|---|
| `description` | **路由面**(什么活派给它) | 拆卡 `kanban_decompose._build_roster` |
| `hand` | **执行器开关**(脑自己 / 哪只手)= 脑↔手真正的铰链 | `hand=none`→2.a;`hand≠none`→2.b bridge |
| `skills` / `mcp` | **携带的装备 + 1.5 公民**(profile 用时随它走;**也有独立 scope + 推荐 JIT 投影路径**,见一页心智模型) | `<profile>/skills`、`config.mcp_servers` |
| 全局 / 项目专属 | **项目域单位**(见下) | roster |
| 一组 profile | **团队维护单位**(team) | `team/core/roster.yaml` |

- **Hermes backend 现状**仍按 `hand=none`(原生 worker)与 `hand≠none`(bridge→外部手)分叉;这是一个 adapter 的实现,不是所有 Task 必经路径。
- **bridge/run-id/dispatcher** 的价值是完整复用 Hermes backend 生命周期;直接或 A2A backend 可走自己的 adapter,但必须回写同一 A2A Task 生命周期。
- **承重墙:2.b 的代价 = 断了模式 1 的原生学习闭环。** 护城河(从对话学、造 skill、深化用户模型)只被"人↔脑主交互轮"喂;执行搬到 CC 后信号流进 CC 本地、脑断粮。**让"既用脑的能力、又用手的执行"同时成立,全靠 reflux(ADR 0021)把手学到的回流进脑可移植层** —— reflux 不是附加件,是 2.b 这条价值路线的配套承重墙(详见 [`learning-loop.md`](learning-loop.md))。
- **profile 还自带 `model` 轴**(per-role 选 LLM + provider + base_url,跨 provider 热切;如 `team-builder` pin `brain-model`、notebook 角色用便宜默认)——这正是 L2「谁强用谁、随时换」落到**角色粒度**的开关。
- **⚠️ profile 是状态隔离,不是文件系统沙箱**(它不阻止 agent 访问目录外;MCP 还可能跨界泄漏)。真隔离靠 sandbox / `terminal.cwd` 纪律或独立实例 —— 别把 profile 当安全边界。
- **概念对齐(profile = 业界 L2「Agent」)**:profile 就是业界的 Agent 层 —— CC 里叫 **subagent**、Hermes 里叫 **profile**、A2A 里叫 **AgentCard**、CrewAI 里叫 **Agent(role/goal/backstory)**,同一层;skill/mcp 是其下 L1 工具、team 是其上 L3 编排。逐系统对照表见 [`team-roster.md`](team-roster.md) §三层概念(与业界对齐)。
- **项目域:profile 是主轴,skill/mcp 是与之平行的 1.5 公民轴(ADR 0024 修订,正式 ADR 待选定工具后补)。** skill/mcp 仍**不被独立派卡、不进拆卡**(这是 1.5 ≠ 1 的那半级),但**有自己的 project scope** + **推荐式 JIT 投影路径**(任务初始化/过程中,人工或自动,装在 L2 手侧,**不需 kanban/profile**——见一页心智模型)。两种投影并存:① 随 profile 进项目(下文)② 推荐 JIT 直装 L2 手。〔修订动因:集中管理 skill/tool 本就是刚需(认知到位),原"全寄生 profile"是欠考虑;跨平台只是让它藏不住,不是成因。〕 "项目专属" = roster 里打 `project: <slug>` 标签的**角色**,skill/mcp 随角色进项目(联邦:共享全局角色 + 少量项目专属角色,**非每项目克隆整队**)。**OC 统一管理 + 投影,不碰项目 repo**:`roster`(+`project:`)→ `gen-profiles`/`install-team`(Hermes profile,chat 可选)+ `project.sh cc --apply` **项目感知**(按活动 slug 部署到执行器 `~/.claude`、prune 别项目;远程 Codex 同套 `OC_CC_HOME`)。首例 = `ruthless-vc`(`project: idea-factory`)。repo 的 `.claude` 只放"随仓走、仓主自管"的 skill(如 idea-factory `run-llm-batch`)。

## Hermes backend 的耦合边界 + 反腐层(ADR 0033)

Hermes adapter 深耦合自有 fork 的进程内 `kanban_db` 事务面(claim→run-id→complete)。
这层耦合必须被 Task backend port 隔离,使其它 Task backend 不 import Hermes:

- **单门**:`brain-mcp/native/hermes_native.py` 是对 `hermes_cli.kanban_db` 的**唯一 import 站点**(惰性 `kb()`)。kanban_tools/bridge/housekeeping/plan_tools/workflow 全经它 —— 上游一改只修这一处(blast radius 而非符号数)。
- **去脆耦合(ADR 0033 步①–③)**:① 删了 routing/score_native 对 `kanban_decompose` 4 个**私有** prompt 符号的复刻(路由面 = roster 描述本身,ADR 0016);② reflux/议事从 `run_agent.AIAgent` 转**公开 CLI** `hermes chat -q -Q`(免 `_model_kwargs` hack);③ `config.load_config` → 直读 yaml。→ `run_agent`/私有 decompose/`load_config` import 全 = 0。
- **契约门**:`brain-mcp/tests/selftest_hermes_contract.py`(进 CI / bump pin 必跑):24 个 `kanban_db` 函数 + 2 patch 符号存在 + 关键参数名匹配 + claim→run-id 守卫→complete 事务冒烟 + `hermes chat` CLI flag。**升级 Hermes 漂移即 exit(1) 硬红**(不再静默到运行时)。
- **不变量**:① 外部手(CC/Codex)永不直连 Hermes 内部,只经 brain-mcp;② 所有 `kanban_db` 进程内调用经 `hermes_native` 单门;③ profile 调用走公开 CLI 不走 `run_agent`;④ bump pin → 契约 selftest 必绿才提交。
- 残留 2 个 vendor 补丁(`infra/build/patches/` 下 `0001-kanban-handoff-worker.patch`、`0002-kanban-decompose-routing-scope.patch`):**留作本地 tracked patch**(钉上游 + 重克隆 `git apply`),契约门覆盖其符号(没打即红);upstream PR **可选、不阻塞**(no-op-unless-configured,随时可提;merged 后才谈删 patch)。

## 章节地图

| 章节 | 内容 | 主 ADR |
|---|---|---|
| [`execution-model.md`](execution-model.md) | 两运行模式 · 2.a 内部 worker · 2.b bridge · source-agnostic 后端 · 取消 | 0009 · 0010 |
| [`task-plane.md`](task-plane.md) | A2A Task · 平级 Agent · Brain MCP 入口 · 五域引用 · 多 backend · Cockpit 迁移 | 0077 |
| [`card-sources.md`](card-sources.md) | 卡 4 源头 · ②借 CC 大脑拆卡 · ①↔②等价性 · profile/project 两维对齐 | 0020(superseded) · 0019 · 0004 |
| [`control-plane.md`](control-plane.md) | persona 两实例 · team_commit 单写者 · 五条铁律 · 已移除的 HITL/think_tools | 0011 · 0008 · 0009 · 0020(superseded) |
| [`learning-loop.md`](learning-loop.md) | reflux v2 · 记忆/skill 分层 · 诚实边界 | 0021 · 0005 |
| [`team-roster.md`](team-roster.md) | team-as-code(roster→profile)· 概念对齐(L1/L2/L3)· 项目级 profile · team-builder 全生命链路 | 0007 · 0024 · 0025 |
| [`l2-platforms.md`](l2-platforms.md) | L2 通用平台特性/约束 · 独立 LLM loop · profile×project 两轴 · 跨平台可移植性矩阵 | 0024 · 0009 |

## 还没成章的层(待建)
multi-project(`project.py`/registry/sync,ADR 0004)· workflow 定义层(`workflows/`,ADR 0019)· deploy/触达(happy relay/derper/飞书,ADR 0018)。这些目前散在代码 + ADR + 记忆,尚未提炼成设计章节。

## 姊妹文档
- 桥机制选型史(已退役归档,历史在 git/ADR):bridge 占位 vs 自拉选型 + 卡/profile/skill-mcp 三平面(深挖)。
- `docs/research/oc-1n-modeling/reflux-v2-design.md`:reflux v2 设计。

---
*历史 / 变更记录不进本设计文档:决策史在 ADR(`docs/adr/`),代码演化在 git。本文只述当前状态。*
