---
doc: design
title: "团队 — team-as-code(roster→profile)+ 概念对齐 + team-builder 全生命链路"
status: current
canon_ref: team-abstraction
adrs: ["0113", "0112", "0110", "0007", "0024", "0025", "0034", "0035", "0037"]
last_reconciled: "2026-08-12"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。
>
> **当前执行校正:**ADR 0112 后 Card/DAG 由 Backlog 承载,lease/run 在 `oc.db`;
> Hermes 只是手 + 常驻 Gateway/cron Provider。本章保留的“kanban-orchestrator”等旧名是
> capability/skill 兼容名,不表示 Hermes Kanban 仍是 authority。

# 团队(team-as-code)

> 当前状态。team = 一支 **as-code 声明、可移植、一条命令重建**的 agent 天团;`team/` 是蓝图,Storage `provider.hermes.home/profiles/` 是 Hermes 实例。
> 操作细节与花名册全景见 [`../../team/README.md`](../../team/README.md);决策史:ADR 0007(统一能力模型)、0024(profile 单轴 + 项目级)、0025(team-builder)、**0034(元模型 v2)**。
>
> **★抽象骨架(坐标系)的单一真相源 = [`team-meta-model.md`](team-meta-model.md)**(ADR 0034):节点=profile · 2 硬轴(hand·project)· 开放标签 · selector 资源绑定 · A2A 描述符 · adapter 注册表(含 Hermes 平级)· 部分可见三分(能力 scope/强制/审计)。本文只讲花名册/管理/组织视图,不复述骨架。

## 三层概念(与业界对齐)
> 把 profile 钉到业界统一的三层 —— 这样抄花名册 / 复用能力 / 接编排范式才能即插即用。**本节是 team 概念模型的单一真相源**(team/README.md 不再复述,只指回这里)。

| 层 | 本仓的词 | 业界对应 |
|---|---|---|
| **L3 团队/编排** | **team**(roster 全体 + cto 编排 + Execution) | crew · team · squad · agent-graph · orchestrator-workers |
| **L2 代理/角色** | **profile** ★(第一公民,对齐点就在这一层) | **Agent** · subagent(CC) · profile(Hermes) · AgentCard(A2A) · CrewAI Agent · assistant |
| **L1 能力/工具** | **skills / mcp / plugins** | tool · skill(SKILL.md) · MCP · function |

**profile 就是 L2 的「Agent(角色)」**,逐系统对照:

| 系统 | profile 对应 | 捆什么 |
|---|---|---|
| **Hermes 大脑** | **profile**(字面) | SOUL + skills + mcp + memory + creds = 完整 agent 实例 |
| **Claude Code(手)** | **subagent**(`.claude/agents/<n>.md`) | name + description + tools + model + system prompt |
| **Codex(手)** | agent/profile 配置 + AGENTS.md | 较薄 persona |
| **CrewAI** | **Agent**(`role/goal/backstory` + tools) | ≈1:1(role/goal/backstory=SOUL/description,tools=skills/mcp;Crew=team) |
| **OpenAI Agents / Assistants** | **Agent / Assistant**(instructions + tools) | handoff = 交接 |
| **AutoGen / MS Agent Framework** | **Agent**(system_message + tools) | 编排 = L3 |
| **Letta(MemGPT)** | **agent**(persona block + tools + memory) | persona block ⊂ SOUL |
| **Google ADK** | **Agent**(instruction + tools + `sub_agents`) | sub_agents = L3 |
| **A2A 协议** | **AgentCard** | name + description + `skills[]` + endpoint = profile 的**对外名片标准** |
| **MCP** | ❌ 不是 profile,是 **L1 工具** | profile *用* MCP,≠ MCP |

**两点钉死(最易混):**
1. **profile ≠ skill/mcp**:skill/mcp 是 L1(装备),profile 是 L2(携带装备的角色);业界一致——agent 用 tools,agent ≠ tool。装备随 profile 走、**不独立 scope**(ADR 0024)。
2. **`hand` 是 OC 的第四维(业界几乎没有)**:CrewAI/OpenAI/AutoGen 的 agent 绑死自家 runtime;OC 把"agent 定义"与"哪只手执行它"(`hand`)拆开 → 同一逻辑 agent 物化成 Hermes profile 或 CC subagent。**这是 OC 可移植 / 不锁执行层的独特价值,也是 profile 必须 runtime-agnostic 的原因**;最贴的可移植标准 = **A2A AgentCard**。

