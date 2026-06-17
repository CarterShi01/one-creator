> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 oh-my-hermes 时代 findings;脑/手分界、SKILL/MCP/delegate 三分已吸收。

# 基于 Hermes 打造一人公司「天团」— 调研findings

> 多轮 deep-research(每条带源)的合成:① 可抄的开源 profile/skill/tool 生态;② 已有的可照搬团队配置;③ 脑/手分配与多异构手编排;④ 真实从业者方案。
> 维护:这是**findings 层**(结论 + 源);"怎么用/落地配方"见配套 `hermes-team-playbook.md`(深爬项目后产出)。
> 配套心智模型:[`orthogonal-layers-and-orchestration.md`](../orthogonal-layers-and-orchestration.md) · [`nesting-subagent-vs-profile.md`](../nesting-subagent-vs-profile.md) · [`role-capability-and-decision-records.md`](../role-capability-and-decision-records.md)。

---

## 0. 一句话结论

- **官方格式的"多 profile 天团 distribution"——没人发布。** 但**有一支免费可 clone 的一人公司 Hermes 研发天团:`Salomondiei08/oh-my-hermes`**(CTO 总指挥 + PM/Dev/QA/Ops/Security)。
- **Hermes skill = Agent Skills 开放标准(`agentskills.io`)**,所以整个 Claude/Anthropic skill 生态 + MCP 工具生态都能直接接进 Hermes profile。
- **脑/手分配的成熟答案**:方法论→手,路由/谁来何时→脑;**一条指挥链**;脑 thin-but-not-vestigial。真实痛点不是 spawn agent,而是**所有权/状态追踪**。

---

## 1. ⭐ 可照搬的团队配置(从最接近成品到原料)

| 项目 | 是什么 | 可照搬度 | 备注 |
|---|---|---|---|
| **`Salomondiei08/oh-my-hermes`** | 一人公司**研发天团**:6 角色文件(CTO 编排 + PM/Dev/QA/Ops/Security)+ installer 自动 `hermes profile create` + ~26 skill + 5 workflow + 起步 Next.js app | **最高(免费可 clone)** | ⚠️ 角色写成 `agent-role.md`(非 `SOUL.md`)、无 `distribution.yaml` → 脚手架 installer,非官方 distribution;重命名+包一层即标准 |
| **`love19870821/agentcompany-os`** | 唯一可 clone 的**商业部门团队**:9 部门(战略/市场调研/产品/工程/设计内容/运营/财务/质量安全/token效率)+ launch 工作流 + **Hermes adapter** | 中(1★、角色是短契约,无 SOUL/无 per-role model) | 商业角色结构原料 |
| **`jnMetaCode/agency-agents-zh`**(中文) | **215 角色**,18 部门,含 **50 个中国市场专家**(小红书/抖音/公众号/B站/跨境…),`convert.sh --tool hermes` 一键转 | 中(转成 **skill** 非 profile;共享一个脑) | 人设素材库,业务角色最丰富 |
| `outsourc-e/hermes-workspace`(Swarm,5.4k★) | 11 个 preset 带**真 skill+model**(Orchestrator/Builder/Reviewer/QA/Triage/Sage/Scribe…) | 参考(工程 swarm,无 CMO/销售/财务) | 角色 preset 范本 |
| `1ilkhamov/opencode-hermes-multiagent` | **17 角色全提示词 + model + tool** | 参考(是 **OpenCode** 不是 Hermes) | 最全逐角色范本 |
| ⚠️ `CryptoDmitry/hermes-agent-control-room`(844★)、`shannhk/...`(524★) | **基础设施/控制面**(VPS provisioning、task-bus、Ralph loop) | 低 | 名字唬人:hermes-seo/cmo/dev 只在图里,**无真人设/SOUL** |

**判断**:你之前"一定有人分享过天团"是对的——`oh-my-hermes` 就是。但要业务向(营销/销售/财务)需从 `agentcompany-os` + `agency-agents-zh` 补;mongolist 自己写。

---

## 2. 可抄的 skill / tool 生态(profile 的填充料)

- **权威骨架** = `hermes-agent` repo 的 `website/docs/reference/skills-catalog.md`(官方 bundled skill 全图:devops/software-dev/research/productivity/creative/github…)。
- **关键杠杆:Hermes skill == `agentskills.io` 开放标准(SKILL.md)** → 任何标准 SKILL.md 可直接丢进 `~/.hermes/skills/`:
  - `anthropics/skills`(官方范本)、`anthropics/knowledge-work-plugins`(销售/法务/财务)、`obra/superpowers-marketplace`(TDD/plan/debug/review)。
