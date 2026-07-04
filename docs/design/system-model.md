---
doc: design
title: "OC 系统模型 — 总览(章节地图)"
status: current
adrs: ["0009", "0016", "0021", "0024", "0033", "0035"]
last_reconciled: "2026-07-04"
---

# OC 系统模型 · 总览

> **OC 当前状态的设计总览(单一真相源)。** 细节在分章节;本页只给一页心智模型 + 章节地图。
> "为什么这么决定"的历史在 ADR(过期的已标 banner);"实际怎么跑"以代码为准(各章引 file:line)。
> 文档体系 + ADR↔章节机制见 [`README.md`](README.md)。
>
> 🧭 **本章是结构镜头(脑/手/缝 + L1/L2/L3)。** 想从**能力面**看系统(系统能做的所有事的外沿 + 落点 + 成熟度)→ 姊妹篇 [`capability-map.md`](capability-map.md)。

## OC 是什么(定义 + 远景)

> **OC 是一人公司的 AI 操作系统:一层薄 glue,把"脑—兵团—手"缝成一个能复利放大、永不锁死的运转系统。**
> **它把"一个人"放大成"一家会自我进化、永不锁死的公司"** —— 脑是可移植的中枢,手是可换的兵团,OC 只是那道让它们协作的薄缝。

三层结构:

- **脑**(原生 Hermes,跑便宜可换的非-Anthropic LLM):持有**可移植记忆** + **一支 super-team**(`roster` → 原生 profile)+ **看板编排** + **自学习/自进化闭环**。= 思考 / 记忆 / 编排,**落脑**。
- **手**(可换、可叠、跨机的执行层):执行 / 交互 / 并当强推理脑。**= 落手**。
  - 引擎:CC(现行)· Codex(`hands.yaml` planned)· 未来 X;`roster.hand` 决定每角色坐哪只手。
  - 四层万能手:官方通道 / 浏览器(a-browser)/ Windows UIA(a-win)/ computer-use(a-cu)。
  - 跨机:Ubuntu(CC,设计权威)+ Windows(Codex+四层 MCP,执行)+ Mac + iPhone,同一私 tailnet,**git 当总线**。
- **缝**(OC 真正持有的那点 glue):`bridge` 占位 worker / `persona` 闸 / `roster`+`gen-profiles` 物化 / `reflux` 回流 / 多项目 resolver。把脑和**任意一只手**接起来,用原生 kanban 当 source-agnostic 管道。

组织原则:

- **控制面落脑 / 交互面落手**(见 [`control-plane.md`](control-plane.md))。
- **一脑、N 项目、N 可换手、记忆复利、系统自进化**:一个 Hermes 实例 + 每项目一个 workspace + 两层记忆(全局跟你走 / 每项目隔离);经验经 `reflux` 复利累积;`oc-revolution` 让系统提案自己的架构演进。
- **铁律 = "能借就借、只缝不造"**:Hermes / CC / Codex 已有的绝不重造 —— **OC 的价值在于拒绝造什么**(不造→不锁死→能力可无限放大而不被具体技术绑架)。

> 现状 vs 远景:**现行主路** = 单 CC 手 + 原生 Hermes + bridge;**蓝图/在建** = Codex 及四层手多引擎(hands.yaml DRAFT)、super-team ~75 角色(现 23×11)、自进化稳态运行(reflux 设计闭合·未证实)。第一个真产品 = **monge-ai**(传统蒙文,内蒙中老年,语音优先)。

## 工具层抽象:三层能力栈(能力从哪来 · 开闭源与 ROI 的分层)

> 上面的 **脑/手/缝** 是**运转结构**(活在哪发生);这里的**三层能力栈**是正交的另一镜头 —— **能力从哪来 + 谁掌控它**。两镜头看同一系统,别混。

| 层 | 是什么 | 性质 | 谁能造 | OC 怎么用它 |
|---|---|---|---|---|
| **L1 · 脑(OC Hermes)** | 中枢:**项目 / 记忆 / team 经验 / 离创始人最近的 notebook** | **开源、灵活、可改、可随时集成新东西** | OC 自己(借开源 Hermes) | **完全掌控** —— OC 唯一能改造的层,"不锁死"的根 |
| **L2 · 通用平台(CC · Codex · …)** | 强力**规划 + 细节执行**的外脑;正在**抢"入口"** | **闭源、强、ROI 最高的综合 LLM 能力,但不灵活、适配性差一级** | **只有最强模型提供者**能造 | 经 L1 **同步/异步切入**,最大化借其规划+执行力;**不依赖、随时可换** |
| **L3 · 垂直工具(领域专业软件)** | 各领域专业能力,**以 MCP / A2A 暴露**(无协议时靠四层万能手够到) | 专业、即插即用 | 各领域厂商 | **借而不造**(glue-only),挂在 profile 上当装备 |