**复用红利(对齐后即插)**:别人的 agent/subagent 集(agency-agents / wshobson / VoltAgent)→ 一个 agent = 一个 `roster` role + `roles/<role>.md`;Agent Skills / MCP / plugins → 各 registry;orchestrator-workers / CrewAI process / squad 治理 → team 层。业界调研依据见 [`../research/role-team.md`](../research/role-team.md) 与 `team/README.md` 引的 `docs/team-references.md`(活参考)。

- **项目级 profile**:roster 打 `project: <slug>` → 只对该项目部署(projector 按活动 slug 过滤+prune);缺省=全局。首例 `ruthless-vc@idea-factory`。

## 蓝图→实例的管线(单一真相源 = roster)
```
team/core/roster.yaml(角色 + 能力分配 + 边界=description 路由面)+ roles/<role>.md(SOUL)
   │ gen-profiles.py        物化分发样板
   ▼ team/.gen/profiles/<role>/(SOUL+config+distribution+skills)
   │ install-team.sh         单向 git→机器
   ▼ Storage provider.hermes.home/profiles/<role>(运行实例;chat 可选)
   │ dispatch.sh cc --apply   项目感知投影(materialize/compile/)
   ▼ ~/.claude/agents/<role>.md(CC subagent;按活动项目 prune)  ← L2 在手
```
skill/mcp/cc-plugin(+一等 command/hook)全在**统一资源注册表** `team/core/catalog.yaml`(ADR 0036,带 labels;旧三表 tools.yaml/capability-descriptions.yaml/bridge/plugins.yaml 已合一),roster 按 slug 分配(零重复)。

## 两个维度看 team

team 有两张正交的图,**别混**:**维度一 = 代码怎么组织**(`team/` 目录蓝图);**维度二 = 角色怎么编制**(profile 组织图)。维护机制不同(见末节「保持同步」)。

### 维度一:team/ 模块结构(代码蓝图)
`★`=真相源 · `〈OC〉`=OC 独有增量 · `〈原生〉`=复用 Hermes 原生层。

```
team/
├── core/ ★                    # 唯一手写真相源(全在这,不再散顶层):
│   ├── roster.yaml            #   角色 × 元数据 + 能力分配(bind;+roster.schema.json)
│   ├── team/core/catalog.yaml         #   〈ADR 0036〉统一资源注册表:skill/mcp/cc-plugin/command/hook(带 labels;+schema)
│   ├── hands.yaml             #   执行器(hermes/CC/Codex)注册表 + capability-matrix(projection)
│   ├── labels.yaml            #   label 闭集(kind/division/tier…)
│   ├── roles/                 #   每角色 SOUL .md(唯一不可派生物;+ _HUMAN.md)
│   ├── skills/ · commands/    #   自建 SKILL.md · 四条一等命令本体(/do /next /learn /brain)
├── materialize/               # 物化编译器(core→手;api.py 唯一公共门,ADR 0055):
│   │                          #   model/(resolver·manifest·validate_roster·check_doc_drift)
│   │                          #   compile/(projector·emit·plugins·dispatch.sh·cc/·codex/·hermes/·views/)
│   │                          #   install/ · serve/ · state/ · client/(详见 team-layout.md §3-4)
├── team-ops/                  # ★〈OC〉治理 team(operate ON):pipeline/{discover,evaluate,vet,apply} · mcp/ · methodology/ · routing/ · recommend/
├── eval/                      # 测『已交付工作』(独立核验):validators/(dev·qa·security·mongolist)
├── reference/                 # 外部 OSS 学习源(submodule 只挖不跑;sources.yaml + learn-from-<id> miner)
├── docs/                      # 操作面文档
└── .gen/                      # ★生成物(勿手编):TEAM.md · profiles/ · hands/(tier-0 货架)· agent-cards/ · portal.json
```
> 目录结构的 canonical = [`team-layout.md`](team-layout.md)(含落地差异说明);本节是速览,改结构先改那边。
> 旧顶层 `scripts/ bridge/ discuss/ learn/ schema/` 已解散归位(2026-07 迁移,历史在 git)。

### 维度二:组织架构(profile 组织图)
**概念层级**(像真实公司,给人看的分类):

