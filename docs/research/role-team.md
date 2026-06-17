> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 结论(profile/Kanban/delegate 四机制 · 三铁律)已被 system-model/team-roster 吸收。

# 一人公司 AI 角色团队 — 调研报告与落地规范

> 两轮 deep-research(对抗验证 + 出处)+ vendored Hermes 源码核实的合成。
> 用途:决定「架构师/产品经理/高级后端/算法科学家/测试/UX/策划/CEO/投资人/运营/销售/法务/商务/财务」
> 这些角色——在 Hermes 内做成 profile/skill/subagent,还是接外部 SaaS tool,还是就是你本人。
>
> **可信度分级贯穿全文**:✅ 已对抗验证 + 一手源 · 🟡 一手源支撑的判据/强推断 · ⚠️ 自报/设计描述,非独立验证。
> 心智模型导览见 [`docs/orthogonal-layers-and-orchestration.md`](../orthogonal-layers-and-orchestration.md)。

---

## 0. TL;DR(一句话 + 三条铁律)

**别建 14 个自主 agent。** 独立研究 + 大厂工程博客一致指向:多 agent 协调是**净成本**,只有"有明确产物 + 可自动验证"的少数角色值得做成自主 agent;其余是工具/助手,**你做总控**。Hermes 原生的 **profile(角色)+ Kanban(协调)+ delegate_task(临时子任务)** 正好够用,**不需要引入 CrewAI/AutoGen/MetaGPT 等外部框架**。

三条铁律:
1. **可自动验证(测试/编译/客观对错)→ 才考虑做成自主 agent**;否则人在环。
2. **不可逆 / 对外 / 合规责任(钱、法律、客户承诺)→ 必须真人担责 + 专业 SaaS**,绝不全自动。
3. **角色越多 ≠ 越好**;默认单强 agent + 工具,只有真正独立可并行的子任务才 fan-out。

---

## 第一部分:Hermes 原生怎么表达「角色」(第一轮调研,✅ 已验证,几乎全是官方文档 + vendored 源码一手证据)

### 1.1 四种机制,各有定位