**调用拓扑:**
- **常规:L1 → L2 → L3** —— 大脑编排,通用平台做规划与细节,垂直工具干专业活;**L2 的开源生态(skill/plugin marketplace)沉淀大量"怎么更好用 L3"的手艺**,OC 直接复用(统一资源注册表 `team/core/resources.yaml` 引 wshobson / superpowers / official …,ADR 0036)。
- **自动化:L1 → L3 直连** —— 无人值守流程里大脑跳过 L2、直接调 MCP/A2A 工具。
- **每层各有 HITL 操作界面**做调试与控制:L1 = webui/notebook;L2 = CC/Codex 各自 TUI/IDE(+ Happy 手机);L3 = 各工具自带面板 + 桥的可视化。

**与使命对齐(为什么必须这样分层):**
- 使命 = **能力复利放大 + 永不锁死**。**L2 闭源、强、且在抢入口** —— 把核心(记忆/team/编排/学习)建在 L2 上 = 把命脉交给别人 = 头号锁死。所以 OC 把**中枢死死焊在 L1 开源层**,L2 只当"可换的强力外脑"。
- L2 **不灵活、适配差一级** → 适配靠 L1 的薄 glue + **profile 的 `hand` 维度**(同一逻辑 agent 可物化到任意 L2 引擎)。谁强用谁、随时换,OC 改一行 roster 的 `hand` 即切。
- L3 借 MCP/A2A 即插即用、绝不自造 —— 正是"能借就借、只缝不造"。

**映射回脑/手/缝:** L1 ≈ 脑;L2 ≈ 手的**引擎**(CC/Codex);L3 ≈ 脑/手挥舞的**工具**(MCP/A2A;四层万能手是无协议时够到 L3 的兜底)。**缝(OC glue)正交贯穿三层**,而缝里**最核心的概念 = 由 profile 组成的 team**。

**🔑 拱心石:profile-team = 连接 L1 与 L2/L3 的关节(至关重要)。** team(`roster` → profile)是把三层咬合起来的唯一结构件:
- `description` = **路由面**(L1 大脑据它把活派给哪个角色);
- `hand` = 选 **L1 自跑** 还是 **哪个 L2 引擎**执行(= 脑↔通用平台的铰链);
- `skills` / `mcp` / `plugins` = 角色挂载的 **L3 装备 + L2 生态手艺**。

→ 没有 team,L1 够不到 L2/L3,三层是散的;有了 team,大脑才能把记忆/编排/经验**经角色**投射到任意通用平台与垂直工具上。**这就是为什么 profile 是第一公民、team 是 OC 的核心层。** 展开见下文「脊柱」节与 [`team-roster.md`](team-roster.md)。

## 一页心智模型

**认知架构(两条正交纵轴 + 人机层):**

```
 👤 创始人 ── 📓 notebook(第二大脑 · 人↔脑知识界面 · 贴 L1 · 最上层连人)
        │
 ┌── 纵向①:as-code 管理层(=缝/glue,OC 持有,跨 L1–L3)──┐        ┌── 纵向②:能力栈 ──┐
 │ team〔管能力〕                                       │        │ L1 脑(Hermes)    │
 │   · profile   = 1 公民  ──确定 bundle(看板拆卡驱动)────┼───────▶│  编排·记忆·学习    │
 │   · skill/tool= 1.5 公民                            │        │  ↑也是"被管平台"之一│
 │                         ──推荐 JIT(任务初始化+过程中,─┼───────▶├──────────────────┤
 │                            人工/自动,装在 L2 手侧)     │        │ L2 通用平台 CC/Codex│
 │ adr〔管决策〕 · workflow〔管编排模板〕                 │        │  强规划+执行       │
 │ projector 投影↓ / reflux 回流↑                       │───────▶├──────────────────┤
 └─────────────────────────────────────────────────────┘        │ L3 垂直工具 MCP/A2A│
                                                                 │  经网关 scoped 视图│
                                                                 └──────────────────┘
```