```
👤 founder-ceo(真人 · 最终决策 / 人工门;+ legal · accounting 走真人+SaaS)
├─ 🧠 chief-of-staff(幕僚)· 🧠 team-consult(咨询)· 🧠 team-discuss(议事 chair) ——均不在指挥链 *(由 chief-consultant 拆出,2026-06-21;见 §大脑=资源管理器)*
├─ 🧠 cto ★(路由型总指挥,唯一 orchestrator)
│    └─ engineering / product / design / data / domain / gtm-* / ops / strategy 各 division 的 leaf 角色
├─ 🌀 meta(治理 OC 自身):oc-revolution(自我进化提案)· team-builder(团队管理入口)
└─ 📦 项目级(project:<slug>,只对该项目可见):ruthless-vc@idea-factory · notebook-*@notebook-manager
```
> **可视化组织架构图 = webui「Team」tab → Graph 视图**(`vendor` webui `static/team.js`,经 `/api/team` → `team_routes.py` **直接读 `roster.yaml`** 客户端渲染):`root → division → role` 树,按 autonomy 着色、`◇` 标脑侧、按 tier 排,**并叠加实时看板态**(节点外环 run/ready/blocked)。**读 roster → 自动新鲜、零漂移**,无需任何生成器。
> 另:`gen-team.sh` 生成的 [`../../team/.gen/TEAM.md`](../../team/.gen/TEAM.md) 是**人读的 division 全景表**(markdown,非组织树);webui 不读它。两者同源 `roster.yaml`,各自渲染。

**⚠️ 组织图 ≠ 指挥链(关键设计取舍)。** 真实公司里层级=汇报+逐层派活;OC **刻意不是**:

| | 真实公司 | OC |
|---|---|---|
| division | 汇报线 + 派活链 | **只是标签/分类**,不产生派活 |
| 中层(marketing-lead…) | 把活拆给下属 | **不拆活**,自己也是 leaf 执行者 |
| 拆解/编排 | 多级经理逐层下拆 | **集中在 cto 一个编排脑**(有 `kanban-orchestrator` 能力 = 能拆卡;ADR 0034 删 spawn 字段,"能拆卡"由能力表达),其余全 leaf |
| 派活机制 | 组织层级 | **看板**:cto 建卡 → dispatcher 扫板 → 收窄 subagent |

所以**真实控制流是扁平双层**(不是上面那棵多层树):

```
cto(唯一 orchestrator,经看板)
 └── 一跳直达任意 leaf(architect / dev / mongolist / content-writer / …)
```
组织树回答「谁是谁、归哪部门、有没有手」;**控制流由 cto + 看板的扁平派发决定**。能拆卡(`kanban-orchestrator` 能力)仅 cto(team-consult 是咨询、team-discuss 是议事,均不在派活链)。依据见 [`control-plane.md`](control-plane.md) 与 [`../research/learning-hermes-execution-model.md`](../research/learning-hermes-execution-model.md) 第十一节。

> **何时引入中间 orchestrator(设计原则,ADR 0034)。** 原生用"嵌套编排者 × 描述粒度"软性防"全员挂 cto 头下"的跨度爆炸,无限深度就是为此(cto→leader→IC,每级是有 `kanban-orchestrator` 能力的具名 profile,深度无硬限)。OC 当前是**扁平退化态**(cto 唯一编排者)。**修法不是普遍加层,而是按实测路由准确率,在拥挤域定点插一个中间 orchestrator**——但注意:eval 测的原子路由混淆 = 角色设计重叠(该**合并/重切**,STEWARDSHIP),中间 orchestrator 解的是 cto 的**跨度控制/拆解质量**,是另一个维度。两者别混。(实测拥挤域:gtm 集群 · researcher 磁铁 · eng 集群;路由基线 80.6%。)

### 保持同步(及时 update)
- **维度二(组织架构)= 自动,无需维护**:唯一真相源 = `roster.yaml`,三处视图各自从它渲染、零漂移 —— ① webui Team tab(Graph 树+实时态,读 roster)· ② `.gen/TEAM.md`(division 全景表,`gen-team.sh` 生成)· ③ webui Roster/Reuse/Calibrate 视图。改 roster 即全部跟新。本设计文档**只放 roster 推不出来的东西**:概念层级 +「组织图≠指挥链」控制流取舍(稳定洞察,故手维护)。
- **维度一(模块树)= 手动**:改 `team/` 目录时同步本节 + `team/README.md`(两处手维护的注释蓝图,无生成器)。
- 计数(N agent / M division)以 `roster.yaml` / webui Team tab 为准,本文不写死具体数字。

