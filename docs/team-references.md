---
doc: reference
title: "Team / Reference 精选清单(权威 + 活跃,2026-06-08 调研)"
status: current
summary: "Team / Reference 精选清单(权威 + 活跃,2026-06-08 调研)"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# Team / Reference 精选清单(权威 + 活跃,2026-06-08 调研)

> 为"超级个体一人公司"团队打造收集的**可抄花名册 / 可学参考架构 / 方法论 skill 层**,带社区信号(stars / 维护 / 作者权威 / license)。
> ⚠️ star 为调研当天近似值(GitHub API 限流回退);**相对排序 + 维护状态 + license + 作者**才是可靠信号。
> 配套:[`hermes-team-research.md`](research/hermes-team-research.md)(Hermes findings)· [`hermes-team-playbook.md`](hermes-team-playbook.md)(落地)· [`role-capability-and-decision-records.md`](research/role-capability-and-decision-records.md)(历史决策)。

## 0. 先读:doctrine(Anthropic 官方,权威)
- **Building Effective Agents** — 模式目录(chaining/routing/parallel/**orchestrator-workers**/evaluator)+ 核心论点:**先简单,确有必要再上多 agent**。https://www.anthropic.com/research/building-effective-agents
- **How we built our multi-agent research system** — 生产级 orchestrator-worker:lead 拆解→并行 subagent;每个 subagent 要"目标+输出格式+工具指引+边界"。https://www.anthropic.com/engineering/multi-agent-research-system

## 1. 可抄的团队花名册(brain 花名册 vs hand skill 库)
| 项目 | ★ | 维护 | 作者/权威 | License | 抄什么 | 类型 |
|---|---|---|---|---|---|---|
| **msitarzewski/agency-agents** | ~108k | ✅ 活跃(每日) | 社区(Reddit 起源) | **MIT** | **232 agent/16 部门**含 Sales/Mktg/Finance/Support——最全**商业 org chart** | 花名册+skill |
| **wshobson/agents** | ~36k | ✅ 今日 | wshobson(知名 CC 工具作者) | **MIT** | 最强**工程**花名册 + 编排;多 harness(CC/Codex/Cursor) | hand skill |
| **VoltAgent/awesome-claude-code-subagents** | ~21k | ✅ | VoltAgent(VC 支持的 org) | **MIT** | 最干净的生产级 subagent 库,带 MCP | hand skill |
| **jnMetaCode/agency-agents-zh** | ~14k | ✅ | jnMetaCode(= 上面 agency-agents 的中文本地化) | **MIT** | 211 角色/18 部门 + 中国市场人设;`convert.sh --tool hermes` **唯一原生接 Hermes** | 角色→skill |
| **bradygaster/squad** | ~2.8k | ✅ | **Brady Gaster(微软 CoreAI PM Architect)** | **MIT** | **brain 侧治理**范式:版本化 `.squad/`(花名册+路由+charter 进 repo) | brain 花名册配置 |
| ⚠️ Salomondiei08/oh-my-hermes | ~0.5k | ✅ | 个人 | **无 license** | 最接近 turnkey 的 Hermes 6 角色研发团队——但**无 license + 低传播**,当**范式**别 drop-in | 花名册 |
| ⚠️ contains-studio/agents | ~12k | ⚠️停滞 | agency | **无 license** | 角色灵感,**法律上不可抄** | — |
| ⚠️ Yeachan-Heo/oh-my-codex | ~30k | ✅ | 个人 | **无 license** | Codex 的 team+hooks+HUD,但无 license | — |

**最该用的 5 个**:agency-agents(商业 org chart)· wshobson(工程)· VoltAgent(skill 库)· agency-agents-zh(原生 Hermes + 中国市场)· squad(brain 侧版本化治理范式,贴你 hermes-home 模型)。**全是干净 MIT。**
> 关键:大星仓多是 **hand-side skill 库**;真有 **brain-side 商业花名册**的只有 agency-agents(-zh)和 squad 范式。Hermes 原生仍薄(只 agency-agents-zh 的 convert.sh + oh-my-hermes)——同 `hermes-team-research.md` 结论。