- **MCP 工具(map 的另一半)**:`registry.modelcontextprotocol.io` + `modelcontextprotocol/servers`(filesystem/git/fetch/memory 等 7 基础)+ Glama/Smithery/PulseMCP。
- **Hermes 的 MCP 配在 `~/.hermes/config.yaml` 的 `mcp_servers:`**(不是 mcp.json),支持 stdio/HTTP/OAuth + 每服务 `tools.include/exclude`。
- 共享 skill 库:`amanning3390/hermeshub`(MIT,带安全扫描)、`Undermybelt/hermes-skills`(~1422,逐目录看 license);`hermes skills tap add <owner/repo>` 原生机制(⚠️ 仅 GitHub Contents API tap 可解析,#14290)。
- 社区入口:`0xNyk/awesome-hermes-agent`(3.7k★,但**无 profiles/teams 段**);聚合站 `hermesatlas.com`。

---

## 3. 脑 / 手分配(核心架构)

### 3.1 分界线(deep-research 收敛)
> **怎么执行(方法论/流程/领域知识/工具)→ 绑手。 谁来/何时/要不要(路由、拆任务、选哪只手、排序、全局状态)→ 绑脑。**
最干净证据 = superpowers(纯方法论绑手)。orchestrator-worker 框架同理:"专业化靠 worker 的差异化工具集",编排者只路由。

### 3.2 "头轻手重"的正解(脑 thin-but-not-vestigial)
- **脑该拥有**:decide / decompose / route / synthesize + 能力查询 + 跨切面记忆。
- **脑不该拥有**:执行、背全队清单、若手本身是编排器还做第二轮路由(→ **双指挥**反模式)。
- **只留一条指挥链(Hermes Kanban)**;用 lst97/oh-my-hermes 时别再开第二个 orchestrator。
- 文献两端:Anthropic(orchestrator-worker,~15× token,只对读多/可拆/低耦合 fan-out)+ Cognition《Don't Build Multi-Agents》(别把耦合决策拆给隔离 worker)→ **并行探索,串行决策**。

### 3.3 脑/手 RACI(异构手队)
| 活 | 脑 | 手 | 能力注册表 |
|---|---|---|---|
| 拆解请求 | R/A | I | C |
| 发现有哪些手/能干啥 | R | I | **A(真相源)** |
| 路由子任务 | R/A | I | C |
| 执行 + 选内部工具 | I | **R/A** | — |
| 合成最终答案(agent-as-tool) | R/A | C | — |
| 登记新手(Agent Card) | I | R(发卡) | A(存) |
| 跨项目记忆/约定 | R/A | I | — |

### 3.4 真实痛点(从业者一致)
**不是 spawn agent,是所有权/状态追踪**(谁干、哪台、还有没额度、卡哪)。AskClaw 用 Markdown anchor 文件、control-room 用 registry 文件解决。**这是最该借的部分。**

---

## 4. 多异构手编排(未来:代码手/视频手/PPT手…)

### 4.1 一个能力做成 SKILL / TOOL(MCP) / 委派 AGENT
| 类型 | 脑怎么用 | 用于 |
|---|---|---|
| **SKILL** | 脑自己载入指令、用自带工具执行 | ppt、manim 视频、excalidraw、信息图(一轮能产出的) |
| **TOOL(MCP)** | 脑调用外部运行中 app | TouchDesigner/Blender/ComfyUI/Figma/Playwright |
| **委派 AGENT** | 把目标交给自治 worker | 代码→claude-code/codex/opencode;跨身份→Kanban profile;一次性→delegate_task |

### 4.2 Hermes 官方已 ship 的多手范本:`kanban-video-orchestrator`
**Director profile(脑,kanban-orchestrator skill,只路由)+ 多个 renderer profile(每个手只载一个创作 skill:manim/p5js/comfyui/ascii/blender)+ editor**,Kanban 协调。companion:`NousResearch/kanban-video-pipeline`。→ 加个载 claude-code 的 worker 就成"代码+媒体"混合天团。

### 4.3 异构手路由的最佳范本:Magentic-One(微软,已 GA)
- 双账本:Task Ledger + Progress Ledger;每轮问 5 题(含"下一个哪只手");**stall→重规划**防卡死。
- **描述即注册表**:每只手 `name + 一句话能力`,脑读描述选人——**别自建 capability registry**(大厂都这么做)。
- 叠加 Anthropic **委派合同**(目标+输出格式+工具指引+边界)+ effort 分级(1/2-4/10 手)+ Bedrock **直达快路**(明显单手任务跳过完整编排省钱)。

### 4.4 加新手不臃肿:A2A Agent Card 模式
手发 capability manifest(A2A Agent Card:`/.well-known/agent-card.json`,含 skills/inputModes…),脑按能力查注册表 → 加手 = 发卡+注册,**零改脑**。⚠️ **Hermes 暂无 A2A**(issue #514,AG-UI/ACP 也只是 feature request)→ 现在用 skill+MCP+Kanban;**先采用 Agent-Card schema 写 manifest**,A2A 基础设施以后再上。

### 4.5 per-hand 工具(每只手接什么)
- 代码:claude-code subagents;视频:Remotion + manim-mcp + ComfyUI-MCP(参考 `hanzoai/video`=OpenMontage 的 YAML 流水线+打分选后端);PPT:`mpuig/agent-slides` 或 Slidev/Marp(避开 Gamma 当手);设计:`yctimlin/mcp_excalidraw` + Figma Dev Mode MCP;研究:你的 deep-research skill。

---

## 5. 真实从业者方案(有人和你一样)

| 来源 | 配置 | 脑/手 + 路由 | 教训 |
|---|---|---|---|
| **August Wheel《My Six-Agent Setup》** | 1 Hermes,6 profile:Lollie(脑)+ 内容/编码/研究/电商/私人 | delegate_task + Kanban;用 Claude Code 生成 SOUL | **手没稳前别搭自动化层** |
| **AskClaw(dev.to)** | 10+ agent;Claw=控制面 | Markdown anchor 文件追踪 owner/容量/阻塞 | 难的是所有权/状态;**安静默认,只报问题** |
| 中文《Hermes+Kimi Agent军团》 | 6 角色(总管+市场+产品+架构+开发+测试) | Profiles+Honcho+Gateway | ⚠️ 只给角色名/命令,**SOUL 让 AI 现场生成,不晒配置** |

> ⚠️ 这些大多是**散文描述,无可 clone 文件**(August Wheel 无 repo;Rumjahn 的文件邮件墙后且是单 agent)。**唯一真有文件的 = oh-my-hermes。**

### 参考架构(可学)
- **脑**学 `danielmiessler/Personal_AI_Infrastructure`(PAI):mode 分级路由(便宜任务不付全编排)、单常驻 daemon、三层记忆——和你 CLAUDE.md 几乎重合。
- **手内部**学 `hanzoai/video`(OpenMontage):YAML 流水线 manifest + 自动发现工具 + director skill + 打分/预算选后端。

---

## 6. 中文生态判断
内容**极丰富但偏科**:99% 是"安装+架构拆解+角色分工概念+副业叙事",**真晒完整可复制配置的几乎为零**。工程级可复用资产 = `jnMetaCode/agency-agents-zh`(215 角色,转 skill)+ gstack 生态(Claude Code 优先)。印证你 CLAUDE.md:多角色业界主流是**一个脑 + skill/workspace 分层**,而非每角色一个 profile。

---

## 7. 给 monge-ai 的方向(findings → 行动)
1. **底盘照搬 `oh-my-hermes`**(CTO=脑总指挥;PM/Dev/QA/Ops/Security)。
2. **补领域手 `mongolist`**(自己写 SOUL + Mongolian MCP:mongol_code/HarfBuzz/HuffmanTranslit + r12a 校验集)。
3. **要业务角色**从 `agency-agents-zh` 挑(营销/小红书等)。
4. **脑/手配重**:少数持久 profile(脑,4-5 个)+ 广度专家库(手,按需召唤);Kanban 单指挥链;借 anchor/registry 文件解决所有权/状态。
5. 多手未来:SKILL/TOOL/AGENT 三分;新手用 Agent-Card schema manifest。

---

## 附:核心源
- oh-my-hermes: https://github.com/Salomondiei08/oh-my-hermes
- agentcompany-os: https://github.com/love19870821/agentcompany-os · agency-agents-zh: https://github.com/jnMetaCode/agency-agents-zh
- hermes-workspace: https://github.com/outsourc-e/hermes-workspace · opencode roster: https://github.com/1ilkhamov/opencode-hermes-multiagent
- Hermes skills-catalog: https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/skills-catalog.md · kanban-orchestrator skill: .../skills/devops/kanban-orchestrator/SKILL.md · kanban-video-orchestrator: .../optional-skills/creative/kanban-video-orchestrator
- agentskills.io 标准 · registry.modelcontextprotocol.io · anthropics/skills · obra/superpowers
- Magentic-One: https://arxiv.org/html/2411.04468v1 · MS Agent Framework Magentic: https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/magentic
- Anthropic multi-agent: https://www.anthropic.com/engineering/multi-agent-research-system · Building Effective Agents: https://www.anthropic.com/engineering/building-effective-agents · Cognition: https://cognition.ai/blog/dont-build-multi-agents
- A2A discovery: https://a2a-protocol.org/latest/topics/agent-discovery/ · PAI: https://github.com/danielmiessler/Personal_AI_Infrastructure · OpenMontage: https://github.com/hanzoai/video
- 实战:https://augustwheel.com/2026/05/08/running-multiple-hermes-agents-with-different-roles-here-is-how-i-built-my-six-agent-setup/ · https://dev.to/askclaw/how-i-use-hermes-agent-to-run-an-agent-team-503g