## 大脑 = L2 手的资源管理器 · `/team` 面 ↔ 大脑 profile 对齐

> **状态:已落地 2026-06-21(源码,见分支 work/team-surface-brain-rm + ADR 0037)。** rename(`chief-consultant`→`team-consult`、新建 `team-discuss`、`oc-revolution` 补 `hand:none`)已落 as-code;运行时生效随 `install-team.sh` 部署。

**心智模型**:大脑 Hermes 是**所有 L2 手(CC/Codex/…)的资源管理器**;它管 4 类资源 —— **skill · mcp · plugin · profile**。手侧不直接持有/编排这些资源,而是统一经 **`/team` 命令**消费大脑的资源管理能力。`/team` 的每个面 = 从某类资源的管理角度切出来的一个动作,并与一个**大脑侧 profile** 一一对齐(同源、同行为,只是一个活在手的 slash command、一个活在 Hermes chat):

| `/team` 面 | 操作的资源 | 层 | 动作 | 对齐的大脑 profile | 底层引擎/真相源 |
|---|---|---|---|---|---|
| `/team <目标>`(咨询) | **profile** | L2 | 推荐该用哪个 profile + 介绍 team 架构 + 指能力缺口(**只读**) | **team-consult** *(= 现 chief-consultant 拆出)* | `team_roster(question=)`→`consult()` + 实时 roster |
| `/team <profile>` | **profile** | L2 | 进入/使用某 profile;若它有 `kanban-orchestrator` 能力→拆卡落卡 | 该 profile 自身(`cto` 是位置最高的 orchestrator,**非唯一**) | `team_surface` + `team_commit` |
| `/team equip` | **skill/mcp/plugin** | L1 | 给当前手按需装 L1 能力 | (无 profile;本地投影) | `equip.py` + `projector.py` |
| `/team discuss` | profile(借身份) | — | 召集多 profile 议事 council,产纪要 | **team-discuss**(chair) *(新建)* | `team_discuss`→`oc-discuss.py` |

**两条正名(本次划分的关键):**

1. **`chief-consultant` 一身二职 → 已拆成两个对齐 profile(2026-06-21)。** 原 chief-consultant 既做只读咨询、又当议事 chair;且其唯一**硬接线**其实是 chair(`team_discuss(chair=)` 默认值)。拆开后名字直接镜像 `/team` 子命令、两侧对齐:
   - **`team-consult`**(`hand:none`,只读):介绍 team 架构 + 排序推荐 profile + 指缺口;与 `/team <目标>`(咨询面)同源。
   - **`team-discuss`**(`hand:none`,chair):接管 council 主持;`team_discuss`/`oc-discuss.py`/`team.md` 的默认 chair 从 `chief-consultant` 改指它。
2. **`/team cto` → `/team <profile>`(面命名正名)。** 能拆卡的不是 cto 一个,而是**任何持 `kanban-orchestrator` 能力的 profile**;cto 只是位置最高/默认的那个。所以"进 profile 用它(可拆卡)"这一面正名为 `/team <profile>`,`/team cto` 只是它的一个实例。(当前角色群事实上只有 cto 持该能力 —— 那是**人口**问题,见上节"扁平退化态";面的**命名**不该绑死某个角色。)

**三条边界钉死(防新 profile 跟邻居混):**
- **咨询(L2)vs equip(L1)**:咨询答"该找哪个 *profile*"(推荐角色);equip 答"给手配哪个 *skill/mcp/plugin*"(装能力)。一个找人、一个配装备,层不同。
- **咨询(只读)vs team-builder(读写超集)**:`team-consult` 只推荐不写;`team-builder` 是超集,真写/装/部署/体检/下线。`team-consult` = team-builder "搜内部/推荐"那一站的只读人格化前端。
- **咨询(不落卡)vs `/team <profile>` 编排(落卡)**:推荐止于建议;真拆卡落共享 board 必须进有 orchestrator 能力的 profile + 创始人显式点头(单写者,ADR 0009)。

**meta 治理 profile = 大脑独占,不下放 L2 手侧。** `team-builder`(管理资源)、`oc-revolution`(进化资源)是大脑**自己**的治理功能,不是"手"——故 `hand: none`、**不投影成 CC subagent**。现状:`team-builder` 已 `hand:none` ✓;`oc-revolution` 缺省落 `claude-code`(会被误投手侧),**待补 `hand: none`**。这与"大脑=资源管理器、手只经 `/team` 消费"的模型自洽:治理资源本身的活归大脑,手不持有。