## 2. 可学的参考架构 / 框架(研究为主,非照搬)
| 项目 | ★ | 维护 | 作者 | License | 学什么 | 类型 |
|---|---|---|---|---|---|---|
| **danielmiessler/PAI** | ~15k | ✅ | Daniel Miessler | MIT | **最像你的结构**:在 CC 之上搭个人 AI OS(hooks/skills/MCP),不 fork | 参考架构 |
| **paperclipai/paperclip** | ~69k | ✅ 今日 | paperclipai | MIT | **公司/治理层**:org chart、预算、原子领卡、heartbeat 续上下文——= 你 Hermes+webui 控制面 | 产品(可自托管) |
| **crewAIInc/crewAI** | ~53k | ✅ | CrewAI 公司 | MIT | role/goal/backstory + task + process 的**团队词汇** | 框架 |
| **langchain-ai/langgraph**(+ supervisor) | ~34k | ✅ | LangChain | MIT | 持久状态机 + supervisor 编排substrate | 框架 |
| **microsoft/agent-framework**(MAF) | ~11k | ✅ GA | 微软 | MIT | 5 种编排模式(seq/concurrent/group-chat/handoff/**Magentic-One** 分层)+ 原生 MCP/A2A | 框架 |
| **letta-ai/letta**(ex-MemGPT) | ~23k | ✅ | Letta/UCB | Apache-2.0 | **记忆分层**:main/recall/archival + sleep-time agent——贴你 hermes-home/runlog 上浮 | 框架 |
| **FoundationAgents/MetaGPT** | ~68k | ⚠️release 停 2024-04 | 社区 | MIT | SOP 驱动软件公司角色(PM/Arch/Eng/QA)——**研究别依赖** | 参考架构 |
| **OpenBMB/ChatDev** | ~33k | ✅ | OpenBMB(清华系) | Apache-2.0 | 瀑布阶段虚拟软件公司 + MacNet 通信拓扑 | 参考架构 |
| **OpenHands** | ~76k | ✅ | OpenHands | MIT-ish | 沙箱化"手"+ runtime + microagents | 产品+框架 |
| **openai/openai-agents-python** | ~27k | ✅ | OpenAI | MIT | 轻量 handoff/guardrails/sessions/tracing | 框架 |
| **camel-ai/camel** | ~17k | ✅ | CAMEL-AI | Apache-2.0 | role-playing 涌现协作 + agent society | 框架+研究 |

**最该读的 3-4**:Anthropic doctrine(先)· **PAI**(最像你)· **paperclip**(治理层)· CrewAI(词汇)+ LangGraph(substrate)+ Letta(记忆)。
**flag**:AutoGen→已被 MAF 取代;openai/swarm→已弃用转 Agents SDK;AgentVerse 废弃;AutoGPT(~185k★)是单 agent 非团队、legacy 流量;MetaGPT release 冷。

## 3. 方法论 skill 层(装在"手"上)+ superpowers 定位
- **obra/superpowers**(~221k★,MIT,Jesse Vincent,活跃)= **执行手的方法论 skill 包**(brainstorm→write-plan→TDD→systematic-debug→review)。**官方 marketplace 已收录**。
- **superpowers ⊥ 花名册**:花名册=派给哪只手;superpowers=让那只手干得好。装在 **CC 手**(`hermes-home/claude-code/`),脑委派给它。框架无关(SKILL.md)。
- 配套权威 skill 包(同 SKILL.md 标准,Hermes 可消费):
  - **anthropics/skills**(~148k★)——官方范例 skill,"好 skill 长什么样"
  - **anthropics/claude-plugins-official**(~29k★,Apache-2.0)——官方 marketplace(superpowers 也在此)
  - **anthropics/knowledge-work-plugins**(~19k★)——非编码(研究/运营/写作)skill
  - 标准:**agentskills.io/specification**(SKILL.md 开放标准)

## 4. 给下一步打造的取向(综合)
- **brain 花名册**:借 squad 的版本化治理范式(贴 hermes-home);商业角色从 agency-agents(-zh)挑;研发用 wshobson/VoltAgent。
- **hand 纪律**:装 superpowers + anthropics/skills(SKILL.md,Hermes 通用)。
- **治理/控制面**:学 paperclip + PAI(你已有 Hermes+webui+kanban 雏形)。
- **记忆**:学 Letta 的分层 + sleep-time(对应你的 runlog 上浮)。
- **doctrine**:Anthropic"先简单、orchestrator-worker"——守住 glue-only,别过早上重型框架。
