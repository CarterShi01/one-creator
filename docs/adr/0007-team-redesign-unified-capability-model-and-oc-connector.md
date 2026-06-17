---
id: "0007"
title: "team 从 0 重设计:统一 capability 模型(声明/发现/物化三层)+ OC 双身份(积攒者+链接者)"
status: superseded
date: 2026-06-10
deciders: [founder, architect]
consulted: [dev, security]
informed: [qa, pm]
tags: [architecture, team, capability, skill, role, mcp, a2a, connector, positioning]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-10 重构会话(team 从 0 重设计 + A2A/连接者澄清)"
trigger: "tool/skill/role 概念与物理表征纠缠;能力声明散三处;'下游工具发现+获取 super-team';OC 是否也是链接者"
supersedes: null
superseded_by: "0016"
depends_on: ["0002", "0004", "0005"]
related_to: ["0003", "0006"]
kanban: ""
---

> 🔧 **工具名注(2026-06-18)**:本 ADR 提及的 brain-mcp 工具(roster_query/team_manifest→team_roster、my_work→recall_board(view=mine)、report→work_report 等)已按三层纵切重构为意图名。老名→新意图名完整映射见 [`docs/design/interaction-alignment.md` §9](../design/interaction-alignment.md)。

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0016](0016-radical-realignment-to-native-hermes.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0007. team 从 0 重设计:统一 capability 模型 + OC 双身份(积攒者 + 链接者)

> **Y-statement**:在 tool(MCP)/skill/role 概念与物理表征交叉纠缠、能力声明散在三处、且需要"任意下游工具
> 插入即发现并获取 super-team 能力"的背景下,我们决定**把 team 重构成"一次声明、处处派生"的三层**
> (声明=OC team/ 真相源;发现=brain-mcp MCP 投影;物化=按 runtime 投影,物理表征永不手写),
> 用**统一 capability 模型**(叶子=skill/tool,复合=role=能力+身份外壳,super-team=聚合)+ 每能力带
> `targets`(装哪)与 `invoke`(skill 吸收 / tool 经 MCP 调 / agent 委派——**自有执行器走 MCP-pull、
> 外部自治 agent 走 A2A**);并确立 **OC 双身份:积攒者(个人上下文+队形)+ 链接者(协议枢纽),把
> 自有多脑(CC/Codex/…)经 MCP 挂成同级、OC 路由分发 → 成为以 OC 为中心的多脑系统**。放弃"概念与
> 物理散在多文件手写""把自有 Codex 也当外部 A2A";以达成不锁死、跨工具、多脑、可扩 7 类手,接受
> 外部 A2A 接线缓建(自有多脑 MCP 现在落地)。

> ⚠️ **部分 superseded(2026-06-11,见 ADR 0009 + 0014)**:本 ADR 的**"链接者(connector)/ 以 OC 为
> 中心的多脑 / 执行器是同级 peer 经 MCP-pull 自治拉卡 / 外部 A2A agent"** 部分已被 **ADR 0009 转向**
> 推翻(回到 Hermes 为中心:一个脑、人触发手、看板单写者),并由 **ADR 0014** 清理。**仍然有效的部分**:
> 统一 capability 模型(叶子=skill/tool、复合=role、super-team 聚合)、声明→发现→物化三层、`targets`/
> `invoke` 派生、以及 OC 双身份里的**"积攒者(accumulator)"**。**作废的部分**:"链接者"身份、"多脑系统"
> 框架、`external_agents`/A2A reserved。执行层真相 = 人驱动手经 **bridge**(ADR 0009/0010),不是 peer-pull。

## Context and Problem Statement

ADR 0002 中心移到 CC、0004 项目 scope、0005 OC=可插拔个人上下文层。继续追问"team 模块该怎么设计"时,
3 个 subagent 背景调研 + 创始人讨论暴露了几处纠缠:
1. **概念 vs 物理交叉**:role/skill/tool 的"概念抽象"与"磁盘表征"散在 roster.yaml / profiles/ / plugins.yaml / config.overrides.mcp 多处,易漂移。
2. **能力声明散三处**:`roster.skills` + `config.overrides.mcp` + `plugins.yaml`;skill 有 4 个互不通用的安装目标(CC 插件 / Codex skill / Hermes profile skill / 本地)。新诉求"一部分装 CC、一部分 CC 能装 Codex 不能、一部分装 Hermes 本体"会让这更尖锐。
3. **role 是不是 skill**:数据上 role ≈ `一组 skill + 一个身份外壳`;退化到单 skill 时 role≈skill。
4. **发现机制缺**:`roster.yaml` 已是真相源且被 `brain-mcp/roster_query` 经 MCP 暴露(是"下游工具发现 super-team"的活实现);A2A AgentCard 当年设计过但被撤回(省重复元数据),磁盘上从未落地。
5. **A2A 澄清(关键)**:A2A 是"一个 agent 把整任务委派给另一个自带脑的 agent"的协议(≠ MCP 的工具调用)。创始人由此点出 **OC 的第二身份=链接者**:某天 CC 做不了的活委派给 OC,OC 判断谁能做(Codex / 做视频/图/PPT 的专业 agent),再外包出去、收回交付物。这正是 A2A 的位置——**未来一定要,故留位**。

## Decision Drivers

- **不锁死 / 跨工具**(CLAUDE.md):能力声明一次,投影给任意执行器;换 CC→Codex 不重造。
- **概念与物理解耦**:物理表征应是派生产物,不是第四处手写副本(AgentCard 当年正因"手写副本重复"被砍)。
- **可扩 7 类手**(super-team-map):CC 只占造物象限;视频/图/PPT/领域/对外 等手要能接入并被路由。
- **OC 双身份成立**:既是积攒者,也是链接者(协议枢纽)。

## Decision Outcome

### 一、三层:一次声明,处处派生(物理永不手写)

| 层 | 是什么 | 在哪 | 谁消费 |
|---|---|---|---|
| **① 声明(真相源)** | super-team 队形:capability/role/身份/治理/路由 | OC `team/`(纯声明) | OC 的不变聚合状态 |
| **② 发现(派生)** | 队形+能力的机器可读投影 | brain-mcp(**MCP**),从①生成 | 任意工具(CC/Codex…) |
| **③ 物化(派生)** | 每能力实际装哪 | 各 runtime,projector 从①生成 | 各执行器本地 |

→ 概念只在①写一次;②③全派生,**没有任何手写物理副本**。

### 二、统一 capability 模型

```
capability:  叶子 = skill(SKILL.md 开放标准,description 即可发现) | tool-hand(MCP/CLI 端点)
            复合 = role = 一组 capability + 【身份外壳:SOUL+autonomy+model+creds+治理位】
super-team  = 顶层聚合 = 所有 role ← OC 维护、不变
```
- **role = 能力 bundle + 身份外壳**;退化到单能力 role≈skill。"要不要给某能力单列独立 profile"= 纯成本/隔离决策,非类型差异。
- skill 无状态/无凭证;role 多带身份+状态+治理位——仅此区别。

### 三、每能力带 `targets` + `invoke`(解开"装哪 / 怎么用")

```yaml
skills:    { writing-plans: {invoke: skill, targets: [cc, codex, hermes]},
             mongolian-shape: {invoke: skill, targets: [hermes]} }
toolhands: { a-browser: {invoke: tool, targets: [any-mcp], endpoint: "...${OC_WIN_TS_IP}:8931/mcp"},
             lark: {invoke: tool, targets: [any-mcp], endpoint: "http://lark-mcp:3000/mcp"} }
roles:     { dev: {identity: {soul, autonomy: autonomous, model, creds}, has: [writing-plans, a-browser]} }
```
- **`targets`** = 哪些 runtime 能托管/用它 → projector 据此投影;"工具允许才暴露"= 按目标工具能托管什么投兼容子集(CC 拿 skills+插件+MCP;Codex 拿兼容子集不拿 CC 插件;瘦 MCP 客户端只拿 MCP 工具)。
- **`invoke`** = 怎么被用 → 决定协议(见四)。

### 四、发现+获取 + 多脑协调(自有=MCP 现在;外部=A2A 留位)

| invoke | 怎么被用 | 传输 | 现在 |
|---|---|---|---|
| `skill` | 执行器**吸收**(CC 拉 SKILL.md 自己做) | MCP 取 | ✅ 建 |
| `tool` | **调用**端点(tool-hand) | MCP call | ✅ 建 |
| `agent` ·**自有执行器**(CC/Codex/…) | OC 路由任务 → 执行器按 assignee **拉**自己的活、做完回写 | **MCP-pull(共享 kanban 队列)** | ✅ **落地范围(本 ADR)** |
| `agent` ·**外部自治 agent**(你不控、自带 A2A 端点) | OC **推**任务给它的 A2A 端点,异步回交付物 | **A2A** | 🅿️ 留位,缓接线 |

- **关键区分**:Codex 是"连进来当 brain-mcp 的 MCP 客户端"(和 CC 对称、拿整个脑)→ **MCP,不是 A2A,且更强**。A2A 只给"你不控制、没法当 MCP 客户端的外部自治 agent"。
- **发现+取用面 = MCP**(`team_manifest` MCP resource + 已有 `roster_query`/`governance_check`/`memory_*`/`kanban_*`)。不造手写 AgentCard 文件;外部 A2A AgentCard 是将来从①派生的对外投影。

### 五、OC 双身份 + 以 OC 为中心的多脑系统(定位升级,补 ADR 0005)

- **积攒者**(ADR 0005):个人经验+队形的可插拔大脑。
- **链接者(协议枢纽)→ 多脑中心**:自有多脑(CC/Codex/…)**全是 brain-mcp 的 MCP 客户端、同级**。流程:CC 撞到该交给 Codex 的活 → 经 **MCP** `delegate(task)` 委派给 OC → OC 在 ① LKEAP 上 `route_task` 选执行器 → 落进**共享 kanban 队列**(assignee=codex)→ **Codex 按 assignee 拉**自己的活、做完 `kanban_complete` 回写 → CC 看到结果。**系统由此成为以 OC 为中心、CC/Codex 同级的多脑。** tool-hand 走 MCP;**只有不可控的外部自治 agent 才走 A2A**。
- **成本干净**:链接者是 on-demand pull(被委派/被拉触发),非 24/7 headless 舰队;各执行器各自计费;OC 路由判断跑 ① 便宜 —— 与 ADR 0002 休眠的 ③ 舰队是两回事。

### 六、物理落点 + 和现有 team/ 对接

```
team/
  team.yaml          # 队形聚合:roles(身份外壳 + has:[capability])+ routing + governance(roster.yaml 升级版)
  skills/            # skill 原子(SKILL.md),每个带 invoke/targets
  toolhands.yaml     # tool-hand 端点(MCP/CLI),带 invoke/targets
  engines.yaml       # agent-engine descriptor(CC/Codex);peer-agent 在此声明 invoke:agent
  HANDS.md / governance.md   # 标准 + 7 硬门 + autonomy 矩阵
  scripts/project.sh # ★ projector:声明 → ②MCP 清单 + ③按 target 物化(遍历 capability×target,泛化 install-team)
brain-mcp/           # 发现/获取面 + 链接者入口:roster_query/governance_check/team_manifest/memory/kanban/notebook(+未来 delegate)
```
- install-team.sh **泛化成 projector**(遍历 capability×target,不再硬编码 CC + `if role!=cto`)。散落三处的能力声明**收进** team.yaml `has:[]` + skills/ + toolhands.yaml。

## Considered Options(三个决策)

| 决策 | 选中 | 放弃 |
|---|---|---|
| 1 实体模型 | **统一 capability(叶子/复合)+ targets/invoke** | role/skill/tool 各自为政、散多文件 |
| 2 发现面+多脑 | **自有多脑 MCP 落地(CC/Codex 同级,共享 kanban 队列协调);A2A 仅给外部不可控 agent(留位)** | 把自有 Codex 也当外部 A2A / 强造 A2A 基建 / 强砍 A2A |
| 3 真相源 | **team.yaml 升级**(带 has/targets/invoke) | 只在 roster 加字段的增量 |

## Consequences

- **好**:概念与物理解耦(物理全派生);能力一处声明、按 targets 投影任意手;A2A 位置留好、零改扶正;OC 升级为积攒者+链接者,接上 7 类手;不锁死。
- **坏 / 代价**:team.yaml 是动真相源,要迁移;projector + team_manifest + A2A 声明是净新工作;A2A 实接线推迟(只声明)。
- **保留(地基)**:声明层、MCP 暴露面、SKILL.md 开放标准、Agent/Tool 两类手、engine-agnostic descriptor、WorkMode per-role 隔离、declare→install 范式、7 硬门+autonomy 矩阵、三层归属边界(ADR 0005)。
- **休眠/丢**:kanban dispatcher 自动派 / cron 自动派 / autonomy 棘轮 L4 / `hermes -p` worker 舰队(brain-center + 撞 ③,ADR 0002);kanban 退为声明式协作介质;oc-pattern catalog 丢;per-role 强制独立 profile 松绑成成本决策。
- **后续动作**:
  1. team.yaml 升级(roles+has+targets+invoke)+ 收拢 toolhands.yaml + skills/ 加 frontmatter targets。
  2. projector(`team/scripts/project.sh`):遍历 capability×target → CC/Codex/Hermes 物化 + 生成 MCP 清单。
  3. brain-mcp `team_manifest` 工具(②发现面投影);`invoke:agent` 能力先声明。
  4. **多脑协调(MCP,IN SCOPE)**:① 执行器身份(CC/Codex 各自 assignee)② `route_task` 扩成"选执行器(CC/Codex)" ③ `my_work`/assignee-scoped 拉取入口 ④ `delegate` 委派入口(CC→OC)。Codex 当 brain-mcp 的 MCP 客户端,和 CC 对称。
  5. **A2A(外部不可控 agent,reserved)**:仅当接入你不控制、自带 A2A 端点的外部自治 agent 时再接 A2A client/server + 从①派生 AgentCard 投影。

## Links

- 依赖 ADR:0002(中心移 CC)、0004(项目 scope)、0005(OC 定位);相关 0003(暴露)、0006(杠杆环 plan)
- 背景:`docs/super-team-map.md`(7 类手)、`docs/role-capability-and-decision-records.md`(role=skill 线索 §7、AgentCard 计划未落地 §8)、`docs/research/hermes-team-research.md`(skill/tool/agent 三分 §4.1、A2A AgentCard §4.4)、`docs/HANDS.md`、`docs/research/pattern-management.md`(SKILL.md 标准)
- 实现现状:`brain-mcp/team_tools.py`(roster_query/governance_check 活的发现面)、`team/{roster,engines}.yaml`、`team/HANDS.md`
- MCP vs A2A:MCP=用工具/取上下文(tool-shaped);A2A=委派任务给自带脑 agent(agent-shaped);AgentCard=A2A 的发现清单
- Kanban:（本决策在重构会话直接拍板,无对应卡)