## team-builder — 团队管理的对话入口(ADR 0025)
团队管理本身也是一个 **profile**(不是散脚本):`team-builder`(meta/hand:none + terminal/file,在容器内跑)。创始人跟它 chat,它照 `team-ops-lifecycle` skill 把全链路落到 as-code 并部署 —— **串既有工具,不重写**:

| 站 | 工具 |
|---|---|
| 搜内部 / 推荐 | 座舱 Opus 读实时 roster(`/team <目标>` / `team-consult` 只读咨询 *(现 chief-consultant)*) |
| 搜外部 | `/skills search` · `docs/team-references.md` 精选 · github/marketplace |
| 评估 复用vs自写 | 概念对齐(L1/L2)+ 契合/成熟/license/可移植/座位约束 |
| 写/取 → as-code | `roster.yaml` + `roles/<role>.md` + registry |
| vet(第三方) | 看源/权限/license + 试一次 |
| 装/部署(HITL) | `install-team.sh` + `project.sh cc --apply` + `gen-team.sh` |
| 体检 | `team-ops/checkup.py`(混淆矩阵)· `routing/score_native.py` · `selftest_projector` |
| 维护/合并/下线 | `team-ops/methodology/STEWARDSHIP.md` |

- **门**:install/部署/push/装第三方/改凭证 = HITL(先方案+diff+影响,创始人 YES);一切 as-code,不手塞项目 repo。
- **分工**:`team-consult` *(现 chief-consultant)*=只读推荐;`team-discuss`=议事主持;`team-builder`=超集(还真写/装/部署/体检/下线)。

### team-builder(操作者)↔ team-ops/(工具箱):分界线
**一句话:`team-ops/` 是"用什么 + 怎么做"(能力与纪律的集合);`team-builder` 是"谁来做"(拿起这套工具箱干活的人格化入口)。** 类比:`team-ops/` = 军械库 + SOP 手册;`team-builder` = 照 SOP 拿起军械干活的军械官。二者不是上下层,是"工具 vs 用工具的人"。

| | **`team-ops/`**(子系统 / 工具箱) | **`team-builder`**(profile / 操作者) |
|---|---|---|
| 是什么 | 一个**目录**:`binding.md`(harness 概念映射)· `STEWARDSHIP.md`(playbook 纪律)· `checkup.py`(体检脚本)· `patterns.md` · `routing/`(遥测) | 一个 **roster 角色**(profile),hand:none + `team-ops-lifecycle` skill |
| 主/被动 | **被动**:方法 + 脚本,自己不会跑 | **主动**:创始人跟它 chat,它会判断、决策、推进 |
| 谁调用谁 | 被 `team-builder` / CI / 创始人调用 | **调用 `team-ops/` 里的件** + `team/` 脚本(gen-profiles/install-team/projector)|
| 答什么 | "怎么管这支队"(方法论 + 体检 + 纪律) | "把这件团队变更端到端落地"(全生命链路入口) |
| 测什么 | 测**团队设计**对不对(混淆矩阵 / 路由召回) | 不测——它是操作者,跑体检时**调** team-ops 的 checkup |

- **边界铁律**:`team-ops/` 只增**方法与工具**(glue 复用生态,不长"人格");`team-builder` **不重写工具**(只缝既有),缺工具就回 `team-ops/` 加件,再在 lifecycle 里调。
- **不重叠证据**:`team-builder` 的 9 站(`team-ops-lifecycle` skill)每一站的"工具"列(见上表)全部指向 `team-ops/` 的件或 `team/` 脚本 —— team-builder 是这条链的**驱动者**,team-ops 是链上**被调的工具集**。

### team-ops 现状(2026-07-04 收割;两篇施工计划已按 0057/0061 退役,历史在 git)