- **两条正交纵轴**:① **as-code 管理层(=「缝」的具体化)** —— OC 持有、跨 L1–L3,装 team(管能力)/ adr(管决策)/ workflow(管编排),三者共性=声明一处→install/投影的 as-code 模块(对齐 `adr/`·`team/`·`workflows/` 同套 install-*.sh);② **能力栈 L1/L2/L3** —— 能力从哪来。**profile 是唯一同时"被①管理"又"经看板串联②各层"的东西 = 拱心石。**
- **公民分级**:**profile = 1 公民**(被路由/拆卡)· **skill/tool = 1.5 公民**(进 team-ops 治理 + 有独立 scope,但**不被路由/不进拆卡**——矮 profile 半级)· **notebook = 人机知识层**(连人,不在执行栈内)。
- **两条投影路径(skill/tool 投影方式 ≠ profile)**:① **profile = 确定 bundle**(看板拆卡驱动,profile 已定义好它要的 skill/mcp,一次性物化);② **skill/tool = 推荐 JIT**(在**任务初始化阶段 + 过程中**,由 `equip.py` 从本项目作用域候选**推荐**最小子集——人工或自动——把按需子集**装在 L2 执行手侧**,**不需 kanban、不需 profile**)。后者正是"没用 work 卡 / 没链 profile 也能替 L2 手管 skill/tool"成立的机制,也是 skill/tool 当 1.5 公民(有独立投影路径)的依据。
- **Hermes 双重身份**:既是**脑**(L1,路由 profile、编排、记忆、学习,中枢不变),也是**被管理的平台之一**(skill/tool 执行器=它→进其 LLM loop;执行器=L2→只投影出去、不进 Hermes loop —— 同 profile 的 `hand` 开关)。

- **OC = 一个原生 Hermes 实例 + 一层薄 glue。** 选非派卡 profile = 日常自主 LLM loop;选派卡 profile(orchestrator)= 拆卡进 kanban。
- **卡有 4 个源头**(OC chat / CC 意图通道 / workflow / 手动),**任一都喂同一个 source-agnostic 执行后端**。
- **执行后端按 assignee 的 `hand` 分叉**:`hand=none` → 内部 LLM worker(原生,OC 几乎休眠);`hand≠none` → **bridge 占位进程 + 人在 CC 执行**(OC 自加,日常主路)。
- **控制面落脑 / 交互面落手**:大脑是 board 控制结构唯一写者(`team_commit`),CC 是主座舱。
- **源头②借用 CC 的大脑拆卡**:自造拆解器(think_tools/plan_request)已删,系统只剩原生一个拆解器;Hermes kanban 对②退化成"管道+状态机的壳"。
- **全部 HITL 治理拦截已移除**(1.0 未跑通前过早):真闸 = 执行时人在 CC + CC permission。
- **学习回流(reflux v2)**:记忆按项目共享、skill 按职责私有回流回脑;设计闭合、运行未证实。

## 脊柱:profile = 脑↔手的关节(第一公民)

> 三层(脑 / 手 / 缝)靠什么咬合? **profile(角色)。** 它是 OC 协作胶水生效的**第一公民** —— 一个概念同时是五件事的单位:

| profile 的属性 | 它是什么 | 体现 |
|---|---|---|
| `description` | **路由面**(什么活派给它) | 拆卡 `kanban_decompose._build_roster` |
| `hand` | **执行器开关**(脑自己 / 哪只手)= 脑↔手真正的铰链 | `hand=none`→2.a;`hand≠none`→2.b bridge |
| `skills` / `mcp` | **携带的装备 + 1.5 公民**(profile 用时随它走;**也有独立 scope + 推荐 JIT 投影路径**,见一页心智模型) | `<profile>/skills`、`config.mcp_servers` |
| 全局 / 项目专属 | **项目域单位**(见下) | roster |
| 一组 profile | **团队维护单位**(team) | `team/core/roster.yaml` |

