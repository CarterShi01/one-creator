---
doc: design
title: "团队 — team-as-code(roster→profile)+ 概念对齐 + agent-ops 全生命链路"
adrs: ["0007", "0024", "0025", "0034", "0035"]
last_reconciled: "2026-06-20"
---

# 团队(team-as-code)

> 当前状态。team = 一支 **as-code 声明、可移植、一条命令重建**的 agent 天团;`team/` 是蓝图,`hermes-home/profiles/` 是实例。
> 操作细节与花名册全景见 [`../../team/README.md`](../../team/README.md);决策史:ADR 0007(统一能力模型)、0024(profile 单轴 + 项目级)、0025(agent-ops)、**0034(元模型 v2)**。
>
> **★抽象骨架(坐标系)的单一真相源 = [`team-meta-model.md`](team-meta-model.md)**(ADR 0034):节点=profile · 2 硬轴(hand·project)· 开放标签 · selector 资源绑定 · A2A 描述符 · adapter 注册表(含 Hermes 平级)· 部分可见三分(能力 scope/强制/审计)。本文只讲花名册/管理/组织视图,不复述骨架。

## 三层概念(与业界对齐)
> 把 profile 钉到业界统一的三层 —— 这样抄花名册 / 复用能力 / 接编排范式才能即插即用。**本节是 team 概念模型的单一真相源**(team/README.md 不再复述,只指回这里)。

| 层 | 本仓的词 | 业界对应 |
|---|---|---|
| **L3 团队/编排** | **team**(roster 全体 + cto 编排 + kanban) | crew · team · squad · agent-graph · orchestrator-workers |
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
team/roster.yaml(角色 + 能力分配 + 边界=description 路由面)+ roles/<role>.md(SOUL)
   │ gen-profiles.py        物化分发样板
   ▼ team/.gen/profiles/<role>/(SOUL+config+distribution+skills)
   │ install-team.sh         单向 git→机器
   ▼ hermes-home/profiles/<role>(运行实例;chat 可选)      ← L2 在大脑
   │ project.sh cc --apply   项目感知投影
   ▼ ~/.claude/agents/<role>.md(CC subagent;按活动项目 prune)  ← L2 在手
```
skill/mcp/plugin/toolset 全在**统一资源注册表** `resources.yaml`(ADR 0036,带 labels;旧三表 tools.yaml/capability-descriptions.yaml/bridge/plugins.yaml 已合一),roster 按 slug 分配(零重复)。

## 两个维度看 team

team 有两张正交的图,**别混**:**维度一 = 代码怎么组织**(`team/` 目录蓝图);**维度二 = 角色怎么编制**(profile 组织图)。维护机制不同(见末节「保持同步」)。

### 维度一:team/ 模块结构(代码蓝图)
`★`=真相源 · `〈OC〉`=OC 独有增量 · `〈原生〉`=复用 Hermes 原生层。

```
team/
├── roster.yaml ★              # 唯一真相源:角色 × 元数据 + 能力分配(skills/mcp/plugins/hand/tier/division/project)
├── resources.yaml ★          # 〈ADR 0036〉统一资源注册表:skill/mcp/cli/plugin/toolset(带 labels)+ marketplaces + 描述
│                             #   合并旧 capability-descriptions.yaml + tools.yaml + bridge/plugins.yaml;equip/manifest/projector 都读它
├── roles/                     # ★每角色身份 = 一个扁平 .md = SOUL/人格(唯一不可派生物;+ _HUMAN.md)
├── skills/                    # 〈原生〉自建 SKILL.md(writing-plans / write-adr / team-ops-lifecycle / notebook-*)
├── bridge/                    # ★〈OC〉external_bridge + 外部执行层(原生没有)
│   ├── engines.yaml           #   执行器(CC/Codex)注册表 · plugins.yaml(CC 插件来源)
│   └── cc/                    #   CC「工作模式」投影:commands/(team·work·reflux) · hooks/ · tool-policy.yaml
├── team-ops/                  # ★〈OC〉团队健康闭环(测团队设计):binding · STEWARDSHIP · checkup.py · routing/
├── scripts/                   # 物化(声明→运行态):install-team · gen-profiles ★ · gen-team · equip · oc-cc …
├── docs/                      # routing.md(任务→角色) · HANDS.md(加手标准)
├── eval/                      # 测『已交付工作』(独立核验):validators/(dev·qa·security·mongolist)
├── reference/                 # 外部 OSS 参考(git submodule,只挖不跑)
└── .gen/                      # ★生成物(勿手编):TEAM.md(division 全景表,提交) · profiles/(gitignored 物化 staging)
```
> 改目录结构时,**同步更新本节 + `team/README.md` 目录节**(两处都是手维护的注释蓝图)。

### 维度二:组织架构(profile 组织图)
**概念层级**(像真实公司,给人看的分类):

```
👤 founder-ceo(真人 · 最终决策 / 人工门;+ legal · accounting 走真人+SaaS)
├─ 🧠 chief-of-staff(幕僚)· 🧠 chief-consultant(咨询,不在指挥链)
├─ 🧠 cto ★(路由型总指挥,唯一 orchestrator)
│    └─ engineering / product / design / data / domain / gtm-* / ops / strategy 各 division 的 leaf 角色
├─ 🌀 meta(治理 OC 自身):oc-revolution(自我进化提案)· agent-ops(团队管理入口)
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
组织树回答「谁是谁、归哪部门、有没有手」;**控制流由 cto + 看板的扁平派发决定**。能拆卡(`kanban-orchestrator` 能力)仅 cto(chief-consultant 是咨询、不在派活链)。依据见 [`control-plane.md`](control-plane.md) 与 [`../research/learning-hermes-execution-model.md`](../research/learning-hermes-execution-model.md) 第十一节。