| 机制 | 是什么 | 适合 | 出处 |
|---|---|---|---|
| **profile** ✅ | 一个角色 = 一个独立 Hermes home(`~/.hermes/profiles/<name>/`),自带 `config.yaml`/`.env`/`SOUL.md`/memories/sessions/skills/cron/state DB,以及独立的 model 选择、API 凭证、工具启用 | **持久的角色身份** | profiles.md;autonomous-ai-agents/hermes-agent SKILL.md |
| **Kanban** ✅ | 跨 profile 的持久任务板(`~/.hermes/kanban.db`,SQLite,**所有 profile 共享、by design**);每次交接是一行,人/任何 profile 都能读改;每个 worker 以**独立 OS 进程** `hermes -p <profile>` 跑 | **角色间协作与交接** | kanban.md;hermes_cli/kanban_db.py |
| **delegate_task** ✅ | 进程内临时子 agent(同步、隔离上下文/终端/工具集、默认 3 并发 / 600s);**父轮一中断就取消并丢弃**;子 agent 对父对话**零知识**,要把全部上下文显式塞进 goal/context | **一个角色内的并行小任务**(调试/代码审查/检索综合),**不是常驻角色** | delegation-patterns.md;tools/delegate_tool.py |
| **SOUL.md / personality** ✅ | `SOUL.md` = 该 profile 的 1 号身份(占系统提示 slot #1,替换默认身份);`/personality` = 会话级临时口吻覆盖;`agent.personalities` 可配命名人格 | 角色的人格/口吻(personality 是**临时口吻**,不是持久角色) | personality.md |

### 1.2 官方的「角色团队」模型:一个 orchestrator profile + N 个 worker profile,用 Kanban 协调 ✅

- **总控只路由、不执行**:orchestrator profile 把目标拆成卡片、`kanban_create(assignee='<角色profile>')` 派下去,**自己不干活**。靠把它的工具集限制到 board 操作(kanban/gateway/memory)来**结构上**保证(prompt 层 + 引擎层 `KANBAN_GUIDANCE` 双重约束)。
- **没有默认花名册**:orchestrator 不知道机器上有哪些 profile,**必须先 `hermes profile list` 发现**再派(派给不存在的 assignee 会被**静默丢弃**)。
- **决策规则(官方原话)**:① 需要多个专家、② 工作要扛崩溃/重启、③ 可能有人介入、④ 要审计轨迹 → 用 **Kanban + profiles**;若只是一次性小推理 → 用 **delegate_task** 或直接答。
- **出处**:kanban.md;skills/devops/kanban-orchestrator/SKILL.md v3.0.0;skills/devops/kanban-worker/SKILL.md;RFC #16102。

### 1.3 Kanban 优于 delegate_task 的轴(用于真实角色交接)✅
- `delegate_task` = 函数调用(RPC fork→join,**上下文压缩即丢失,无人介入,层级式**)。
- Kanban = 持久工作队列(每次交接是 **SQLite 行**,任何 profile 或人都能看/改/评论/解阻,**对等协作**)。
- 原话:"delegate_task is for short reasoning subtasks inside YOUR run; kanban_create is for cross-agent handoffs that outlive one API loop."(kanban-worker SKILL.md:169)

### 1.4 delegate_task 的拓扑细节 ✅
- 两种角色:**leaf(默认)** 不能调 `delegate_task/clarify/memory/send_message/execute_code`;**orchestrator(`role="orchestrator"`)** 保留 `delegate_task` 做嵌套。
- ⚠️ **默认配置下 `role="orchestrator"` 是 no-op**——`delegation.max_spawn_depth=1`(扁平),要调到 2~3 才有嵌套。并发受 `delegation.max_concurrent_children`(默认 3)限制。
- 子 agent 可给单独的便宜模型(`delegation.provider/model`)。

### 1.5 关键坑(✅ 已验证,务必记住)
1. **profile 只隔离状态,不隔离文件系统**(issue #10376:agent 能跨 profile 目录读)。`HERMES_HOME` 只 scope 配置解析。**别拿 profile 当安全沙箱**——与 one-creator CLAUDE.md 那条一致。
2. **Kanban 是新功能**(RFC ~2026-04),曾有已修复的隔离回归(#19036,现 main 强制 shared-by-design)。用前对照你钉的 vendor 版本确认行为(你钉的 ~2026-06-02 / v0.15.1 应已带,且已开过 kanban 设置)。
3. **delegate_task 不持久**:父轮中断子任务即丢。要后台长跑用 `cronjob` 或 `terminal(background=True)`,不是 delegate_task。
4. 平台方向:issue #344(2026-03,已关闭)曾提议演进为"真多 agent(researcher/coder/reviewer 各自身份)";**Kanban 多 profile 协作就是这条线已落地的部分**——建在 profiles+Kanban(已发布路径)上,别等更大愿景。

### 1.6 第一轮被否决的 claim(诚实记录)
- ❌ "每个 profile 是独立 Hermes agent 实例、作为独立进程运行"(1-2 否决)。**纠正**:profile 是独立 home/配置 + 状态,**不是常驻独立进程**;只有被 Kanban dispatcher 派活时才 `hermes -p <profile>` 起一个 OS 进程。

---

## 第二部分:角色制多 agent 框架横评(第二轮焦点 A,✅ 已验证)

### 2.1 框架对照表

| 框架 | 角色怎么定义 | 编排 | 记忆 / 交接 | 证据强度 |
|---|---|---|---|---|
| **MetaGPT** | SOP 编码进 prompt 序列;**5 个固定角色**(Product Manager / Architect / Project Manager / Engineer / QA) | assembly-line 拆子任务 | **共享消息池 pub-sub**(按 role profile 订阅)+ 结构化文档/图(非一对一对话) | ⚠️ 基准 **自报**(GPT-4:85.9% HumanEval / 87.7% MBPP),且是 **function-level**;"SOTA/独立验证"框架被 **0-3 否决**——不代表真实代码库(参 SWE-bench Pro) |
| **ChatDev** | 对话式软件公司,phase/role | 阶段化对话 | — | 本轮**无存活验证 claim** |
| **CrewAI** | role / goal / backstory | hierarchical:manager agent 按角色/能力委派并验收 | short/long/entity memory(本轮未验证内部) | ⚠️ **设计如此,非可靠性验证**;有 manager 不委派、自己干活的报告(issue #4783)+ TDS 批评 |
| **AutoGen / AG2** | `ConversableAgent` + 各自 `system_message` | **Group Manager + AutoPattern**(动态选下一个发言者,vs RoundRobin/Random/Manual) | **单一共享对话上下文**(manager 广播消息) | ✅ 设计已验证 |
| **LangGraph** | supervisor | **中央 supervisor 控全部通信流**,决定调哪个专家;handoff = `create_handoff_tool`(tool call) | **checkpointer**(线程内短期)+ **store**(跨线程长期),传给 `.compile()` | ✅ 设计已验证 |
| **OpenAI** | agent = LLM + 指令 + 工具 | **handoff 一等委派原语** | — | ✅ **Agents SDK = 正式版,取代 Swarm**;Swarm 官方标注**实验/教学、勿用于生产**,建议迁移 |

### 2.2 最强独立实证信号 ✅ [arXiv 2511.00872, 2025-11]
七个通用 agent 框架 × 三类代码任务(开发 / 漏洞检测 / 程序修复),量化 effectiveness/efficiency/token:
- **整体只"中等"成功率——没有框架能可靠解决。**
- **多 agent 编排器 AgentOrchestra 轨迹最长、纠错最多——纯协调开销**;单 agent 反思型(OpenHands)反而更强。
- → **多 agent 协调加成本(更长轨迹、更多重试),不保证准确率提升。**

### 2.3 单 vs 多 agent 的权威立场(🟡 一手源,博客/工程文)
- **Cognition《Don't Build Multi-Agents》**(cognition.ai):反对多 agent,主张**单线程 + 上下文工程**——并行 agent 各自决策、上下文不共享 → 冲突/不一致。
- **Anthropic《Building a multi-agent research system》**:多 agent **只在"读多、可并行、子任务独立"**(如研究检索)才值得,且**烧约 15× token**。
- **综合**:多 agent 不是默认更优;**默认单强 agent + 工具,只有真正独立可并行的子任务才 fan-out**。这与 Hermes "delegate_task 只做临时并行子任务、不做常驻角色"完全一致。

### 2.4 第二轮被否决的 claim
- ❌ "MetaGPT 达到 SOTA、提供独立基准证据证明角色制优于 chat-based 多 agent"(0-3 否决):数字是**自报**、function-level,**不能**当真实代码库的优越性证据。
- ❌ "CrewAI 必须设 `process=Process.hierarchical` + `manager_llm` 才能跑"(1-2 否决):机制细节表述不准。

---

## 第三部分:14 个角色 build-vs-buy(焦点 B,🟡 判据 + 强推断)

> **可信度声明(重要)**:**连续两轮**,逐角色 build-vs-buy 的"硬 claim"**都没通过对抗验证**——这本身说明**业界对此缺乏可验证的权威定论,多是观点/博客**。但两轮抓到的**一手源很硬**(Anthropic Project Vend 1&2、Anthropic 自主性研究、Cognition、Spellbook 法律幻觉、SWE-bench Pro),足以支撑下面的**判据**。所以:下表是**基于权威一手源的判据 + 工程常识的强推断,不是定理**。

### 3.1 判据(autonomous vs human-in-the-loop vs 人+SaaS)
综合 Anthropic measuring-agent-autonomy + 风险分级源(mindstudio/clarityarc):
1. **可自动验证吗**(有测试/编译/客观对错)→ 能 → 才考虑自主 agent。
2. **可逆吗 / 出错代价**(对外动作、钱、法律责任是否不可逆)→ 不可逆 → 必须人在环。
3. **对外 / 合规责任**(法律、财务、对客户承诺)→ 必须真人担责 + 专业 SaaS。

### 3.2 逐角色归类

| 角色 | 归属 | 依据 |
|---|---|---|
| **架构师 / 高级后端 / 算法科学家 / 测试** | **Hermes worker profile(自主 agent)** | 有明确产物 + **可自动验证**(测试/编译);MetaGPT/SWE-bench 甜区。⚠️ 真实代码库成功率仅"中等"(2511.00872),**必须你验收**。 |
| **产品经理 / 策划 / UX** | **HITL 助手**(skill / personality,或你 + AI) | 产出可由 AI 起草,但需求/审美/优先级**你拍板**;不可自动验证。 |
| **运营** | HITL + 分析 SaaS | 真实数据/系统操作,可逆性低。 |
| **销售 / 商务** | HITL + CRM | 对外承诺、关系、谈判——不可逆,**不能自动**。 |
| **法务** | **真人(律师)+ 专业 SaaS(Harvey / Spellbook)** | **AI 法律幻觉有真实后果**(Spellbook 源);高合规、责任在人。 |
| **财务** | **真人 + 记账/合规 SaaS** | 审计/合规红线,不可逆。 |
| **CEO / 投资人** | **你本人 / 外部真人,不可代理** | **Anthropic Project Vend**:Claude 自主经营商店**翻车**(幻觉库存、乱打折、亏钱)——自主经营/资本决策不可靠。CEO 是一人公司的"一人";投资人是外部真人。 |

### 3.3 反模式(🟡 有出处)
- **全角色自主化 → 协调崩溃**(arXiv 2511.00872 的协调开销;Cognition 反多 agent;"bag of agents"/"multi-agent trap" 类博客)。
- **虚假 AI CEO / AI 经营者** → Project Vend 翻车实证。
- **角色越多越好是错觉**;默认少而强,按需扩。

---

## 第四部分:落地到 one-creator

### 4.1 三轴正交(与既有原则一致)
> **项目轴 = workspace**(在哪干)· **角色轴 = profile**(以谁的身份干)· **协作 = Kanban**(交接)· **项目上下文 = 各 repo 的 AGENTS.md**。

### 4.2 分阶段(别一上来 14 个)
1. **起步**:建 **1 个 orchestrator profile**(工具集限 kanban/gateway/memory,"只路由不执行")+ **2~3 个 worker profile**(先 `architect` / `backend` / `qa`,各带 `--description`)。用 **Kanban** 跑通一轮「派活 → 交接 → 验收」。每个 worker 在项目 workspace 用 Claude Code 落地。
2. **PM / 策划 / UX**:先做成 **skill 或 personality**(轻量),或就是你 + AI 起草,**不急着 profile 化**。
3. **运营 / 销售 / 商务 / 法务 / 财务**:**MCP 接外部 SaaS**,human-in-the-loop;法务/财务**务必人审**。
4. **CEO / 投资人**:你 / 真人,**不做 agent**。

### 4.3 为什么不用外部框架
Hermes 的 **profile + Kanban ≈ MetaGPT 的"角色 + 共享消息池"**,但**更稳**:每个 worker 是独立 OS 进程(避开 in-process swarm 的"NanoClaw"脆弱性)、持久 SQLite 板、人可随时介入/审计。**原生够用,引入 CrewAI/AutoGen 只增复杂度、不增能力。**

### 4.4 成本 / 记忆警告
- 每个 profile = 独立 home + 独立 model/凭证;每个 Kanban worker = 一个 OS 进程。**N 个角色 ≈ N 倍 token/资源**,从 3 个起步、跑通再扩。
- **多 profile 让"单一全局记忆"碎片化**:每个 profile 有自己的 memory 目录,**不共享 USER.md/MEMORY.md**。所以:角色的领域知识放各自 profile memory;**跨角色共享靠 Kanban 板 + 项目 repo,而非全局 MEMORY**;worker profile 尽量薄(persona + skill),别各自攒大记忆。

---

## 第五部分:可信度与时效

- **第一部分(Hermes 机制)/ 第二部分(框架)**:✅ 已对抗验证,几乎全一手源(官方 docs + vendored 源码),当时为 HEAD ~2026-06-02 / v0.15.1。
- **第三部分(逐角色)**:🟡 无存活硬 claim,是基于权威一手源的判据 + 常识的强推断,**非定理**。
- **MetaGPT 数字**:⚠️ 自报、function-level,别当真实代码库证据。
- **时效**:领域变化快;Agents SDK、AG2、LangGraph supervisor 的 API/类名会漂移;2511.00872 是单项研究,值得后续更多独立基准佐证。
- **Kanban**:相对新,曾有已修隔离回归——用前对照你钉的 vendor 版本实测。

---

## 附 A:完整来源清单(两轮)

**Hermes 原生(第一轮,一手):**
- profiles.md · features/kanban.md · guides/delegation-patterns.md · features/personality.md(NousResearch/hermes-agent/website/docs)
- skills/autonomous-ai-agents/hermes-agent/SKILL.md · skills/devops/kanban-orchestrator/SKILL.md · skills/devops/kanban-worker/SKILL.md
- 源码:hermes_cli/kanban_db.py · tools/delegate_tool.py
- issues:#10376(profile 非 fs 沙箱)· #16102(Kanban RFC)· #19036(隔离回归,已修)· #344(多 agent 愿景,已关)

**框架横评(第二轮):**
- MetaGPT:arxiv.org/abs/2308.00352 · openreview VtmBAGCN7o · ibm.com/think/topics/metagpt
- CrewAI:docs.crewai.com/en/learn/hierarchical-process(+ issue #4783)
- LangGraph:github.com/langchain-ai/langgraph-supervisor-py · docs.langchain.com
- AG2/AutoGen:docs.ag2.ai · microsoft.github.io/autogen
- OpenAI:openai.github.io/openai-agents-python · github.com/openai/swarm
- **实证**:arxiv.org/abs/2511.00872(七框架代码任务横评)· SWE-bench Pro(arXiv 2509.16941)

**单 vs 多 / 自主性 / 反模式(一手 + 博客):**
- Cognition:cognition.ai/blog/dont-build-multi-agents
- Anthropic:engineering/multi-agent-research-system · research/project-vend-1 · research/project-vend-2 · research/measuring-agent-autonomy
- Spellbook:spellbook.com/learn/ai-hallucination-in-law
- 风险分级:mindstudio.ai · clarityarc.com(human-in-the-loop governance)

---

## 附 B:未决问题(下次可继续查)
1. 有没有**独立(非自报)基准**证明角色制/多 agent 在**真实代码库**(SWE-bench / SWE-bench Pro)上胜过单强 agent?
2. 多 vs 单 agent 的**量化** token 成本 / 错误累乘倍数(超出 2511.00872 的定性结论)?Cognition 单线程论点的实证强度?
3. CrewAI 的 short/long/entity memory、ChatDev 的 phase/role 在实践中如何工作与失败(本轮未覆盖)?
4. 逐角色 build-vs-buy 的**可验证**判定框架(本轮两次都没拿到硬证据)——尤其法务/财务/销售/运营的 AI 边界与代表性 SaaS 的权威依据。
5. 真实的 Hermes "1 orchestrator + N 角色 worker via Kanban" 公开案例(profile 数、工具集限制、记忆分层),可直接抄。