- **没有带 `hand` 的角色 profile(= 没有 team)→ 只剩模式 1**(单个 default profile 自言自语、纯原生 Hermes);**有了它们 + 派卡 → 才进 2.a/2.b**,`hand` 再在 2.a(脑自跑)/2.b(CC 执行)之间选边。
- **OC 的价值几乎全在 2.b。** 模式 1 = 纯原生;2.a = 也几乎纯原生(dispatcher/DAG/run-id 都是 Hermes 的、且 OC 休眠);**OC 自己写的代码(bridge / run-id 守卫 / 飞书通知 / `/work` 收窄 / reflux)+ 团队 as-code(roster/gen-profiles)几乎只在 2.b 落地。** 这是使命"可换的兵团之手 / 不锁死执行层"唯一成立的地方。
- **承重墙:2.b 的代价 = 断了模式 1 的原生学习闭环。** 护城河(从对话学、造 skill、深化用户模型)只被"人↔脑主交互轮"喂;执行搬到 CC 后信号流进 CC 本地、脑断粮。**让"既用脑的能力、又用手的执行"同时成立,全靠 reflux(ADR 0021)把手学到的回流进脑可移植层** —— reflux 不是附加件,是 2.b 这条价值路线的配套承重墙(详见 [`learning-loop.md`](learning-loop.md))。
- **profile 还自带 `model` 轴**(per-role 选 LLM + provider + base_url,跨 provider 热切;如 `team-builder` pin `brain-model`、notebook 角色用便宜默认)——这正是 L2「谁强用谁、随时换」落到**角色粒度**的开关。
- **⚠️ profile 是状态隔离,不是文件系统沙箱**(它不阻止 agent 访问目录外;MCP 还可能跨界泄漏)。真隔离靠 sandbox / `terminal.cwd` 纪律或独立实例 —— 别把 profile 当安全边界。
- **概念对齐(profile = 业界 L2「Agent」)**:profile 就是业界的 Agent 层 —— CC 里叫 **subagent**、Hermes 里叫 **profile**、A2A 里叫 **AgentCard**、CrewAI 里叫 **Agent(role/goal/backstory)**,同一层;skill/mcp 是其下 L1 工具、team 是其上 L3 编排。逐系统对照表见 [`team-roster.md`](team-roster.md) §三层概念(与业界对齐)。
- **项目域:profile 是主轴,skill/mcp 是与之平行的 1.5 公民轴(ADR 0024 修订,正式 ADR 待选定工具后补)。** skill/mcp 仍**不被独立派卡、不进拆卡**(这是 1.5 ≠ 1 的那半级),但**有自己的 project scope** + **推荐式 JIT 投影路径**(任务初始化/过程中,人工或自动,装在 L2 手侧,**不需 kanban/profile**——见一页心智模型)。两种投影并存:① 随 profile 进项目(下文)② 推荐 JIT 直装 L2 手。〔修订动因:集中管理 skill/tool 本就是刚需(认知到位),原"全寄生 profile"是欠考虑;跨平台只是让它藏不住,不是成因。〕 "项目专属" = roster 里打 `project: <slug>` 标签的**角色**,skill/mcp 随角色进项目(联邦:共享全局角色 + 少量项目专属角色,**非每项目克隆整队**)。**OC 统一管理 + 投影,不碰项目 repo**:`roster`(+`project:`)→ `gen-profiles`/`install-team`(Hermes profile,chat 可选)+ `project.sh cc --apply` **项目感知**(按活动 slug 部署到执行器 `~/.claude`、prune 别项目;远程 Codex 同套 `OC_CC_HOME`)。首例 = `ruthless-vc`(`project: idea-factory`)。repo 的 `.claude` 只放"随仓走、仓主自管"的 skill(如 idea-factory `run-llm-batch`)。

## 对 Hermes 内部面的耦合边界 + 反腐层(ADR 0033)

OC = Hermes 上一层薄 glue;它**深耦合自有 fork 脑的进程内 `kanban_db` 事务面**(claim→run-id→complete 的事务/run-id 语义 CLI/HTTP 给不了,必须进程内 import)。Hermes 无 semver/稳定性契约,所以这层耦合是**架构代价、非供应商锁定**(脑是 OC 自有 fork、完全掌控;使命的可换层是手 L2,不是脑 L1),用**反腐层 + 契约测试焊牢**,不消除:

- **单门**:`brain-mcp/native/hermes_native.py` 是对 `hermes_cli.kanban_db` 的**唯一 import 站点**(惰性 `kb()`)。kanban_tools/bridge/housekeeping/plan_tools/workflow 全经它 —— 上游一改只修这一处(blast radius 而非符号数)。
- **去脆耦合(ADR 0033 步①–③)**:① 删了 routing/score_native 对 `kanban_decompose` 4 个**私有** prompt 符号的复刻(路由面 = roster 描述本身,ADR 0016);② reflux/议事从 `run_agent.AIAgent` 转**公开 CLI** `hermes chat -q -Q`(免 `_model_kwargs` hack);③ `config.load_config` → 直读 yaml。→ `run_agent`/私有 decompose/`load_config` import 全 = 0。
- **契约门**:`brain-mcp/tests/selftest_hermes_contract.py`(进 CI / bump pin 必跑):24 个 `kanban_db` 函数 + 2 patch 符号存在 + 关键参数名匹配 + claim→run-id 守卫→complete 事务冒烟 + `hermes chat` CLI flag。**升级 Hermes 漂移即 exit(1) 硬红**(不再静默到运行时)。
- **不变量**:① 外部手(CC/Codex)永不直连 Hermes 内部,只经 brain-mcp;② 所有 `kanban_db` 进程内调用经 `hermes_native` 单门;③ profile 调用走公开 CLI 不走 `run_agent`;④ bump pin → 契约 selftest 必绿才提交。
- 残留 2 个 vendor 补丁(`infra/build/patches/` 下 `0001-kanban-handoff-worker.patch`、`0002-kanban-decompose-routing-scope.patch`):**留作本地 tracked patch**(钉上游 + 重克隆 `git apply`),契约门覆盖其符号(没打即红);upstream PR **可选、不阻塞**(no-op-unless-configured,随时可提;merged 后才谈删 patch)。

## 章节地图

| 章节 | 内容 | 主 ADR |
|---|---|---|
| [`execution-model.md`](execution-model.md) | 两运行模式 · 2.a 内部 worker · 2.b bridge · source-agnostic 后端 · 取消 | 0009 · 0010 |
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