- **目录已按 pipeline 节点重组**:`team/team-ops/{pipeline/{discover,evaluate,vet,apply}, mcp/server.py, methodology/, routing/, recommend/}`;typed 工具化 = `mcp/server.py` 8 工具(team_discover/evaluate/vet/checkup/roster_read/apply/hands/project_context),team-builder 经 roster bind `{mcp: team-ops}` 调用。`team_write` 未实现(candidate 入库仍人工门)。
- **生态件选型(裁决固化)**:③搜外部=官方 MCP Registry API+OpenAgentSkill;④评估=deps.dev(OpenSSF Scorecard 兜底);⑤写/取=Anthropic skill-creator;⑥vet=Cisco skill/mcp-scanner+gitleaks;⑧验证=skill-creator eval+promptfoo(本地 cli-proxy:8317);⑨维护=`checkup.py --usage`(board SQL 零依赖);②搜内部=LLM 读全表(skip 向量库);⑦装=ruler 维持。
- 情境感知(project+hand):`team_hands()`/`team_project_context(slug)` + `core/hands.yaml` 每手 `card:` 块,已落地。

## 触发 ⊥ profile(别把"何时跑"塞进 profile)
**profile 只定义 who + what + where(`hand`),不定义 when / how-often。** 一个 profile 被谁/何时叫起来 —— 手动 chat、定时 **cron**、Card、workflow、按需 —— 是**正交的『触发层』**,住在 Hermes Provider 调度器(Storage `provider.hermes.home/cron/jobs.json`) 等,`cron --profile <name>` 指向 profile,profile 不知情。这和[`card-sources.md`](card-sources.md)的卡源同构:**cron 只是又一个触发源**,profile 永远在它下游。

落地铁律:
- profile 的 SOUL/skill/roster **不写**"我是 cron 触发的 / 我定期跑"——只写"被叫起来时干什么"。
- `hand: none` 是**执行器**(= 在 brain 原生跑,故**可**无人值守),不是"自动化触发";二者别混。
- 要自动化 = 在调度器**单独建一个 cron job 指向该 profile**(独立工件,可加可删,profile 一行不动)。

## 质量两分
`team-ops/`(含 routing 遥测)= 测**团队设计**对不对:混淆矩阵 + 稀有角色召回 + routing 关键词区分度(`checkup.py` / `score_native.py`)。`eval/` = 测**已交付工作**对不对:execution-validator 独立核验产物。两者正交,别合并。
> eval 仍有未落地的方法论债(订阅制成本口径、记忆版本化、北极星采纳率 10pp 背离阈值)—— 详见归档 [`../research/team-eval-system-research.md`](../research/team-eval-system-research.md) §4–7,落地前是开放项。

## 团队设计原则(建角色前的三条铁律)
1. **可自动验证(测试/编译/客观对错)→ 才考虑做成自主 agent**;否则人在环(`autonomy: hitl-assistant`)。
2. **不可逆 / 对外 / 合规(钱·法律·客户承诺)→ 必须真人担责 + 专业 SaaS**,绝不全自动(见 `_HUMAN.md`)。
3. **角色越多 ≠ 越好**:瓶颈是**角色设计重叠**,不是描述措辞 —— 实测盲改 description 反而降分(80→75)。先合并混淆角色,别盲调措辞。
> 深背景:[`../research/role-team.md`](../research/role-team.md)(四机制+三铁律调研)· [`../research/learning-routing-eval-evolution.md`](../research/learning-routing-eval-evolution.md)(描述不盲改的实测)。

### 未来拆分触发表(收割自 rnd Phase1 报告,已退役)

部门=label 投影(`labels.division` + `~` 子树),够用不拆;**专精活在 skill 层,不在 profile 层**。拆是"churn 到了"的棘轮,不是预先设计:

| 角色 | 唯一可辩护拆分 | 触发条件(到了才拆) |
|---|---|---|
| architect | architect-reviewer(设计↔评审分离) | 设计与评审队列争用 |
| dev | backend/api/data-layer 或按语言 | backend 卡经常并行且撞车 |
| frontend | mobile | 真实 RN/Flutter app 出现 |
| qa | qa-perf | load/chaos 成经常性+并发需求 |
| security | appsec vs devsecops | 第二个安全工程师出现 |
| devops | sre-observability vs delivery | on-call 与 release 分人独立负责 |
| pm | technical-program-manager | 跨流协调成全职负载 |

## 关联
- ADR 0007(统一能力模型 + OC connector)· 0024(profile 单轴 + 项目级)· 0025(team-builder 对话式管理)· 0013(subagent 收窄)· 0016(对齐原生)。
- 操作手册:`team/README.md`(加角色/迁移)· `team/team-ops/methodology/STEWARDSHIP.md`(playbook)。