> **何时引入中间 orchestrator(设计原则,ADR 0034)。** 原生用"嵌套编排者 × 描述粒度"软性防"全员挂 cto 头下"的跨度爆炸,无限深度就是为此(cto→leader→IC,每级是有 `kanban-orchestrator` 能力的具名 profile,深度无硬限)。OC 当前是**扁平退化态**(cto 唯一编排者)。**修法不是普遍加层,而是按实测路由准确率,在拥挤域定点插一个中间 orchestrator**——但注意:eval 测的原子路由混淆 = 角色设计重叠(该**合并/重切**,STEWARDSHIP),中间 orchestrator 解的是 cto 的**跨度控制/拆解质量**,是另一个维度。两者别混。(实测拥挤域:gtm 集群 · researcher 磁铁 · eng 集群;路由基线 80.6%。)

### 保持同步(及时 update)
- **维度二(组织架构)= 自动,无需维护**:唯一真相源 = `roster.yaml`,三处视图各自从它渲染、零漂移 —— ① webui Team tab(Graph 树+实时态,读 roster)· ② `.gen/TEAM.md`(division 全景表,`gen-team.sh` 生成)· ③ webui Roster/Reuse/Calibrate 视图。改 roster 即全部跟新。本设计文档**只放 roster 推不出来的东西**:概念层级 +「组织图≠指挥链」控制流取舍(稳定洞察,故手维护)。
- **维度一(模块树)= 手动**:改 `team/` 目录时同步本节 + `team/README.md`(两处手维护的注释蓝图,无生成器)。
- 计数(N agent / M division)以 `roster.yaml` / webui Team tab 为准,本文不写死具体数字。

## agent-ops — 团队管理的对话入口(ADR 0025)
团队管理本身也是一个 **profile**(不是散脚本):`agent-ops`(meta/hand:none + terminal/file,在容器内跑)。创始人跟它 chat,它照 `team-ops-lifecycle` skill 把全链路落到 as-code 并部署 —— **串既有工具,不重写**:

| 站 | 工具 |
|---|---|
| 搜内部 / 推荐 | 座舱 Opus 读实时 roster(`/team <目标>` / chief-consultant 只读咨询) |
| 搜外部 | `/skills search` · `docs/team-references.md` 精选 · github/marketplace |
| 评估 复用vs自写 | 概念对齐(L1/L2)+ 契合/成熟/license/可移植/座位约束 |
| 写/取 → as-code | `roster.yaml` + `roles/<role>.md` + registry |
| vet(第三方) | 看源/权限/license + 试一次 |
| 装/部署(HITL) | `install-team.sh` + `project.sh cc --apply` + `gen-team.sh` |
| 体检 | `team-ops/checkup.py`(混淆矩阵)· `routing/score_native.py` · `selftest_projector` |
| 维护/合并/下线 | `team-ops/STEWARDSHIP.md` |

- **门**:install/部署/push/装第三方/改凭证 = HITL(先方案+diff+影响,创始人 YES);一切 as-code,不手塞项目 repo。
- **分工**:`chief-consultant`=只读推荐;`agent-ops`=超集(还真写/装/部署/体检/下线)。

## 触发 ⊥ profile(别把"何时跑"塞进 profile)
**profile 只定义 who + what + where(`hand`),不定义 when / how-often。** 一个 profile 被谁/何时叫起来 —— 手动 chat、定时 **cron**、看板卡、workflow、按需 —— 是**正交的『触发层』**,住在调度器(`hermes-home/cron/jobs.json` 等),`cron --profile <name>` 指向 profile,profile 不知情。这和[`card-sources.md`](card-sources.md)的"卡 4 源头"同构:**cron 只是又一个触发源**,profile 永远在它下游。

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

## 关联
- ADR 0007(统一能力模型 + OC connector)· 0024(profile 单轴 + 项目级)· 0025(agent-ops 对话式管理)· 0013(subagent 收窄)· 0016(对齐原生)。
- 操作手册:`team/README.md`(加角色/迁移)· `team/team-ops/STEWARDSHIP.md`(playbook)。
